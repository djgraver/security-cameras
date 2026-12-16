from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from .detector import Detection


@dataclass
class Event:
    camera: str
    start: float
    end: float | None = None
    labels: dict[str, int] = field(default_factory=dict)
    best_conf: float = 0.0
    best_frame_t: float = 0.0
    id: str = ""

    @property
    def summary(self) -> str:
        parts = [f"{n}x {k}" if n > 1 else k for k, n in sorted(self.labels.items(), key=lambda kv: -kv[1])]
        return ", ".join(parts) or "activity"


class _Track:
    def __init__(self, d: Detection, t: float):
        self.label, self.box, self.first, self.last, self.moved_t = d.label, d.box, t, t, t

    def match(self, d: Detection) -> float:
        a, b = self.box, d.box
        ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
        iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
        inter = ix * iy
        union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
        return inter / union if union > 0 else 0.0


class EventTracker:
    """Turns per-frame detections into events, with debouncing and parked-car suppression.

    The same class is used by the live app and by the test harness, so test results
    match what the app would have alerted on.
    """

    def __init__(self, camera: str, hits=2, window=4, end_after_s=8.0, stationary_ignore_s=120.0):
        self.camera, self.hits, self.end_after_s, self.stationary_ignore_s = camera, hits, end_after_s, stationary_ignore_s
        self.recent: deque[bool] = deque(maxlen=window)
        self.tracks: list[_Track] = []
        self.current: Event | None = None
        self.last_seen = 0.0

    def _active(self, dets: list[Detection], t: float) -> list[Detection]:
        """Drop vehicles that are parked: never seen moving, or still for stationary_ignore_s."""
        keep, new_tracks = [], []
        for d in dets:
            best = max(self.tracks, key=lambda tr: tr.match(d) if tr.label == d.label else -1, default=None)
            iou = best.match(d) if best and best.label == d.label else 0.0
            if best and iou > 0.3:
                if iou < 0.85:  # it moved
                    best.moved_t = t
                best.box, best.last = d.box, t
                tr = best
            else:
                tr = _Track(d, t)
            new_tracks.append(tr)
            if d.label == "person":
                keep.append(d)  # people always count, even standing still (e.g. working at the gate)
            elif tr.moved_t > tr.first and t - tr.moved_t < self.stationary_ignore_s:
                keep.append(d)  # vehicles only count once they have moved: parked cars never alert
        self.tracks = [tr for tr in {id(x): x for x in new_tracks + self.tracks}.values() if t - tr.last < 30]
        return keep

    def update(self, dets: list[Detection], t: float) -> tuple[str | None, Event | None]:
        """Feed one analyzed frame. Returns ("start"|"update"|"end"|None, event)."""
        dets = self._active([d for d in dets if d.in_zone], t)
        self.recent.append(bool(dets))
        if dets:
            self.last_seen = t
        if self.current is None:
            if sum(self.recent) >= self.hits:
                self.current = Event(self.camera, start=t)
                self._add(dets, t)
                return "start", self.current
            return None, None
        if dets:
            self._add(dets, t)
            return "update", self.current
        if t - self.last_seen > self.end_after_s:
            ev, self.current = self.current, None
            ev.end = self.last_seen
            self.recent.clear()
            return "end", ev
        return None, self.current

    def _add(self, dets: list[Detection], t: float):
        ev = self.current
        counts: dict[str, int] = {}
        for d in dets:
            counts[d.label] = counts.get(d.label, 0) + 1
        for k, n in counts.items():
            ev.labels[k] = max(ev.labels.get(k, 0), n)
        top = max(d.conf for d in dets)
        if top > ev.best_conf:
            ev.best_conf, ev.best_frame_t = top, t

    def flush(self, t: float) -> Event | None:
        if self.current:
            ev, self.current = self.current, None
            ev.end = self.last_seen or t
            return ev
        return None
