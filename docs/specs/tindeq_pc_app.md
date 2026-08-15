# Spec: Standalone TindeqPC Live Force & Analytics Application
**Date:** 2026-08-14  
**Status:** Executing / Standalone Project  

---

### 1. Objective
Build a standalone PC application (`TindeqPC`) for Tindeq Progressor force load cells, enabling real-time Bluetooth Low Energy (BLE) live force streaming, high-frequency RFD (Rate of Force Development) calculations, interactive live visualization, guided protocols (Max Hang, Repeaters, Critical Force), and session CSV logging.

---

### 2. Architecture & File Layout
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

---

### 3. Implementation Details
- **`src/tindeq_ble.py`:** BLE Driver using `bleak` and TLV byte encoding (`0x64` Tare, `0x65` Start, `0x66` Stop, `0x67` Battery) with mock telemetry simulator.
- **`src/tindeq_engine.py`:** Signal processing, moving average, RFD slope calculation, protocol state machines, CSV logger to `TindeqPC/Data/`.
- **`src/server.py`:** FastAPI app with static file mounting and WebSocket `/ws/telemetry` streaming at 60 FPS.
- **`static/`:** High-aesthetic dark mode web app with SVG Gauge, HTML5 Canvas force curve, metric cards, unit toggles (kg, lbs, N), and Web Audio API beeps.
- **`main.py`:** CLI launcher (`python main.py [--port 8050] [--ble]`).

---

### 4. Verification Plan
- Verify clean server startup on `http://localhost:8050`.
- Test WebSocket connection and mock telemetry streaming.
- Verify session CSV export to `TindeqPC/Data/`.
