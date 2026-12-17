from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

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


MODELS_DIR = Path(__file__).resolve().parent.parent / "models"
MODEL_FILES = {"fast": "yolo11n.onnx", "accurate": "yolo11s.onnx"}


class ObjectDetector:
    """YOLO11 person/vehicle detector running on ONNX Runtime (no PyTorch needed).

    One instance is shared by all cameras; calls are serialized and use a single CPU thread,
    which is the lightest way to run one small image at a time.
    """

    def __init__(self, model: str = "fast", threads: int = 1):
        import ast
        import threading

        import onnxruntime as ort

        if model.endswith(".pt"):
            model = "accurate" if "11s" in model else "fast"
        path = Path(model) if model.endswith(".onnx") else MODELS_DIR / MODEL_FILES.get(model, MODEL_FILES["fast"])
        so = ort.SessionOptions()
        so.intra_op_num_threads = max(1, int(threads))
        so.inter_op_num_threads = 1
        so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        so.add_session_config_entry("session.intra_op.allow_spinning", "0")  # don't busy-wait between calls
        self.sess = ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])
        inp = self.sess.get_inputs()[0]
        self.input_name = inp.name
        self.in_h, self.in_w = int(inp.shape[2]), int(inp.shape[3])
        meta = self.sess.get_modelmeta().custom_metadata_map
        self.names = ast.literal_eval(meta["names"]) if "names" in meta else {}
        self._lock = threading.Lock()

    def _letterbox(self, frame: np.ndarray):
        h, w = frame.shape[:2]
        r = min(self.in_w / w, self.in_h / h)
        nw, nh = int(round(w * r)), int(round(h * r))
        img = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA) if (nw, nh) != (w, h) else frame
        px, py = (self.in_w - nw) // 2, (self.in_h - nh) // 2
        canvas = np.full((self.in_h, self.in_w, 3), 114, np.uint8)
        canvas[py:py + nh, px:px + nw] = img
        blob = canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        return np.ascontiguousarray(blob), r, px, py

    def detect(self, frame: np.ndarray, classes: list[str], min_conf: float, min_box_height: float = 0.0,
               zone: list[list[float]] | None = None) -> list[Detection]:
        h, w = frame.shape[:2]
        blob, r, px, py = self._letterbox(frame)
        with self._lock:
            out = self.sess.run(None, {self.input_name: blob})[0][0]  # (84, N): 4 box + 80 class scores
        scores = out[4:]
        cls = scores.argmax(0)
        conf = scores[cls, np.arange(scores.shape[1])]
        keep = conf >= min_conf
        if not keep.any():
            return []
        cls, conf, box = cls[keep], conf[keep], out[:4, keep].T
        x1 = (box[:, 0] - box[:, 2] / 2 - px) / r
        y1 = (box[:, 1] - box[:, 3] / 2 - py) / r
        bw, bh = box[:, 2] / r, box[:, 3] / r
        idx = cv2.dnn.NMSBoxesBatched([[float(a), float(b), float(c), float(d)] for a, b, c, d in zip(x1, y1, bw, bh)],
                                      conf.tolist(), cls.tolist(), min_conf, 0.5)
        poly = zone_to_pixels(zone or [], w, h)
        dets: list[Detection] = []
        for i in np.array(idx).flatten():
            label = self.names.get(int(cls[i]), str(cls[i]))
            if label not in classes or bh[i] / h < min_box_height:
                continue
            bx = (max(0.0, float(x1[i])), max(0.0, float(y1[i])), min(w, float(x1[i] + bw[i])), min(h, float(y1[i] + bh[i])))
            d = Detection(label, float(conf[i]), bx)
            d.in_zone = in_zone(d, poly)
            dets.append(d)
        return dets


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
