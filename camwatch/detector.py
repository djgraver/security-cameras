from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Detection:
    label: str
    conf: float
    box: tuple[float, float, float, float]  # x1,y1,x2,y2 in pixels
    in_zone: bool = True

    @property
    def foot(self) -> tuple[float, float]:
        x1, y1, x2, y2 = self.box
        return ((x1 + x2) / 2, y2)


def zone_to_pixels(zone: list[list[float]], w: int, h: int) -> np.ndarray | None:
    if not zone:
        return None
    return np.array([[x * w, y * h] for x, y in zone], dtype=np.float32)


def in_zone(det: Detection, poly: np.ndarray | None) -> bool:
    """A detection counts if its feet (bottom-centre) or its centre is inside the zone."""
    if poly is None:
        return True
    x1, y1, x2, y2 = det.box
    pts = [det.foot, ((x1 + x2) / 2, (y1 + y2) / 2)]
    return any(cv2.pointPolygonTest(poly, (float(px), float(py)), False) >= 0 for px, py in pts)


class ObjectDetector:
    """YOLO wrapper. One instance can be shared by all cameras (calls are serialized)."""

    def __init__(self, model: str = "yolo11n.pt", imgsz: int = 640, threads: int = 2):
        from ultralytics import YOLO  # imported lazily so tools can run motion-only

        self.model = YOLO(model)
        self.threads = max(1, int(threads))
        self.names = self.model.names
        self.imgsz = imgsz
        import threading

        self._lock = threading.Lock()

    def detect(
        self,
        frame: np.ndarray,
        classes: list[str],
        min_conf: float,
        min_box_height: float = 0.0,
        zone: list[list[float]] | None = None,
    ) -> list[Detection]:
        h, w = frame.shape[:2]
        with self._lock:
            import torch

            # Ultralytics sets torch to (cores - 1) threads, up to 8, when it picks the device.
            # For one small image at a time that mostly burns CPU, so keep it low.
            if torch.get_num_threads() != self.threads:
                torch.set_num_threads(self.threads)
            res = self.model.predict(frame, imgsz=self.imgsz, conf=min(min_conf, 0.15), verbose=False)[0]
        poly = zone_to_pixels(zone or [], w, h)
        out: list[Detection] = []
        for cls, conf, box in zip(res.boxes.cls.tolist(), res.boxes.conf.tolist(), res.boxes.xyxy.tolist()):
            label = self.names[int(cls)]
            if label not in classes or conf < min_conf:
                continue
            if (box[3] - box[1]) / h < min_box_height:
                continue
            d = Detection(label, float(conf), tuple(box))
            d.in_zone = in_zone(d, poly)
            out.append(d)
        return out


class MotionDetector:
    """Classic pixel-change motion detection, roughly what the DVR does. Used as a baseline."""

    def __init__(self, sensitivity: float = 0.5):
        self.bg = cv2.createBackgroundSubtractorMOG2(history=200, varThreshold=16 + (1 - sensitivity) * 48, detectShadows=True)
        self.sensitivity = sensitivity

    def score(self, frame: np.ndarray, zone: list[list[float]] | None = None) -> float:
        """Returns the fraction of the zone (or frame) that changed."""
        small = cv2.resize(frame, (320, int(320 * frame.shape[0] / frame.shape[1])))
        mask = self.bg.apply(small)
        mask = (mask == 255).astype(np.uint8)  # drop shadow pixels (127)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        if zone:
            zm = np.zeros_like(mask)
            poly = zone_to_pixels(zone, mask.shape[1], mask.shape[0]).astype(np.int32)
            cv2.fillPoly(zm, [poly], 1)
            area = max(int(zm.sum()), 1)
            return float((mask & zm).sum()) / area
        return float(mask.mean())

    def triggered(self, score: float) -> bool:
        # Higher sensitivity -> lower threshold. 0.5 => 0.5% of the area changing.
        return score > 0.02 * (1 - self.sensitivity) + 0.0005


def draw(frame: np.ndarray, dets: list[Detection], zone: list[list[float]] | None = None) -> np.ndarray:
    img = frame.copy()
    h, w = img.shape[:2]
    if zone:
        poly = zone_to_pixels(zone, w, h).astype(np.int32)
        cv2.polylines(img, [poly], True, (0, 200, 255), 2)
    for d in dets:
        x1, y1, x2, y2 = map(int, d.box)
        color = (0, 220, 0) if d.in_zone else (120, 120, 120)
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
        cv2.putText(img, f"{d.label} {d.conf:.2f}", (x1, max(14, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
    return img
