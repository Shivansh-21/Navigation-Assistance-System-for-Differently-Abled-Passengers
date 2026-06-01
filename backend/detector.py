"""Real-time object detection pipeline for navigation assistance.

This module owns camera access, YOLOv8 inference, confidence filtering, frame
annotation, and a simulation fallback for machines that do not yet have a
camera/model installed. It is intentionally independent from the web framework
so it can be tested from scripts, FastAPI routes, or background workers.
"""

from __future__ import annotations

import base64
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

import cv2
import numpy as np

try:
    from ultralytics import YOLO
except Exception:  # pragma: no cover - handled at runtime for lightweight demos.
    YOLO = None  # type: ignore[assignment]

from backend.config import (
    DEFAULT_CONFIDENCE,
    DEFAULT_FRAME_HEIGHT,
    DEFAULT_FRAME_WIDTH,
    DEFAULT_IOU,
    DEFAULT_MODEL_NAME,
    MODEL_DIR,
)

LOGGER = logging.getLogger(__name__)


NAVIGATION_CLASS_ALIASES = {
    "person": "person",
    "car": "car",
    "bicycle": "bike",
    "motorcycle": "bike",
    "bus": "bus",
    "truck": "car",
    "traffic light": "traffic_signal",
    "stop sign": "traffic_signal",
    "bench": "bench",
    "chair": "chair",
    "backpack": "bag",
    "handbag": "bag",
    "suitcase": "bag",
    "door": "door",
    "stairs": "stairs",
    "staircase": "stairs",
    "pole": "pole",
    "wall": "wall",
    "zebra crossing": "zebra_crossing",
    "crosswalk": "zebra_crossing",
    "path opening": "path_opening",
    "obstacle": "obstacle",
    
}

PRIORITY_CLASSES = {
    "person",
    "car",
    "bike",
    "bus",
    "traffic_signal",
    "stairs",
    "pole",
    "wall",
    "obstacle",
    "zebra_crossing",
    "door",
    "chair",
    "bag",
    "bench",
    "path_opening",
}


@dataclass(slots=True)
class Detection:
    """Single normalized detection returned by the detector."""

    label: str
    raw_label: str
    confidence: float
    bbox: tuple[int, int, int, int]
    frame_width: int
    frame_height: int
    track_id: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def center(self) -> tuple[float, float]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2, (y1 + y2) / 2)

    @property
    def normalized_center(self) -> tuple[float, float]:
        cx, cy = self.center
        return (cx / max(self.frame_width, 1), cy / max(self.frame_height, 1))

    @property
    def area_ratio(self) -> float:
        x1, y1, x2, y2 = self.bbox
        box_area = max(x2 - x1, 0) * max(y2 - y1, 0)
        frame_area = max(self.frame_width * self.frame_height, 1)
        return box_area / frame_area

    @property
    def zone(self) -> str:
        cx, _ = self.normalized_center
        if cx < 0.34:
            return "left"
        if cx > 0.66:
            return "right"
        return "center"

    @property
    def distance_hint(self) -> str:
        """Estimate proximity from box size and vertical location.

        A monocular webcam cannot measure exact distance without calibration, so
        this hint uses area and lower-frame position as a practical navigation
        heuristic.
        """

        _, cy = self.normalized_center
        if self.area_ratio >= 0.18 or cy >= 0.72:
            return "near"
        if self.area_ratio >= 0.07 or cy >= 0.55:
            return "medium"
        return "far"

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "raw_label": self.raw_label,
            "confidence": round(self.confidence, 4),
            "bbox": self.bbox,
            "center": tuple(round(value, 4) for value in self.normalized_center),
            "zone": self.zone,
            "distance_hint": self.distance_hint,
            "area_ratio": round(self.area_ratio, 4),
            "track_id": self.track_id,
            "metadata": self.metadata,
        }


@dataclass(slots=True)
class DetectionFrame:
    """Detection result for one video frame."""

    detections: list[Detection]
    frame: np.ndarray | None
    annotated_frame: np.ndarray | None
    width: int
    height: int
    fps: float
    timestamp: float
    model_ready: bool
    source: str

    def to_payload(self, include_image: bool = True) -> dict[str, Any]:
        payload = {
            "timestamp": self.timestamp,
            "fps": round(self.fps, 2),
            "width": self.width,
            "height": self.height,
            "model_ready": self.model_ready,
            "source": self.source,
            "detections": [detection.to_dict() for detection in self.detections],
        }
        if include_image and self.annotated_frame is not None:
            payload["image"] = encode_frame_to_data_url(self.annotated_frame)
        return payload


class ObjectDetector:
    """YOLOv8 detector optimized for real-time navigation assistance."""

    def __init__(
        self,
        model_path: str | Path | None = None,
        confidence: float = DEFAULT_CONFIDENCE,
        iou: float = DEFAULT_IOU,
        device: str | None = None,
        frame_width: int = DEFAULT_FRAME_WIDTH,
        frame_height: int = DEFAULT_FRAME_HEIGHT,
        simulate_when_unavailable: bool = True,
    ) -> None:
        self.model_path = Path(model_path) if model_path else MODEL_DIR / DEFAULT_MODEL_NAME
        self.confidence = confidence
        self.iou = iou
        self.device = device
        self.frame_width = frame_width
        self.frame_height = frame_height
        self.simulate_when_unavailable = simulate_when_unavailable
        self.model: Any | None = None
        self.capture: cv2.VideoCapture | None = None
        self._last_frame_time = time.perf_counter()
        self._fps = 0.0
        self._simulation_tick = 0
        self.demo_scenario = "auto"

    @property
    def is_model_ready(self) -> bool:
        return self.model is not None

    def load_model(self) -> bool:
        """Load YOLOv8 model if available.

        Returns `True` when YOLO is ready. If the model is not present locally,
        Ultralytics may download official weights when network access is
        available. The app still works in simulation mode if loading fails.
        """

        if self.model is not None:
            return True
        if YOLO is None:
            LOGGER.warning("Ultralytics is unavailable; detector will use simulation mode.")
            return False
        try:
            model_source = str(self.model_path if self.model_path.exists() else DEFAULT_MODEL_NAME)
            self.model = YOLO(model_source)
            LOGGER.info("Loaded YOLOv8 model from %s", model_source)
            return True
        except Exception as exc:  # pragma: no cover - depends on local install/network.
            LOGGER.exception("Unable to load YOLOv8 model: %s", exc)
            self.model = None
            return False

    def start_camera(self, camera_index: int = 0) -> bool:
        """Open webcam and configure a stable frame size."""

        if self.capture and self.capture.isOpened():
            return True
        capture = cv2.VideoCapture(camera_index)
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.frame_width)
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.frame_height)
        if not capture.isOpened():
            LOGGER.warning("Camera %s could not be opened.", camera_index)
            capture.release()
            return False
        self.capture = capture
        return True

    def stop_camera(self) -> None:
        if self.capture:
            self.capture.release()
        self.capture = None

    def set_demo_scenario(self, scenario: str) -> None:
        allowed = {"auto", "person", "chair-left", "bag-right", "door-right", "stairs", "clear"}
        if scenario in allowed:
            self.demo_scenario = scenario

    def read(self) -> DetectionFrame:
        """Read one camera frame and run detection.

        If camera/model access is unavailable, the method returns realistic demo
        detections so the frontend and guidance logic remain usable during
        development or portfolio demos.
        """

        frame = self._read_camera_frame()
        if frame is None:
            return self._simulate_detection_frame()
        return self.detect_frame(frame, source="camera")

    def detect_frame(self, frame: np.ndarray, source: str = "upload") -> DetectionFrame:
        start = time.perf_counter()
        height, width = frame.shape[:2]
        detections: list[Detection] = []
        model_ready = self.load_model()

        if model_ready and self.model is not None:
            results = self.model.predict(
                source=frame,
                conf=self.confidence,
                iou=self.iou,
                verbose=False,
                device=self.device,
            )
            detections = self._parse_yolo_results(results, width, height)
        elif self.simulate_when_unavailable:
            detections = self._demo_detections(width, height)

        annotated = self.draw_detections(frame.copy(), detections)
        fps = self._update_fps(start)
        return DetectionFrame(
            detections=detections,
            frame=frame,
            annotated_frame=annotated,
            width=width,
            height=height,
            fps=fps,
            timestamp=time.time(),
            model_ready=model_ready,
            source=source,
        )

    def draw_detections(self, frame: np.ndarray, detections: Iterable[Detection]) -> np.ndarray:
        """Draw premium-style bounding boxes and walking-zone overlays."""

        height, width = frame.shape[:2]
        self._draw_zone_guides(frame, width, height)
        for detection in detections:
            color = self._color_for_detection(detection)
            x1, y1, x2, y2 = detection.bbox
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            label = f"{detection.label} {detection.confidence:.0%}"
            (text_w, text_h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
            cv2.rectangle(frame, (x1, max(y1 - text_h - 12, 0)), (x1 + text_w + 12, y1), color, -1)
            cv2.putText(
                frame,
                label,
                (x1 + 6, max(y1 - 7, text_h + 2)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
        return frame

    def _read_camera_frame(self) -> np.ndarray | None:
        if not self.capture or not self.capture.isOpened():
            if not self.start_camera():
                return None
        assert self.capture is not None
        ok, frame = self.capture.read()
        return frame if ok else None

    def _parse_yolo_results(self, results: Any, width: int, height: int) -> list[Detection]:
        detections: list[Detection] = []
        for result in results:
            names = getattr(result, "names", {}) or {}
            boxes = getattr(result, "boxes", None)
            if boxes is None:
                continue
            for box in boxes:
                confidence = float(box.conf[0])
                if confidence < self.confidence:
                    continue
                class_id = int(box.cls[0])
                raw_label = str(names.get(class_id, class_id)).lower().strip()
                label = NAVIGATION_CLASS_ALIASES.get(raw_label, raw_label.replace(" ", "_"))
                if label not in PRIORITY_CLASSES:
                    label = "obstacle"
                x1, y1, x2, y2 = [int(value) for value in box.xyxy[0].tolist()]
                detections.append(
                    Detection(
                        label=label,
                        raw_label=raw_label,
                        confidence=confidence,
                        bbox=(max(x1, 0), max(y1, 0), min(x2, width), min(y2, height)),
                        frame_width=width,
                        frame_height=height,
                    )
                )
        return detections

    def _simulate_detection_frame(self) -> DetectionFrame:
        width, height = self.frame_width, self.frame_height
        frame = np.zeros((height, width, 3), dtype=np.uint8)
        frame[:] = (20, 24, 35)
        cv2.putText(
            frame,
            "Simulation Mode - Camera or YOLO model not available",
            (32, 54),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (220, 230, 255),
            2,
            cv2.LINE_AA,
        )
        detections = self._demo_detections(width, height)
        annotated = self.draw_detections(frame, detections)
        return DetectionFrame(
            detections=detections,
            frame=frame,
            annotated_frame=annotated,
            width=width,
            height=height,
            fps=self._update_fps(time.perf_counter()),
            timestamp=time.time(),
            model_ready=False,
            source="simulation",
        )

    def _demo_detections(self, width: int, height: int) -> list[Detection]:
        self._simulation_tick += 1
        demo_sets = {
            "person": [("person", 0.88, (int(width * 0.42), int(height * 0.36), int(width * 0.58), int(height * 0.92)))],
            "chair-left": [("chair", 0.82, (int(width * 0.06), int(height * 0.48), int(width * 0.30), int(height * 0.88)))],
            "bag-right": [("bag", 0.84, (int(width * 0.72), int(height * 0.58), int(width * 0.91), int(height * 0.88)))],
            "door-right": [("door", 0.86, (int(width * 0.72), int(height * 0.20), int(width * 0.94), int(height * 0.86)))],
            "stairs": [("stairs", 0.9, (int(width * 0.34), int(height * 0.42), int(width * 0.66), int(height * 0.84)))],
            "clear": [("path_opening", 0.91, (int(width * 0.35), int(height * 0.38), int(width * 0.65), int(height * 0.98)))],
        }
        if self.demo_scenario == "auto":
            scenario_names = ["person", "chair-left", "bag-right", "door-right", "stairs", "clear"]
            scenario = scenario_names[(self._simulation_tick // 24) % len(scenario_names)]
        else:
            scenario = self.demo_scenario
        return [
            Detection(
                label=label,
                raw_label=label,
                confidence=confidence,
                bbox=bbox,
                frame_width=width,
                frame_height=height,
            )
            for label, confidence, bbox in demo_sets[scenario]
        ]

    def _draw_zone_guides(self, frame: np.ndarray, width: int, height: int) -> None:
        left_x = int(width * 0.34)
        right_x = int(width * 0.66)
        cv2.line(frame, (left_x, 0), (left_x, height), (80, 80, 95), 1)
        cv2.line(frame, (right_x, 0), (right_x, height), (80, 80, 95), 1)
        cv2.rectangle(frame, (left_x, int(height * 0.55)), (right_x, height), (42, 160, 95), 2)

    def _color_for_detection(self, detection: Detection) -> tuple[int, int, int]:
        if detection.label in {"car", "bus", "bike", "stairs", "traffic_signal"}:
            return (66, 66, 245)
        if detection.label in {"person", "obstacle", "wall", "pole"}:
            return (48, 126, 255)
        if detection.label in {"door", "path_opening", "zebra_crossing"}:
            return (75, 210, 120)
        return (245, 180, 55)

    def _update_fps(self, start: float) -> float:
        elapsed = max(time.perf_counter() - start, 1e-6)
        instant_fps = 1.0 / elapsed
        self._fps = instant_fps if self._fps == 0 else (self._fps * 0.85 + instant_fps * 0.15)
        return self._fps


def encode_frame_to_data_url(frame: np.ndarray, quality: int = 82) -> str:
    """Encode an OpenCV BGR frame as a browser-friendly JPEG data URL."""

    ok, buffer = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise ValueError("Could not encode frame as JPEG.")
    encoded = base64.b64encode(buffer).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"
