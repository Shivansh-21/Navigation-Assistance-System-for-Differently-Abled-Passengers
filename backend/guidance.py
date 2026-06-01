"""Smart navigation guidance engine.

The engine converts raw detections into human-like, bilingual navigation
instructions. It continuously evaluates the environment, prioritizes dangerous
objects, calculates safe direction, and uses cooldown/position-change rules to
avoid repeating the same spoken guidance every video frame.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterable

from backend.config import (
    DEFAULT_GUIDANCE_COOLDOWN_SECONDS,
    DEFAULT_SIGNIFICANT_POSITION_DELTA,
    SUPPORTED_LANGUAGES,
)
from backend.detector import Detection


class SafeDirection(str, Enum):
    FORWARD = "forward"
    LEFT = "left"
    RIGHT = "right"
    STOP = "stop"
    CAUTION = "caution"


@dataclass(slots=True)
class GuidanceConfig:
    language: str = "en"
    cooldown_seconds: float = DEFAULT_GUIDANCE_COOLDOWN_SECONDS
    significant_position_delta: float = DEFAULT_SIGNIFICANT_POSITION_DELTA
    confidence_threshold: float = 0.35
    voice_only_mode: bool = False
    high_contrast_mode: bool = False
    large_font_mode: bool = False
    battery_saver_mode: bool = False


@dataclass(slots=True)
class GuidanceDecision:
    instruction: str
    spoken_instruction: str
    language: str
    direction: SafeDirection
    severity: str
    should_speak: bool
    reason: str
    detected_objects: list[dict[str, Any]]
    blocked_zones: dict[str, bool]
    priority_object: dict[str, Any] | None
    timestamp: float
    repeat_after_seconds: float
    accessibility: dict[str, bool] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "instruction": self.instruction,
            "spoken_instruction": self.spoken_instruction,
            "language": self.language,
            "direction": self.direction.value,
            "severity": self.severity,
            "should_speak": self.should_speak,
            "reason": self.reason,
            "detected_objects": self.detected_objects,
            "blocked_zones": self.blocked_zones,
            "priority_object": self.priority_object,
            "timestamp": self.timestamp,
            "repeat_after_seconds": self.repeat_after_seconds,
            "accessibility": self.accessibility,
        }


OBJECT_PRIORITY = {
    "stairs": 100,
    "car": 95,
    "bus": 95,
    "bike": 90,
    "traffic_signal": 88,
    "wall": 86,
    "pole": 84,
    "obstacle": 82,
    "person": 78,
    "chair": 66,
    "bag": 58,
    "bench": 54,
    "door": 42,
    "zebra_crossing": 36,
    "path_opening": 10,
}

DANGEROUS_OBJECTS = {
    "stairs",
    "car",
    "bus",
    "bike",
    "wall",
    "pole",
    "obstacle",
    "traffic_signal",
}

LABEL_TEXT = {
    "en": {
        "person": "person",
        "car": "car",
        "bike": "bike",
        "bus": "bus",
        "door": "door",
        "chair": "chair",
        "stairs": "stairs",
        "pole": "pole",
        "wall": "wall",
        "obstacle": "obstacle",
        "traffic_signal": "traffic signal",
        "zebra_crossing": "crosswalk",
        "bag": "bag",
        "bench": "bench",
        "path_opening": "path opening",
    },
    "hi": {
        "person": "व्यक्ति",
        "car": "कार",
        "bike": "बाइक",
        "bus": "बस",
        "door": "दरवाजा",
        "chair": "कुर्सी",
        "stairs": "सीढ़ियां",
        "pole": "खंभा",
        "wall": "दीवार",
        "obstacle": "रुकावट",
        "traffic_signal": "ट्रैफिक सिग्नल",
        "zebra_crossing": "जेब्रा क्रॉसिंग",
        "bag": "बैग",
        "bench": "बेंच",
        "path_opening": "खुला रास्ता",
    },
}

LABEL_TEXT["hi"] = {
    "person": "\u0935\u094d\u092f\u0915\u094d\u0924\u093f",
    "car": "\u0915\u093e\u0930",
    "bike": "\u092c\u093e\u0907\u0915",
    "bus": "\u092c\u0938",
    "door": "\u0926\u0930\u0935\u093e\u091c\u093e",
    "chair": "\u0915\u0941\u0930\u094d\u0938\u0940",
    "stairs": "\u0938\u0940\u0922\u093c\u093f\u092f\u093e\u0902",
    "pole": "\u0916\u0902\u092d\u093e",
    "wall": "\u0926\u0940\u0935\u093e\u0930",
    "obstacle": "\u0930\u0941\u0915\u093e\u0935\u091f",
    "traffic_signal": "\u091f\u094d\u0930\u0948\u092b\u093f\u0915 \u0938\u093f\u0917\u094d\u0928\u0932",
    "zebra_crossing": "\u091c\u0947\u092c\u094d\u0930\u093e \u0915\u094d\u0930\u0949\u0938\u093f\u0902\u0917",
    "bag": "\u092c\u0948\u0917",
    "bench": "\u092c\u0947\u0902\u091a",
    "path_opening": "\u0916\u0941\u0932\u093e \u0930\u093e\u0938\u094d\u0924\u093e",
}


class GuidanceEngine:
    """Stateful guidance engine with intelligent anti-spam behavior."""

    def __init__(self, config: GuidanceConfig | None = None) -> None:
        self.config = config or GuidanceConfig()
        self._last_spoken_key: str | None = None
        self._last_spoken_at = 0.0
        self._last_priority_center: tuple[float, float] | None = None
        self._last_direction: SafeDirection | None = None
        self._last_detection_signature: str | None = None

    def update_config(self, **updates: Any) -> GuidanceConfig:
        for key, value in updates.items():
            if not hasattr(self.config, key):
                continue
            if key == "language" and value not in SUPPORTED_LANGUAGES:
                continue
            setattr(self.config, key, value)
        return self.config

    def analyze(self, detections: Iterable[Detection | dict[str, Any]]) -> GuidanceDecision:
        """Return the next navigation decision for the current environment."""

        now = time.time()
        normalized = self._normalize_detections(detections)
        blocked_zones = self._calculate_blocked_zones(normalized)
        priority = self._select_priority_object(normalized)
        direction = self._calculate_safe_direction(blocked_zones, priority)
        severity = self._calculate_severity(priority, blocked_zones)
        instruction, reason = self._build_instruction(direction, priority, blocked_zones)
        signature = self._build_signature(direction, priority, blocked_zones)
        should_speak = self._should_speak(signature, priority, direction, now)

        if should_speak:
            self._last_spoken_key = signature
            self._last_spoken_at = now
            self._last_direction = direction
            self._last_detection_signature = signature
            self._last_priority_center = self._priority_center(priority)

        return GuidanceDecision(
            instruction=instruction,
            spoken_instruction=instruction,
            language=self.config.language,
            direction=direction,
            severity=severity,
            should_speak=should_speak,
            reason=reason,
            detected_objects=normalized,
            blocked_zones=blocked_zones,
            priority_object=priority,
            timestamp=now,
            repeat_after_seconds=self.config.cooldown_seconds,
            accessibility={
                "voice_only_mode": self.config.voice_only_mode,
                "high_contrast_mode": self.config.high_contrast_mode,
                "large_font_mode": self.config.large_font_mode,
                "battery_saver_mode": self.config.battery_saver_mode,
            },
        )

    def register_emergency(self) -> GuidanceDecision:
        """Create a high-priority SOS decision that should always be spoken."""

        now = time.time()
        instruction = self._text(
            en="Emergency alert activated. Please stay calm. Help notification has been saved.",
            hi="आपातकालीन अलर्ट सक्रिय हो गया है। कृपया शांत रहें। सहायता सूचना सेव कर दी गई है।",
        )
        self._last_spoken_key = f"emergency:{now}"
        self._last_spoken_at = now
        return GuidanceDecision(
            instruction=instruction,
            spoken_instruction=instruction,
            language=self.config.language,
            direction=SafeDirection.STOP,
            severity="critical",
            should_speak=True,
            reason="Emergency SOS was triggered by the user.",
            detected_objects=[],
            blocked_zones={"left": False, "center": False, "right": False},
            priority_object=None,
            timestamp=now,
            repeat_after_seconds=0,
            accessibility={
                "voice_only_mode": self.config.voice_only_mode,
                "high_contrast_mode": self.config.high_contrast_mode,
                "large_font_mode": self.config.large_font_mode,
                "battery_saver_mode": self.config.battery_saver_mode,
            },
        )

    def _normalize_detections(self, detections: Iterable[Detection | dict[str, Any]]) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        for item in detections:
            data = item.to_dict() if isinstance(item, Detection) else dict(item)
            confidence = float(data.get("confidence", 0.0))
            if confidence < self.config.confidence_threshold:
                continue
            label = str(data.get("label", "obstacle"))
            zone = str(data.get("zone") or self._zone_from_bbox(data))
            distance_hint = str(data.get("distance_hint") or self._distance_from_bbox(data))
            center = data.get("center") or self._center_from_bbox(data)
            area_ratio = float(data.get("area_ratio", self._area_from_bbox(data)))
            normalized.append(
                {
                    "label": label,
                    "display_label": self._label(label),
                    "confidence": confidence,
                    "zone": zone,
                    "distance_hint": distance_hint,
                    "center": center,
                    "area_ratio": area_ratio,
                    "bbox": data.get("bbox"),
                    "priority": self._priority_score(label, distance_hint, area_ratio, zone),
                }
            )
        normalized.sort(key=lambda detection: detection["priority"], reverse=True)
        return normalized

    def _calculate_blocked_zones(self, detections: list[dict[str, Any]]) -> dict[str, bool]:
        blocked = {"left": False, "center": False, "right": False}
        for detection in detections:
            label = detection["label"]
            zone = detection["zone"]
            if label in {"door", "zebra_crossing", "path_opening"}:
                continue
            if detection["distance_hint"] in {"near", "medium"} or detection["area_ratio"] >= 0.05:
                blocked[zone] = True
        return blocked

    def _select_priority_object(self, detections: list[dict[str, Any]]) -> dict[str, Any] | None:
        return detections[0] if detections else None

    def _calculate_safe_direction(
        self,
        blocked: dict[str, bool],
        priority: dict[str, Any] | None,
    ) -> SafeDirection:
        if not any(blocked.values()):
            return SafeDirection.FORWARD
        if blocked["center"] and blocked["left"] and blocked["right"]:
            return SafeDirection.STOP
        if blocked["center"] and priority and priority.get("distance_hint") == "near":
            return SafeDirection.STOP
        if blocked["center"]:
            if not blocked["left"]:
                return SafeDirection.LEFT
            if not blocked["right"]:
                return SafeDirection.RIGHT
            return SafeDirection.STOP
        if blocked["left"] and not blocked["center"]:
            return SafeDirection.RIGHT
        if blocked["right"] and not blocked["center"]:
            return SafeDirection.LEFT
        if priority and priority["label"] in DANGEROUS_OBJECTS:
            return SafeDirection.CAUTION
        return SafeDirection.FORWARD

    def _calculate_severity(self, priority: dict[str, Any] | None, blocked: dict[str, bool]) -> str:
        if blocked["center"] and (blocked["left"] or blocked["right"]):
            return "critical"
        if priority and priority["label"] in DANGEROUS_OBJECTS and priority["distance_hint"] == "near":
            return "critical"
        if any(blocked.values()):
            return "warning"
        return "safe"

    def _build_instruction(
        self,
        direction: SafeDirection,
        priority: dict[str, Any] | None,
        blocked: dict[str, bool],
    ) -> tuple[str, str]:
        if priority is None:
            return (
                self._text(
                    en="Safe path ahead. You can continue forward.",
                    hi="आगे रास्ता सुरक्षित है। आप आगे बढ़ सकते हैं।",
                ),
                "No relevant obstacle is currently blocking the walking path.",
            )

        label = priority["display_label"]
        zone = priority["zone"]

        if priority["label"] == "door":
            side = self._localized_side(zone)
            return (
                self._text(
                    en=f"Door detected on your {side}. Continue carefully.",
                    hi=f"आपके {side} दरवाजा मिला है। सावधानी से आगे बढ़ें।",
                ),
                f"Door detected in the {zone} zone.",
            )
        if priority["label"] == "zebra_crossing":
            return (
                self._text(
                    en="Crosswalk detected ahead. Stop briefly and check traffic before moving.",
                    hi="आगे जेब्रा क्रॉसिंग है। थोड़ा रुकें और ट्रैफिक देखकर आगे बढ़ें।",
                ),
                "Crosswalk requires caution before crossing.",
            )
        if priority["label"] == "path_opening" and not any(blocked.values()):
            return (
                self._text(
                    en="Path opening detected. Move forward safely.",
                    hi="खुला रास्ता मिला है। सुरक्षित रूप से आगे बढ़ें।",
                ),
                "An open walking path is visible.",
            )

        if direction == SafeDirection.STOP:
            return (
                self._text(
                    en=f"{label.title()} detected ahead. Stop, the path is blocked.",
                    hi=f"आगे {label} है। रुकें, रास्ता बंद है।",
                ),
                f"{priority['label']} is blocking the center path with limited side clearance.",
            )
        if direction == SafeDirection.LEFT:
            return (
                self._text(
                    en=f"{label.title()} detected ahead. Move slightly left ",
                    hi=f"आगे {label} है। सुरक्षित रास्ते के लिए थोड़ा बाएं जाएं।",
                ),
                f"{priority['label']} affects the {zone} zone; left side is safer.",
            )
        if direction == SafeDirection.RIGHT:
            return (
                self._text(
                    en=f"{label.title()} detected ahead. Move right ",
                    hi=f"आगे {label} है। कृपया सावधानी से दाएं जाएं।",
                ),
                f"{priority['label']} affects the {zone} zone; right side is safer.",
            )
        if direction == SafeDirection.CAUTION:
            return (
                self._text(
                    en=f"{label.title()} nearby. Continue slowly and stay alert.",
                    hi=f"{label} पास में है। धीरे चलें और सतर्क रहें।",
                ),
                f"{priority['label']} is nearby but not directly blocking the center.",
            )
        return (
            self._text(
                en="Safe path ahead. You can continue forward.",
                hi="आगे रास्ता सुरक्षित है। आप आगे बढ़ सकते हैं।",
            ),
            "Center walking zone is clear.",
        )

    def _should_speak(
        self,
        signature: str,
        priority: dict[str, Any] | None,
        direction: SafeDirection,
        now: float,
    ) -> bool:
        if self._last_spoken_key is None:
            return True
        if signature != self._last_spoken_key:
            return True
        if self._last_direction != direction:
            return True
        if self._priority_moved_significantly(priority):
            return True
        return (now - self._last_spoken_at) >= self.config.cooldown_seconds

    def _priority_moved_significantly(self, priority: dict[str, Any] | None) -> bool:
        current = self._priority_center(priority)
        previous = self._last_priority_center
        if current is None or previous is None:
            return False
        dx = abs(current[0] - previous[0])
        dy = abs(current[1] - previous[1])
        return max(dx, dy) >= self.config.significant_position_delta

    def _build_signature(
        self,
        direction: SafeDirection,
        priority: dict[str, Any] | None,
        blocked: dict[str, bool],
    ) -> str:
        label = priority["label"] if priority else "none"
        zone = priority["zone"] if priority else "none"
        distance = priority["distance_hint"] if priority else "clear"
        blocked_text = "".join(zone_name[0] for zone_name, value in blocked.items() if value) or "clear"
        return f"{direction.value}:{label}:{zone}:{distance}:{blocked_text}:{self.config.language}"

    def _priority_score(self, label: str, distance_hint: str, area_ratio: float, zone: str) -> float:
        base = OBJECT_PRIORITY.get(label, OBJECT_PRIORITY["obstacle"])
        distance_bonus = {"near": 35, "medium": 18, "far": 4}.get(distance_hint, 0)
        center_bonus = 15 if zone == "center" else 5
        area_bonus = min(area_ratio * 100, 25)
        return base + distance_bonus + center_bonus + area_bonus

    def _priority_center(self, priority: dict[str, Any] | None) -> tuple[float, float] | None:
        if not priority:
            return None
        center = priority.get("center")
        if isinstance(center, (list, tuple)) and len(center) == 2:
            return float(center[0]), float(center[1])
        return None

    def _label(self, label: str) -> str:
        if self.config.language == "both":
            english = LABEL_TEXT["en"].get(label, LABEL_TEXT["en"]["obstacle"])
            hindi = LABEL_TEXT["hi"].get(label, LABEL_TEXT["hi"]["obstacle"])
            return f"{english} / {hindi}"
        language = self.config.language if self.config.language in LABEL_TEXT else "en"
        return LABEL_TEXT[language].get(label, LABEL_TEXT[language]["obstacle"])

    def _localized_side(self, zone: str) -> str:
        if self.config.language == "hi":
            return {"left": "बाएं", "right": "दाएं", "center": "सामने"}.get(zone, "सामने")
        return {"left": "left", "right": "right", "center": "front"}.get(zone, "front")

    def _text(self, en: str, hi: str) -> str:
        hindi = self._repair_hindi_text(hi)
        if self.config.language == "hi":
            return hindi
        if self.config.language == "both":
            return f"{en} {hindi}"
        return en

    def _repair_hindi_text(self, value: str) -> str:
        repaired: list[str] = []
        segment: list[str] = []
        for char in value:
            if self._can_encode_cp1252(char):
                segment.append(char)
                continue
            if segment:
                repaired.append(self._decode_latin1_segment("".join(segment)))
                segment = []
            repaired.append(char)
        if segment:
            repaired.append(self._decode_latin1_segment("".join(segment)))
        return "".join(repaired)

    def _decode_latin1_segment(self, value: str) -> str:
        try:
            return value.encode("cp1252").decode("utf-8")
        except UnicodeError:
            return value

    def _can_encode_cp1252(self, value: str) -> bool:
        try:
            value.encode("cp1252")
        except UnicodeError:
            return False
        return True

    def _zone_from_bbox(self, data: dict[str, Any]) -> str:
        center = self._center_from_bbox(data)
        if center[0] < 0.34:
            return "left"
        if center[0] > 0.66:
            return "right"
        return "center"

    def _distance_from_bbox(self, data: dict[str, Any]) -> str:
        area = self._area_from_bbox(data)
        center = self._center_from_bbox(data)
        if area >= 0.18 or center[1] >= 0.72:
            return "near"
        if area >= 0.07 or center[1] >= 0.55:
            return "medium"
        return "far"

    def _center_from_bbox(self, data: dict[str, Any]) -> tuple[float, float]:
        bbox = data.get("bbox") or (0, 0, 0, 0)
        width = float(data.get("frame_width") or data.get("width") or 1)
        height = float(data.get("frame_height") or data.get("height") or 1)
        x1, y1, x2, y2 = [float(value) for value in bbox]
        return ((x1 + x2) / 2 / max(width, 1), (y1 + y2) / 2 / max(height, 1))

    def _area_from_bbox(self, data: dict[str, Any]) -> float:
        bbox = data.get("bbox") or (0, 0, 0, 0)
        width = float(data.get("frame_width") or data.get("width") or 1)
        height = float(data.get("frame_height") or data.get("height") or 1)
        x1, y1, x2, y2 = [float(value) for value in bbox]
        return max(x2 - x1, 0) * max(y2 - y1, 0) / max(width * height, 1)
