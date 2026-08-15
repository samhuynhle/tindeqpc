"""
Tindeq PC Web Application Server
FastAPI + WebSockets server providing live 80Hz force telemetry and protocol dashboard.
"""

import os
import asyncio
import json
import logging
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

from src.tindeq_ble import TindeqDriver
from src.tindeq_engine import SignalProcessor, ProtocolEngine

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("TindeqServer")

app = FastAPI(title="Tindeq Progressor PC Server")

# Serve static web frontend
STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Core App State (Default to Real BLE Hardware Mode)
driver = TindeqDriver(mock_mode=False)
processor = SignalProcessor()
protocol_engine = ProtocolEngine()

# Lock to prevent concurrent BLE connection attempts
_connect_lock = asyncio.Lock()

latest_telemetry = {
    "force_kg": 0.0,
    "peak_kg": 0.0,
    "rfd_100": 0.0,
    "rfd_200": 0.0,
    "state": "IDLE",
    "battery": 100.0,
    "connected": False,
    "mock": False
}

active_websockets = set()

def on_telemetry_sample(elapsed_s: float, raw_force_kg: float):
    filtered_force = processor.process_sample(elapsed_s, raw_force_kg)
    rfd_100 = processor.calculate_rfd(100)
    rfd_200 = processor.calculate_rfd(200)

    proto_res = protocol_engine.update(elapsed_s, filtered_force, rfd_100, rfd_200)

    global latest_telemetry
    latest_telemetry.update({
        "force_kg": filtered_force,
        "peak_kg": proto_res["peak_force"],
        "rfd_100": proto_res["rfd_100ms_max"],
        "rfd_200": proto_res["rfd_200ms_max"],
        "state": proto_res["state"],
        "connected": driver.is_connected,
        "mock": driver.mock_mode
    })

driver.set_callback(on_telemetry_sample)

# NOTE: No auto-connect on startup. User clicks "Connect" button to initiate BLE.
# This avoids race conditions where auto-connect holds the WinRT BLE radio
# and prevents the user-initiated connect from succeeding.

@app.get("/")
async def get_index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))

@app.websocket("/ws/telemetry")
async def websocket_telemetry(websocket: WebSocket):
    await websocket.accept()
    active_websockets.add(websocket)
    try:
        while True:
            await websocket.send_json(latest_telemetry)
            await asyncio.sleep(1.0 / 60.0) # 60 FPS UI streaming
    except WebSocketDisconnect:
        active_websockets.remove(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        if websocket in active_websockets:
            active_websockets.remove(websocket)

class StartProtocolReq(BaseModel):
    protocol: str = "Free Pull"

class SaveSessionReq(BaseModel):
    hand: str = "Right"
    edge_mm: str = "20"
    grip: str = "Half Crimp"

@app.post("/api/connect")
async def connect_ble():
    """Execute real hardware BLE scan & connection. Guarded by lock to prevent concurrent attempts."""
    async with _connect_lock:
        logger.info("[API] /api/connect called - starting BLE connection...")
        try:
            # driver.connect() internally does: scan -> pair -> GATT resolve -> tare -> start_stream
            success = await driver.connect()
            logger.info(f"[API] /api/connect result: connected={driver.is_connected}")
        except BaseException as e:
            logger.error(f"[API] /api/connect error: {e}")
    return {"connected": driver.is_connected, "mock": driver.mock_mode}

@app.post("/api/tare")
async def tare_device():
    await driver.tare()
    processor.reset()
    protocol_engine.reset_metrics()
    return {"status": "ok"}

@app.post("/api/start-protocol")
async def start_protocol(req: StartProtocolReq):
    protocol_engine.set_protocol(req.protocol)
    protocol_engine.start_protocol()
    return {"status": "started", "protocol": req.protocol}

@app.post("/api/stop-save")
async def stop_and_save(req: SaveSessionReq):
    saved_file = protocol_engine.save_session_csv(hand=req.hand, edge_mm=req.edge_mm, grip=req.grip)
    if saved_file:
        try:
            from src.analytics import TindeqAnalytics
            analytics = TindeqAnalytics()
            analytics.run()
        except Exception as e:
            logger.error(f"Failed to generate analytics: {e}")
    return {"status": "saved", "saved_file": saved_file}

def start_server(port: int = 8050, mock: bool = False):
    import uvicorn
    driver.mock_mode = mock
    uvicorn.run(app, host="127.0.0.1", port=port)

if __name__ == "__main__":
    start_server(port=8050, mock=False)
