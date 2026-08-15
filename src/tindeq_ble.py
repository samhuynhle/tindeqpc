"""
Tindeq Progressor BLE Hardware Driver & Mock Simulator
UUIDs resolved from actual hardware GATT discovery on Progressor_4284.
Packet format: batched 122-byte notifications with header [0x01, len] + N x [uint32 time_us, float32 weight_kg]
"""

import asyncio
import struct
import time
import math
import logging
from typing import Callable, Optional
from bleak import BleakScanner, BleakClient

logger = logging.getLogger("TindeqBLE")

# ============================================================
# ACTUAL Tindeq Progressor BLE UUIDs (from Progressor_4284 GATT dump)
# ============================================================
SERVICE_UUID       = "7e4e1701-1ea6-40c9-9dcc-13d34ffead57"
DATA_POINT_UUID    = "7e4e1702-1ea6-40c9-9dcc-13d34ffead57"  # Notify
CONTROL_POINT_UUID = "7e4e1703-1ea6-40c9-9dcc-13d34ffead57"  # Write

# Known Target Hardware MAC
TARGET_MAC = "E1:EA:B8:E2:52:C5"

# TLV Command Tags
CMD_TARE = 0x64
CMD_START_WEIGHT = 0x65
CMD_STOP_WEIGHT = 0x66
CMD_GET_BATTERY = 0x67

# Response Tags
RESP_WEIGHT = 0x01

class TindeqDriver:
    def __init__(self, mock_mode: bool = False):
        self.mock_mode = mock_mode
        self.client: Optional[BleakClient] = None
        self.is_connected = False
        self.is_streaming = False
        self.tare_offset = 0.0
        self.callback: Optional[Callable[[float, float], None]] = None
        self._mock_task: Optional[asyncio.Task] = None
        self.battery_level = 100.0
        self.target_data_char = None
        self.target_ctrl_char = None
        self._start_mono_time = time.monotonic()

    def set_callback(self, cb: Callable[[float, float], None]):
        """Callback format: cb(elapsed_seconds, weight_kg)"""
        self.callback = cb

    async def connect(self, address_or_name: Optional[str] = None):
        """Connect to active Tindeq Progressor device over BLE."""
        self.is_connected = False
        self.is_streaming = False

        if self.mock_mode:
            self.is_connected = True
            logger.info("Connected to Tindeq Progressor (MOCK MODE).")
            return True

        logger.info("[BLE] Scanning for Tindeq Progressor (5s)...")
        
        target_device = None
        try:
            discovered = await BleakScanner.discover(timeout=5.0)
            for d in discovered:
                name = (d.name or "").lower()
                addr = (d.address or "").upper()
                if TARGET_MAC in addr or "progressor" in name or "tindeq" in name:
                    target_device = d
                    logger.info(f"[BLE] Found: {d.name} ({d.address})")
                    break
        except Exception as e:
            logger.error(f"[BLE] Scan error: {e}")

        if not target_device:
            logger.warning("[BLE] No Tindeq found. Is LED blinking?")
            return False

        try:
            self.client = BleakClient(target_device, timeout=15.0)
            await self.client.connect()
            logger.info(f"[BLE] Connected to {target_device.name}")

            # Resolve GATT chars by exact UUID match first, then fallback
            self.target_data_char = None
            self.target_ctrl_char = None

            for service in self.client.services:
                for char in service.characteristics:
                    uuid_lower = str(char.uuid).lower()
                    if "7e4e1702" in uuid_lower:
                        self.target_data_char = char
                    elif "7e4e1703" in uuid_lower:
                        self.target_ctrl_char = char
                    elif "7e44170f" in uuid_lower:
                        self.target_data_char = self.target_data_char or char
                    elif "7e44170e" in uuid_lower:
                        self.target_ctrl_char = self.target_ctrl_char or char

            if not self.target_data_char or not self.target_ctrl_char:
                logger.error("[BLE] GATT characteristics not found!")
                await self.client.disconnect()
                return False

            logger.info(f"[GATT] Data: {self.target_data_char.uuid}, Ctrl: {self.target_ctrl_char.uuid}")

            # Subscribe to notifications
            await self.client.start_notify(self.target_data_char, self._on_ble_notification)
            self.is_connected = True
            self._start_mono_time = time.monotonic()

            # Auto Tare & Start Stream
            await asyncio.sleep(0.3)
            await self.tare()
            await asyncio.sleep(0.3)
            await self.start_stream()
            logger.info("[BLE] Tare + stream started!")
            return True

        except BaseException as e:
            logger.error(f"[BLE ERROR] {e}")
            self.is_connected = False
            if self.client:
                try:
                    await self.client.disconnect()
                except Exception:
                    pass
            return False

    async def disconnect(self):
        await self.stop_stream()
        if self.client and self.client.is_connected:
            try:
                await self.client.disconnect()
            except Exception:
                pass
        self.is_connected = False

    async def tare(self):
        self.tare_offset = 0.0
        if self.mock_mode:
            return True
        if self.client and self.is_connected and self.target_ctrl_char:
            await self.client.write_gatt_char(self.target_ctrl_char, bytes([CMD_TARE, 0x00]))
            logger.info("[CMD] TARE sent")
            return True
        return False

    async def start_stream(self):
        if self.is_streaming:
            return True
        self.is_streaming = True
        if self.mock_mode:
            self._mock_task = asyncio.create_task(self._run_mock_stream())
            return True
        if self.client and self.is_connected and self.target_ctrl_char:
            await self.client.write_gatt_char(self.target_ctrl_char, bytes([CMD_START_WEIGHT, 0x00]))
            logger.info("[CMD] START_WEIGHT_MEAS sent")
            return True
        return False

    async def stop_stream(self):
        if not self.is_streaming:
            return True
        self.is_streaming = False
        if self.mock_mode:
            if self._mock_task:
                self._mock_task.cancel()
                self._mock_task = None
            return True
        if self.client and self.is_connected and self.target_ctrl_char:
            try:
                await self.client.write_gatt_char(self.target_ctrl_char, bytes([CMD_STOP_WEIGHT, 0x00]))
            except Exception:
                pass
            return True
        return False

    def _on_ble_notification(self, sender, data: bytearray):
        """Decode batched Tindeq notification packets.
        
        Format: [tag=0x01] [length] [N x (float32_le weight_kg, uint32_le time_us)]
        Each packet is typically 122 bytes = 2 header + 15 x 8-byte samples.
        Weight comes FIRST in each 8-byte sample pair.
        """
        if not data or len(data) < 4:
            return

        offset = 0
        tag = data[0]
        
        if tag == RESP_WEIGHT:
            # Batched weight packet: skip 2-byte header, parse 8-byte samples
            length = data[1]
            offset = 2
            payload = data[offset:offset + length]
        else:
            payload = data

        sample_size = 8  # float32 + uint32
        num_samples = len(payload) // sample_size

        for i in range(num_samples):
            chunk = payload[i * sample_size : (i + 1) * sample_size]
            if len(chunk) < sample_size:
                break
            try:
                # Weight FIRST, then timestamp (Tindeq actual byte order)
                weight_kg, time_us = struct.unpack("<fI", chunk)
                elapsed_s = round(time_us / 1_000_000.0, 4) if time_us > 0 else round(time.monotonic() - self._start_mono_time, 4)
                net_weight = max(0.0, weight_kg - self.tare_offset)
                if self.callback:
                    self.callback(elapsed_s, net_weight)
            except Exception:
                pass


    async def _run_mock_stream(self):
        """Simulate climbing force pull curves (80 Hz)."""
        start_time = time.time()
        while self.is_streaming:
            elapsed = time.time() - start_time
            cycle = elapsed % 10.0
            if 2.0 <= cycle <= 7.0:
                pull_t = cycle - 2.0
                weight = max(0.0, 48.0 * (1.0 - math.exp(-pull_t * 6.0)) + math.sin(pull_t * 25.0) * 0.8)
            else:
                weight = max(0.0, math.sin(elapsed * 5.0) * 0.15)
            if self.callback:
                self.callback(round(elapsed, 4), round(weight, 2))
            await asyncio.sleep(1.0 / 80.0)
