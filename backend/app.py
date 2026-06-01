"""FastAPI backend for the Navigation Assistance System."""

from __future__ import annotations

import asyncio
from io import BytesIO
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.config import BASE_DIR
from backend.database import add_log, analytics_summary, clear_logs, init_db, list_logs
from backend.detector import ObjectDetector
from backend.guidance import GuidanceConfig, GuidanceEngine
from backend.schemas import EmergencyRequest, RuntimeConfig, TextToSpeechRequest
from backend.services.websocket_manager import ConnectionManager

FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(
    title="Navigation Assistance System for Differently-Abled Passengers",
    version="1.0.0",
    description="Real-time object detection, smart navigation guidance, voice-ready output, SOS, and analytics.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/assets", StaticFiles(directory=FRONTEND_DIR / "assets"), name="assets")

manager = ConnectionManager()
detector = ObjectDetector(simulate_when_unavailable=True)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/")
def home() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/navigation")
def navigation() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "navigation.html")


@app.get("/analytics")
def analytics_page() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "analytics.html")


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "backend": "running",
        "model_ready": detector.is_model_ready,
        "frontend_dir": str(FRONTEND_DIR),
    }


@app.get("/api/logs")
def api_logs(limit: int = 100) -> dict[str, Any]:
    return {"logs": list_logs(limit=limit)}


@app.delete("/api/logs")
def api_clear_logs() -> dict[str, str]:
    clear_logs()
    return {"status": "cleared"}


@app.get("/api/analytics")
def api_analytics() -> dict[str, Any]:
    return analytics_summary()


@app.post("/api/sos")
def api_sos(payload: EmergencyRequest) -> dict[str, Any]:
    guidance = GuidanceEngine(GuidanceConfig(language=payload.language))
    decision = guidance.register_emergency()
    log = add_log(
        event_type="emergency",
        severity=decision.severity,
        instruction=decision.instruction,
        direction=decision.direction.value,
        objects=[],
        metadata={"note": payload.note or "SOS button pressed"},
    )
    return {"decision": decision.to_dict(), "log": log}


@app.post("/api/tts")
def api_text_to_speech(payload: TextToSpeechRequest) -> StreamingResponse:
    try:
        from gtts import gTTS
    except ModuleNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Missing gTTS. Install it with: python -m pip install gTTS",
        ) from exc

    audio = BytesIO()
    try:
        gTTS(text=payload.text, lang=payload.language).write_to_fp(audio)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Hindi TTS needs an internet connection or a local Hindi browser voice.",
        ) from exc
    audio.seek(0)
    return StreamingResponse(audio, media_type="audio/mpeg")


@app.websocket("/ws/navigation")
async def navigation_stream(websocket: WebSocket) -> None:
    await manager.connect(websocket)
    guidance = GuidanceEngine()
    frame_delay = 0.12
    latest_config = RuntimeConfig()

    try:
        while True:
            latest_config = await _read_optional_config(websocket, latest_config)
            guidance.update_config(**latest_config.model_dump())
            detector.set_demo_scenario(latest_config.demo_scenario)

            detected_frame = detector.read()
            decision = guidance.analyze(detected_frame.detections)
            payload = {
                "type": "navigation_frame",
                "frame": detected_frame.to_payload(include_image=True),
                "guidance": decision.to_dict(),
                "analytics": analytics_summary(),
            }

            if decision.should_speak:
                add_log(
                    event_type="guidance",
                    severity=decision.severity,
                    instruction=decision.instruction,
                    direction=decision.direction.value,
                    objects=[detection.label for detection in detected_frame.detections],
                    metadata={
                        "source": detected_frame.source,
                        "fps": detected_frame.fps,
                        "model_ready": detected_frame.model_ready,
                        "reason": decision.reason,
                    },
                )

            await manager.send_json(websocket, payload)
            await asyncio.sleep(0.35 if latest_config.battery_saver_mode else frame_delay)
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as exc:
        manager.disconnect(websocket)
        try:
            await websocket.close(code=1011, reason=str(exc))
        except Exception:
            pass


async def _read_optional_config(websocket: WebSocket, current: RuntimeConfig) -> RuntimeConfig:
    try:
        message = await asyncio.wait_for(websocket.receive_json(), timeout=0.001)
    except asyncio.TimeoutError:
        return current
    except Exception:
        return current

    if not isinstance(message, dict):
        return current
    if message.get("type") != "config":
        return current
    return RuntimeConfig(**{**current.model_dump(), **message.get("payload", {})})


@app.get("/{page_name}.html")
def static_html_page(page_name: str) -> FileResponse:
    allowed = {"index", "navigation", "analytics"}
    if page_name not in allowed:
        return FileResponse(FRONTEND_DIR / "index.html")
    return FileResponse(FRONTEND_DIR / f"{page_name}.html")
