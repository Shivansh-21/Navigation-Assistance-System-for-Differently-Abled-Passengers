# Navigation Assistance System for Differently-Abled Passengers

A real-time AI navigation assistant for visually impaired and differently-abled passengers. The system combines camera-based object detection, smart walking-direction guidance, bilingual voice/text instructions, accessibility-first UI, emergency alerts, and analytics logging.

## Current Build Status

The project now includes a functional backend + frontend demo:

- FastAPI backend with REST APIs and WebSocket live navigation stream.
- YOLOv8/OpenCV detector pipeline with simulation fallback.
- Smart bilingual guidance engine with cooldown logic.
- SQLite logs and analytics summary.
- Premium responsive frontend with landing, live navigation, SOS, accessibility controls, and analytics pages.
- Browser voice output for real-time English/Hindi guidance.

If YOLO weights or camera access are unavailable, the backend automatically uses simulation mode so the project remains demo-ready.

## Run Project

Start the backend and frontend together:

```bash
python app.py
```

Then open:

```text
http://127.0.0.1:8000
http://127.0.0.1:8000/navigation
http://127.0.0.1:8000/analytics
```

## Install Dependencies

For the lightweight demo:

```bash
python -m pip install -r requirements-demo.txt
```

For full YOLO/PyTorch support:

```bash
python -m pip install -r requirements.txt
```

## Backend Endpoints

```text
GET    /health
GET    /api/logs
DELETE /api/logs
GET    /api/analytics
POST   /api/sos
WS     /ws/navigation
```

## Project Structure

```text
navigation-assistance-system/
  backend/
    app.py
    detector.py
    guidance.py
    config.py
    database.py
    schemas.py
    services/
      websocket_manager.py
  frontend/
    index.html
    navigation.html
    analytics.html
    assets/
      css/styles.css
      js/app.js
      js/navigation.js
      js/analytics.js
  models/
    README.md
  data/
    sample_logs.json
  requirements.txt
```

## Core Idea

The detector identifies surrounding objects and estimates where they are in the camera frame. The guidance engine then divides the view into walking zones, checks whether the center path is blocked, prioritizes dangerous objects, and generates natural instructions such as:

- "Obstacle detected ahead. Please move slightly left for a safer path."
- "Person detected in front. Move right carefully."
- "Safe path ahead. You can continue forward."

Instructions are available in English and Hindi and include cooldown logic so the same message is not repeated every frame.
