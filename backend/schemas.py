"""Pydantic schemas for API and WebSocket payloads."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class RuntimeConfig(BaseModel):
    language: Literal["en", "hi", "both"] = "en"
    demo_scenario: Literal["auto", "person", "chair-left", "bag-right", "door-right", "stairs", "clear"] = "auto"
    battery_saver_mode: bool = False
    voice_only_mode: bool = False
    high_contrast_mode: bool = False
    large_font_mode: bool = False


class EmergencyRequest(BaseModel):
    language: Literal["en", "hi", "both"] = "en"
    note: str | None = None


class TextToSpeechRequest(BaseModel):
    text: str
    language: Literal["en", "hi"] = "hi"


class NavigationLog(BaseModel):
    id: int
    timestamp: str
    event_type: str
    severity: str
    instruction: str
    direction: str | None = None
    objects: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AnalyticsSummary(BaseModel):
    total_obstacles: int
    total_events: int
    total_alerts: int
    most_common_obstacle: str | None
    object_counts: dict[str, int]
    recent_logs: list[NavigationLog]
