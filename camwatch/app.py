"""camwatch: browser-based camera app.   python -m camwatch.app --data ./data --port 8080"""
from __future__ import annotations

import argparse
import base64
import json
import logging
import os
import queue
import threading
import time
from pathlib import Path

import cv2
import uvicorn
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse

from . import auth, push
from .continuous import disk_usage, enforce_retention, list_segments, recorded_days
from .detector import draw
from .live import LiveFeeds
from .detector import ObjectDetector
from .hub import Hub
from .notify import ntfy
from .settings import CAMERA_DEFAULTS, PATTERNS, SENSITIVITY, Settings, dvr_url, unmask_url
from .store import Store
from .worker import CameraWorker

log = logging.getLogger("camwatch")
STATIC = Path(__file__).parent / "static"
COOKIE = "camwatch_session"


class Manager:
    """Starts/stops one worker (and its camera pipeline) per camera to match the settings."""

    def __init__(self, settings: Settings, data: Path, hub: Hub):
        self.settings, self.data, self.hub = settings, data, hub
        d = settings.get("detect")
        self.det = ObjectDetector(d.get("model", "fast"), d.get("threads", 1))
        self.store = Store(data)
        self.workers: dict[str, CameraWorker] = {}
        self.live = LiveFeeds()
        self.last_alert: dict[str, float] = {}
        self.lock = threading.Lock()

    def sync(self):
        with self.lock:
            cams = {c["id"]: c for c in self.settings.cameras()}
            rec = self.settings.get("recording")
            for cid, w in list(self.workers.items()):
                c = cams.get(cid)
                want_rec = bool(c and c["record"] and rec["enabled"])
                if not c or not c["enabled"] or c["url"] != w.url or want_rec != w.record or w.transcode != bool(rec["transcode"]):
                    w.stop()
                    del self.workers[cid]
                    self.live.stop_camera(cid)
            for cid, c in cams.items():
                if cid not in self.workers and c["url"] and c["enabled"]:
                    w = CameraWorker(cid, self.settings, self.det, self.store, self.on_event, self.data)
                    self.workers[cid] = w
                    w.start()

    def on_event(self, kind: str, cam_id: str, row: dict, jpeg: bytes | None):
        cam = self.settings.camera(cam_id) or {}
        row = {**row, "camera_name": cam.get("name", cam_id), "continued": kind == "start" and jpeg is None}
        self.hub.publish({"type": f"event_{kind}", "event": row})
        if kind != "start" or jpeg is None:
            return
        alerts = self.settings.get("alerts")
        if not alerts["armed"] or not cam.get("alerts", True):
            return
        now = time.time()
        if now - self.last_alert.get(cam_id, 0) < alerts["quiet_s"]:
            return
        self.last_alert[cam_id] = now
        threading.Thread(target=self._send_alerts, args=(cam, row, jpeg, alerts), daemon=True).start()

    def _send_alerts(self, cam, row, jpeg, alerts):
        summary = _summary(row["labels"])
        title = f"{cam.get('name')}: {summary}"
        body = time.strftime("%-I:%M:%S %p", time.localtime(row["start"]))
        secret = self.settings.get("auth", "secret")
        snap = f"/media/{row['snapshot']}?k={auth.sign_path(secret, row['snapshot'])}"
        if self.settings.get("push", "subscriptions"):
            push.send_all(self.settings, {"title": title, "body": body, "image": snap,
                                          "url": f"/#/events/{row['id']}", "tag": cam["id"]})
        if alerts.get("ntfy_url"):
            ntfy(alerts["ntfy_url"], title, body, jpeg)

    def maintenance(self):
        while True:
            try:
                r = self.settings.get("recording")
                enforce_retention(self.data, r["keep_days"], r["max_gb"])
                self.store.cleanup(self.settings.get("events_keep_days"))
            except Exception:  # noqa: BLE001
                log.exception("maintenance failed")
            time.sleep(600)


def _summary(labels: dict) -> str:
    parts = [f"{n} {k}s" if n > 1 else k for k, n in sorted(labels.items(), key=lambda kv: -kv[1])]
    return ", ".join(parts).capitalize() or "Activity"


def probe(url: str, timeout_s: float = 6) -> tuple[bool, bytes | None, str]:
    os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = f"rtsp_transport;tcp|stimeout;{int(timeout_s * 1e6)}"
    cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
    ok, frame = cap.read() if cap.isOpened() else (False, None)
    cap.release()
    if not ok:
        return False, None, ""
    h, w = frame.shape[:2]
    small = cv2.resize(frame, (320, int(320 * h / w)))
    return True, cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 70])[1].tobytes(), f"{w}x{h}"


def build(data: Path) -> FastAPI:
    data.mkdir(parents=True, exist_ok=True)
    settings = Settings(data)
    push.ensure_keys(settings)
    hub = Hub()
    mgr = Manager(settings, data, hub)
    mgr.sync()
    threading.Thread(target=mgr.maintenance, daemon=True).start()

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(_app):
        import anyio.to_thread

        anyio.to_thread.current_default_thread_limiter().total_tokens = 60
        yield

    app = FastAPI(title="camwatch", docs_url=None, redoc_url=None, lifespan=lifespan)
    secret = lambda: settings.get("auth", "secret")  # noqa: E731
    OPEN = {"/", "/app.js", "/app.css", "/sw.js", "/manifest.webmanifest", "/icon.svg", "/icon-192.png",
            "/api/auth/state", "/api/auth/setup", "/api/auth/login"}

    @app.middleware("http")
    async def require_login(request: Request, call_next):
        p = request.url.path
        if p in OPEN:
            return await call_next(request)
        if p.startswith("/media/") and auth.check_path_sig(secret(), p[len("/media/"):], request.query_params.get("k")):
            return await call_next(request)
        if not auth.check_token(secret(), request.cookies.get(COOKIE)):
            return JSONResponse({"error": "login required"}, status_code=401)
        return await call_next(request)

    def login_response(payload: dict) -> JSONResponse:
        r = JSONResponse(payload)
        r.set_cookie(COOKIE, auth.make_token(secret()), max_age=60 * 86400, httponly=True, samesite="lax")
        return r

    # ---------- static ----------
    def static(name, media):
        return FileResponse(STATIC / name, media_type=media, headers={"Cache-Control": "no-cache"})

    @app.get("/", response_class=HTMLResponse)
    def index():
        return static("index.html", "text/html")

    @app.get("/app.js")
    def appjs():
        return static("app.js", "application/javascript")

    @app.get("/app.css")
    def appcss():
        return static("app.css", "text/css")

    @app.get("/sw.js")
    def sw():
        return static("sw.js", "application/javascript")

    @app.get("/manifest.webmanifest")
    def manifest():
        return static("manifest.webmanifest", "application/manifest+json")

    @app.get("/icon.svg")
    def icon():
        return static("icon.svg", "image/svg+xml")

    @app.get("/icon-192.png")
    def icon_png():
        return static("icon-192.png", "image/png")

    # ---------- auth ----------
    @app.get("/api/auth/state")
    def auth_state(request: Request):
        return {"setup_needed": not settings.get("auth", "password_hash"),
                "logged_in": auth.check_token(secret(), request.cookies.get(COOKIE))}

    @app.post("/api/auth/setup")
    def auth_setup(body: dict = Body(...)):
        if settings.get("auth", "password_hash"):
            raise HTTPException(403, "already set up")
        pw = str(body.get("password", ""))
        if len(pw) < 6:
            raise HTTPException(400, "Use at least 6 characters")
        h, salt = auth.hash_password(pw)
        settings.update("auth", {"password_hash": h, "salt": salt})
        return login_response({"ok": True})

    @app.post("/api/auth/login")
    def auth_login(body: dict = Body(...)):
        time.sleep(0.5)
        a = settings.get("auth")
        if not auth.check_password(str(body.get("password", "")), a["password_hash"], a["salt"]):
            raise HTTPException(401, "Wrong password")
        return login_response({"ok": True})

    @app.post("/api/auth/logout")
    def auth_logout():
        r = JSONResponse({"ok": True})
        r.delete_cookie(COOKIE)
        return r

    @app.post("/api/auth/change")
    def auth_change(body: dict = Body(...)):
        a = settings.get("auth")
        if not auth.check_password(str(body.get("old", "")), a["password_hash"], a["salt"]):
            raise HTTPException(401, "Current password is wrong")
        pw = str(body.get("new", ""))
        if len(pw) < 6:
            raise HTTPException(400, "Use at least 6 characters")
        h, salt = auth.hash_password(pw)
        import secrets as _s
        settings.update("auth", {"password_hash": h, "salt": salt, "secret": _s.token_hex(32)})  # logs out other devices
        return login_response({"ok": True})

    # ---------- status / settings ----------
    cpu_prev, cpu_last = [None], [None]

    @app.get("/api/status")
    def status():
        cams = []
        for c in settings.cameras():
            w = mgr.workers.get(c["id"])
            cams.append({
                "id": c["id"], "name": c["name"], "enabled": c["enabled"], "alerts": c["alerts"],
                "connected": bool(w and w.pipe.connected), "fps": w.pipe.fps if w else 0,
                "detect_ms": round(w.detect_ms) if w else 0, "event": w.event_id if w else None,
                "event_labels": (w.tracker.current.labels if w and w.tracker.current else {}),
                "recording": bool(w and w.record and w.pipe.connected), "rec_error": (w.pipe.last_error if w and not w.pipe.connected else ""),
                "keyframes_only": bool(w and w.pipe.keyframes_only),
                "seeing": [{"label": d.label, "conf": round(d.conf, 2)} for d in (w.last_dets if w else []) if d.in_zone],
            })
        midnight = time.mktime(time.strptime(time.strftime("%Y-%m-%d"), "%Y-%m-%d"))
        now, t = time.time(), os.times()
        used = t.user + t.system
        prev = cpu_prev[0]
        cpu_prev[0] = (now, used)
        cpu = round((used - prev[1]) / (now - prev[0]) * 100) if prev and now - prev[0] > 0.5 else None
        if cpu is not None:
            cpu_last[0] = cpu
        return {"cameras": cams, "armed": settings.get("alerts", "armed"), "disk": disk_usage(data), "cpu": cpu_last[0],
                "live_feeds": mgr.live.active(),
                "today": mgr.store.counts(midnight), "time": time.time()}

    @app.get("/api/settings")
    def get_settings():
        return {**settings.public(), "sensitivity_presets": SENSITIVITY}

    @app.put("/api/settings/{section}")
    def put_settings(section: str, body: dict = Body(...)):
        if section not in ("detect", "events", "recording", "alerts", "live", "events_keep_days"):
            raise HTTPException(400, "not editable")
        settings.update(section, body if section != "events_keep_days" else int(body["value"]))
        mgr.sync()
        if section == "alerts":
            hub.publish({"type": "armed", "armed": settings.get("alerts", "armed")})
        return {"ok": True}

    # ---------- cameras ----------
    @app.get("/api/cameras")
    def list_cameras():
        return settings.public()["cameras"]

    @app.post("/api/cameras")
    def add_camera(body: dict = Body(...)):
        cam = {k: body[k] for k in CAMERA_DEFAULTS if k in body and k != "id"}
        cam = settings.put_camera(cam)
        mgr.sync()
        return settings.public()["cameras"][-1] if cam else {}

    @app.put("/api/cameras/{cam_id}")
    def edit_camera(cam_id: str, body: dict = Body(...)):
        old = settings.camera(cam_id)
        if not old:
            raise HTTPException(404)
        new = {**old, **{k: v for k, v in body.items() if k in CAMERA_DEFAULTS and k != "id"}}
        new["url"] = unmask_url(new["url"], old["url"])
        new["sub_url"] = unmask_url(new.get("sub_url", ""), old.get("sub_url", ""))
        settings.put_camera(new)
        mgr.sync()
        return {"ok": True}

    @app.delete("/api/cameras/{cam_id}")
    def delete_camera(cam_id: str):
        settings.delete_camera(cam_id)
        mgr.sync()
        return {"ok": True}

    @app.post("/api/cameras/reorder")
    def reorder(body: dict = Body(...)):
        order = body.get("ids", [])
        cams = sorted(settings.cameras(), key=lambda c: order.index(c["id"]) if c["id"] in order else 99)
        settings.update("cameras", cams)
        return {"ok": True}

    # ---------- DVR setup ----------
    @app.post("/api/dvr/probe")
    def dvr_probe(body: dict = Body(...)):
        dvr = settings.get("dvr")
        pw = body.get("password") or ""
        dvr.update(host=str(body["host"]).strip(), port=int(body.get("port") or 554), user=str(body.get("user") or "admin"),
                   password=dvr["password"] if pw == "********" else pw)
        import socket
        try:
            socket.create_connection((dvr["host"], dvr["port"]), timeout=4).close()
        except OSError:
            raise HTTPException(400, f"Can't reach {dvr['host']} on port {dvr['port']}. Check the IP address, and that RTSP is turned on in the DVR's network settings.")
        pattern = None
        for p in [dvr["pattern"]] + [x for x in PATTERNS if x != dvr["pattern"]]:
            ok, _, _ = probe(dvr_url({**dvr, "pattern": p}, 1))
            if ok:
                pattern = p
                break
        if not pattern:
            raise HTTPException(400, "The DVR answered, but no video came back. The password may be wrong, or the DVR uses a stream address we don't know yet.")
        dvr["pattern"] = pattern
        settings.update("dvr", dvr)
        channels = []
        for ch in range(1, int(body.get("max_channels") or 4) + 1):
            ok, jpg, res = probe(dvr_url(dvr, ch))
            if ok:
                sub_ok, _, sub_res = probe(dvr_url(dvr, ch, sub=True), 4)
                channels.append({"channel": ch, "resolution": res, "sub": sub_ok, "sub_resolution": sub_res,
                                 "preview": "data:image/jpeg;base64," + base64.b64encode(jpg).decode()})
        return {"pattern": pattern, "channels": channels}

    @app.post("/api/dvr/apply")
    def dvr_apply(body: dict = Body(...)):
        dvr = settings.get("dvr")
        existing = {c["url"]: c for c in settings.cameras()}
        for ch in body.get("channels", []):
            url = dvr_url(dvr, int(ch["channel"]))
            cam = existing.get(url, {})
            cam = {**cam, "name": ch.get("name") or f"Camera {ch['channel']}", "url": url,
                   "sub_url": dvr_url(dvr, int(ch["channel"]), sub=True) if ch.get("sub") else ""}
            if "classes" in ch:
                cam["classes"] = ch["classes"]
            settings.put_camera(cam)
        mgr.sync()
        return {"ok": True}

    # ---------- arm ----------
    @app.post("/api/arm")
    def arm(body: dict = Body(...)):
        settings.update("alerts", {"armed": bool(body.get("armed"))})
        hub.publish({"type": "armed", "armed": settings.get("alerts", "armed")})
        return {"armed": settings.get("alerts", "armed")}

    # ---------- events ----------
    @app.get("/api/events")
    def events(camera: str | None = None, label: str | None = None, day: str | None = None,
               unreviewed: bool = False, note: str | None = None, limit: int = 60, before: float | None = None):
        start = end = None
        if day:
            start = time.mktime(time.strptime(day, "%Y-%m-%d"))
            end = start + 86400
        return mgr.store.list(camera, label, start, end, unreviewed, note, limit, before)

    @app.get("/api/events/{event_id}")
    def event(event_id: str):
        e = mgr.store.get(event_id)
        if not e:
            raise HTTPException(404)
        return e

    @app.post("/api/events/{event_id}")
    def mark(event_id: str, body: dict = Body(...)):
        mgr.store.mark(event_id, int(body.get("reviewed", 1)), body.get("note"))
        return {"ok": True}

    @app.delete("/api/events/{event_id}")
    def delete_event(event_id: str):
        mgr.store.delete(event_id)
        return {"ok": True}

    @app.post("/api/events-reviewed")
    def all_reviewed(body: dict = Body(default={})):
        mgr.store.mark_all_reviewed(body.get("camera"))
        return {"ok": True}

    # ---------- recordings ----------
    @app.get("/api/recordings/{cam_id}/days")
    def rec_days(cam_id: str):
        return recorded_days(data, cam_id)

    @app.get("/api/recordings/{cam_id}")
    def recordings(cam_id: str, day: str):
        segs = list_segments(data, cam_id, day)
        start = time.mktime(time.strptime(day, "%Y-%m-%d"))
        evs = mgr.store.list(cam_id, start=start, end=start + 86400, limit=1000)
        return {"segments": segs, "events": evs, "day_start": start}

    # ---------- live push to open tabs ----------
    @app.get("/api/stream")
    def stream():
        q = hub.subscribe()

        def gen():
            try:
                yield "retry: 3000\n\n"
                while True:
                    try:
                        msg = q.get(timeout=15)
                        yield f"data: {json.dumps(msg)}\n\n"
                    except queue.Empty:
                        yield ": ping\n\n"
            finally:
                hub.unsubscribe(q)

        return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # ---------- push notifications ----------
    @app.get("/api/push/key")
    def push_key():
        return {"key": settings.get("push", "vapid_public")}

    @app.post("/api/push/subscribe")
    def push_sub(request: Request, body: dict = Body(...)):
        push.add_subscription(settings, body["subscription"], request.headers.get("user-agent", ""))
        return {"ok": True}

    @app.post("/api/push/unsubscribe")
    def push_unsub(body: dict = Body(...)):
        push.remove_subscription(settings, body.get("endpoint", ""))
        return {"ok": True}

    @app.post("/api/push/test")
    def push_test():
        n = push.send_all(settings, {"title": "camwatch", "body": "Test alert. Notifications are working.", "url": "/"})
        return {"sent": n}

    # ---------- live video ----------
    def worker(cam_id) -> CameraWorker:
        w = mgr.workers.get(cam_id)
        if not w:
            raise HTTPException(404, "camera not running")
        return w

    def latest_frame(w: CameraWorker):
        _, ft, frame = w.pipe.frame_id, w.pipe.frame_t, w.pipe.frame
        return frame

    @app.get("/cam/{cam_id}/snapshot.jpg")
    def snapshot(cam_id: str, annotated: int = 0, w: int | None = None):
        """Latest picture the detector saw (used by the zone editor and settings thumbnails)."""
        wk = worker(cam_id)
        frame = latest_frame(wk)
        if frame is None:
            raise HTTPException(503, "no picture yet")
        if annotated:
            frame = draw(frame, wk.last_dets, wk.cam.get("zone") or [])
        if w and frame.shape[1] > w:
            frame = cv2.resize(frame, (w, int(frame.shape[0] * w / frame.shape[1])), interpolation=cv2.INTER_AREA)
        return Response(cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes(),
                        media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/cam/{cam_id}/live.jpg")
    def live_jpg(cam_id: str, hd: int = 0):
        """Newest live picture. The browser asks again as soon as each one has loaded; the camera's
        live feed runs only while it keeps asking."""
        w = worker(cam_id)
        cam = w.cam
        lv = settings.get("live")
        if hd:
            url, width, fps, q = cam["url"], 1920, lv["full_fps"], 5
        else:
            url, width, fps, q = (cam.get("sub_url") or cam["url"]), lv["grid_width"], lv["grid_fps"], 7
        j = mgr.live.get((cam_id, "hd" if hd else "grid"), url, width, fps, q)
        if j is None:
            raise HTTPException(503, "no picture yet")
        return Response(j, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/api/cameras/{cam_id}/detections")
    def detections(cam_id: str):
        w = worker(cam_id)
        f = latest_frame(w)
        if f is None:
            return {"t": 0, "boxes": []}
        h, wd = f.shape[:2]
        return {"t": w.dets_t, "boxes": [{"label": d.label, "conf": round(d.conf, 2), "in_zone": d.in_zone,
                                          "box": [d.box[0] / wd, d.box[1] / h, d.box[2] / wd, d.box[3] / h]} for d in w.last_dets]}

    # ---------- files ----------
    @app.get("/media/{path:path}")
    def media(path: str, download: int = 0):
        f = (data / path).resolve()
        if data.resolve() not in f.parents or not f.is_file():
            raise HTTPException(404)
        headers = {"Cache-Control": "private, max-age=3600"}
        if download:
            headers["Content-Disposition"] = f'attachment; filename="{f.name}"'
        return FileResponse(f, headers=headers)

    return app


def main():
    ap = argparse.ArgumentParser(description="camwatch browser camera app")
    ap.add_argument("--data", default=os.environ.get("CAMWATCH_DATA", "data"))
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=int(os.environ.get("CAMWATCH_PORT", 8080)))
    ap.add_argument("--cert", help="TLS certificate (enables HTTPS)")
    ap.add_argument("--key", help="TLS private key")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = build(Path(args.data))
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning", ssl_certfile=args.cert, ssl_keyfile=args.key)


if __name__ == "__main__":
    main()
