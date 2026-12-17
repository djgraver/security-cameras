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
from .continuous import ContinuousRecorder, disk_usage, enforce_retention, list_segments, recorded_days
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
    """Starts/stops camera workers and recorders to match the settings."""

    def __init__(self, settings: Settings, data: Path, hub: Hub):
        self.settings, self.data, self.hub = settings, data, hub
        d = settings.get("detect")
        self.det = ObjectDetector(d["model"], d["imgsz"], d.get("threads", 1))
        self.store = Store(data)
        self.workers: dict[str, CameraWorker] = {}
        self.recorders: dict[str, ContinuousRecorder] = {}
        self.last_alert: dict[str, float] = {}
        self.lock = threading.Lock()

    def sync(self):
        with self.lock:
            cams = {c["id"]: c for c in self.settings.cameras()}
            rec_cfg = self.settings.get("recording")
            for cid, w in list(self.workers.items()):
                c = cams.get(cid)
                use_sub = self.settings.get("detect", "stream") == "sub" and c and c.get("sub_url")
                if not c or c["url"] != w.url or (c["sub_url"] if use_sub else c["url"]) != w.detect_url:
                    w.stop()
                    del self.workers[cid]
            for cid, c in cams.items():
                if cid not in self.workers and c["url"]:
                    w = CameraWorker(cid, self.settings, self.det, self.store, self.on_event, self.data)
                    self.workers[cid] = w
                    w.start()
            for cid, r in list(self.recorders.items()):
                c = cams.get(cid)
                want = c and c["record"] and c["enabled"] and rec_cfg["enabled"]
                if not want or c["url"] != r.url or r.transcode != rec_cfg["transcode"]:
                    r.stop()
                    del self.recorders[cid]
            for cid, c in cams.items():
                if cid not in self.recorders and c["url"] and c["record"] and c["enabled"] and rec_cfg["enabled"]:
                    r = ContinuousRecorder(cid, c["url"], self.data, rec_cfg["segment_s"], rec_cfg["transcode"])
                    self.recorders[cid] = r
                    r.start()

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

        anyio.to_thread.current_default_thread_limiter().total_tokens = 200  # many MJPEG/SSE streams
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
            w, r = mgr.workers.get(c["id"]), mgr.recorders.get(c["id"])
            cams.append({
                "id": c["id"], "name": c["name"], "enabled": c["enabled"], "alerts": c["alerts"],
                "connected": bool(w and w.reader.connected), "fps": round(w.reader.fps, 1) if w else 0,
                "detect_ms": round(w.detect_ms) if w else 0, "event": w.event_id if w else None,
                "event_labels": (w.tracker.current.labels if w and w.tracker.current else {}),
                "recording": bool(r and r.running), "rec_error": r.last_error if r else "",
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

    jpeg_cache: dict = {}

    def frame_jpeg(w: CameraWorker, annotated: bool, width: int | None, q: int = 75, hd: bool = False) -> bytes | None:
        if annotated and w.last_annotated is not None:
            img = w.last_annotated
        else:
            _, img = w.main_frame() if hd else w.reader.get()
        if img is None:
            return None
        # Every open browser tab shares one JPEG per frame instead of encoding its own copy.
        key = (w.cam_id, annotated, width, q, hd)
        hit = jpeg_cache.get(key)
        if hit and hit[0] is img:
            return hit[1]
        src = img
        if width and img.shape[1] > width:
            img = cv2.resize(img, (width, int(img.shape[0] * width / img.shape[1])), interpolation=cv2.INTER_AREA)
        j = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])[1].tobytes()
        jpeg_cache[key] = (src, j)
        return j

    @app.get("/cam/{cam_id}/snapshot.jpg")
    def snapshot(cam_id: str, annotated: int = 0, w: int | None = None, hd: int = 0):
        j = frame_jpeg(worker(cam_id), bool(annotated), w, 88, bool(hd))
        if j is None:
            raise HTTPException(503, "no picture yet")
        return Response(j, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/cam/{cam_id}/live.mjpg")
    def live(cam_id: str, annotated: int = 0, w: int | None = None, fps: float | None = None, hd: int = 0):
        wk = worker(cam_id)
        fps = min(fps or settings.get("live", "grid_fps"), 15)

        def gen():
            last = None
            while not wk._stop.is_set():
                t0 = time.time()
                j = frame_jpeg(wk, bool(annotated), w, 75, bool(hd))
                if j is not None and j is not last:
                    yield b"--f\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(j)).encode() + b"\r\n\r\n" + j + b"\r\n"
                    last = j
                time.sleep(max(0.01, 1 / fps - (time.time() - t0)))

        return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=f", headers={"Cache-Control": "no-store"})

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
