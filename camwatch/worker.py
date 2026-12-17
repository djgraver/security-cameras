from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

import cv2

from .clips import cut_clip
from .detector import ObjectDetector, draw
from .events import EventTracker
from .pipeline import CameraPipeline
from .settings import SENSITIVITY, Settings
from .store import Store

log = logging.getLogger("camwatch.worker")


class CameraWorker(threading.Thread):
    """Runs detection on the keyframes its camera pipeline delivers and turns them into events."""

    def __init__(self, cam_id: str, settings: Settings, det: ObjectDetector, store: Store, on_event, data_dir: Path):
        super().__init__(daemon=True, name=f"work-{cam_id}")
        self.cam_id, self.settings, self.det, self.store, self.on_event = cam_id, settings, det, store, on_event
        self.data_dir = data_dir
        cam = settings.camera(cam_id)
        e, rec, d = settings.get("events"), settings.get("recording"), settings.get("detect")
        self.url = cam["url"]
        self.record = bool(cam["record"] and rec["enabled"])
        self.transcode = bool(rec["transcode"])
        self.pipe = CameraPipeline(cam_id, cam["url"], data_dir, self.record, rec["segment_s"], self.transcode,
                                   max_fps=float(d["analyze_fps"]))
        self.tracker = EventTracker(cam_id, e["hits"], e["window"], e["end_after_s"], e["stationary_ignore_s"])
        self.event_id: str | None = None
        self.event_dir: Path | None = None
        self.last_dets = []
        self.dets_t = 0.0
        self.detect_ms = 0.0
        self._stop = threading.Event()

    @property
    def cam(self) -> dict:
        return self.settings.camera(self.cam_id) or {}

    def stop(self):
        self._stop.set()
        self.pipe.stop()

    def run(self):
        self.pipe.start()
        fid = 0
        while not self._stop.is_set():
            fid, ft, frame = self.pipe.wait_frame(fid, 5.0)
            cam = self.cam
            self.pipe.max_fps = float(self.settings.get("detect", "analyze_fps"))
            if frame is None or time.time() - ft > 10 or not cam.get("enabled", True):
                if self.tracker.current and time.time() - self.tracker.last_seen > 30:
                    self._finish(self.tracker.flush(time.time()))
                continue
            sens = SENSITIVITY.get(cam.get("sensitivity", "medium"), SENSITIVITY["medium"])
            try:
                t1 = time.time()
                dets = self.det.detect(frame, cam.get("classes") or ["person"], sens["min_confidence"],
                                       sens["min_box_height"], cam.get("zone") or [])
                self.detect_ms = (time.time() - t1) * 1000
            except Exception:  # noqa: BLE001
                log.exception("detection failed on %s", self.cam_id)
                time.sleep(2)
                continue
            self.last_dets, self.dets_t = dets, ft
            kind, ev = self.tracker.update(dets, ft)
            if kind == "start":
                self._start(ev, frame, dets, cam)
            elif kind == "update":
                if ev.best_frame_t == ft:
                    self._snapshot(frame, dets, cam)
                self._save(ev)
            elif kind == "end":
                self._finish(ev)
        if self.tracker.current:
            self._finish(self.tracker.flush(time.time()))

    def _start(self, ev, frame, dets, cam):
        day = time.strftime("%Y-%m-%d", time.localtime(ev.start))
        self.event_id = ev.id = f"{self.cam_id}-{time.strftime('%Y%m%d-%H%M%S', time.localtime(ev.start))}-{int(ev.start * 10) % 10}"
        self.event_dir = self.data_dir / "events" / day / self.cam_id
        self.event_dir.mkdir(parents=True, exist_ok=True)
        jpeg = self._snapshot(frame, dets, cam)
        self._save(ev)
        log.info("%s: event start (%s)", self.cam_id, ev.summary)
        self.on_event("start", self.cam_id, self._row(ev), jpeg)

    def _snapshot(self, frame, dets, cam) -> bytes:
        jpeg = cv2.imencode(".jpg", draw(frame, dets, cam.get("zone") or []), [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes()
        if self.event_dir and self.event_id:
            (self.event_dir / f"{self.event_id}.jpg").write_bytes(jpeg)
        return jpeg

    def _rel(self, suffix):
        return str((self.event_dir / f"{self.event_id}{suffix}").relative_to(self.data_dir))

    def _row(self, ev, clip: str = "") -> dict:
        return dict(id=ev.id, camera=ev.camera, start=ev.start, end=ev.end, labels=ev.labels,
                    best_conf=ev.best_conf, snapshot=self._rel(".jpg"), clip=clip)

    def _save(self, ev, clip: str = ""):
        self.store.upsert(**self._row(ev, clip))

    def _finish(self, ev):
        if ev is None or not self.event_id:
            return
        ev.id = self.event_id
        self._save(ev)
        row = self._row(ev)
        self.on_event("end", self.cam_id, row, None)
        log.info("%s: event end (%s, %.0fs)", self.cam_id, ev.summary, (ev.end or ev.start) - ev.start)
        if self.record:
            threading.Thread(target=self._make_clip, args=(ev, self.event_dir, self.event_id), daemon=True).start()
        self.event_id = None

    def _make_clip(self, ev, event_dir: Path, event_id: str):
        time.sleep(6)  # let the recorder flush the last few seconds to disk
        e = self.settings.get("events")
        start = ev.start - e["pre_roll_s"]
        end = min((ev.end or ev.start) + 3, ev.start + e["max_clip_s"])
        out = event_dir / f"{event_id}.mp4"
        if cut_clip(self.data_dir, self.cam_id, start, end, out):
            rel = str(out.relative_to(self.data_dir))
            row = self.store.get(event_id)
            if row:
                self.store.upsert(**{k: row[k] for k in ("id", "camera", "start", "end", "labels", "best_conf", "snapshot")}, clip=rel)
                self.on_event("clip", self.cam_id, {**row, "clip": rel}, None)
