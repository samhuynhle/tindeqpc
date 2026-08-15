# TindeqPC Project Knowledge Base

## Mission
Standalone PC application for Tindeq Progressor force load cells, providing high-frequency (80 Hz) real-time Bluetooth Low Energy (BLE) force streaming, Rate of Force Development (RFD) analytics, live interactive force curves, guided training protocols, and session data logging.

## Core Features
- **BLE Hardware Driver (`src/tindeq_ble.py`):** Communicates over BLE using `bleak` with support for Tag-Length-Value (TLV) command packets (`0x64` Tare, `0x65` Start Stream, `0x66` Stop Stream, `0x67` Battery). Includes a mock generator (`--mock`) for offline PC testing.
- **Signal Processor & Protocols (`src/tindeq_engine.py`):** Real-time moving average filter, $RFD_{100ms}$ and $RFD_{200ms}$ derivative calculations, peak force hold, and timer state machines for Max Hang (5s), RFD Explosive, Repeaters (7s/3s), and Critical Force (24 reps).
- **Web App Dashboard Server (`src/server.py` & `static/`):** FastAPI + WebSocket local server running on `http://localhost:8050`. Renders high-FPS HTML5 Canvas force curves, real-time SVG gauge meters, unit conversion (kg / lbs / N), and audio beep cues.
- **Data Persistence (`Data/`):** Stores timestamped raw telemetry CSVs locally.

## Project Structure
```
TindeqPC/
├── Data/                 # Recorded force session CSV files
├── docs/specs/           # Development specifications
│   └── tindeq_pc_app.md
├── static/               # Local Web Dashboard UI
│   ├── index.html
│   ├── style.css
│   └── app.js
├── src/                  # Core Python modules
│   ├── __init__.py
│   ├── tindeq_ble.py
│   ├── tindeq_engine.py
│   └── server.py
├── GEMINI.md             # Project domain knowledge
├── main.py               # Application launcher CLI
└── requirements.txt      # Python dependencies
```

## How to Run
```bash
# Launch in Mock Simulation Mode (Default)
python main.py --port 8050

# Launch with Real BLE Hardware
python main.py --ble --port 8050
```
---
*Maintained by Gemini CLI*
