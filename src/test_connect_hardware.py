"""
Test hardware connection for Progressor_4284 using ACTUAL GATT UUIDs.
Includes retry logic for WinRT BLE connection instability.
"""

import asyncio
import struct
from bleak import BleakClient, BleakScanner

DATA_CHAR = "7e4e1702-1ea6-40c9-9dcc-13d34ffead57"
CTRL_CHAR = "7e4e1703-1ea6-40c9-9dcc-13d34ffead57"

sample_count = 0

def notification_handler(sender, data):
    global sample_count
    sample_count += 1
    hex_str = data.hex()
    
    weight_str = ""
    if len(data) >= 8:
        try:
            time_us, w_val = struct.unpack("<If", data[:8])
            weight_str = f" | time_us={time_us} weight={w_val:.2f}kg"
        except Exception:
            pass
    elif len(data) >= 4:
        try:
            w_val = struct.unpack("<f", data[:4])[0]
            weight_str = f" | weight={w_val:.2f}kg"
        except Exception:
            pass
    
    print(f"  [{sample_count}] {len(data)}B: {hex_str}{weight_str}")

async def test_hardware():
    print("\n[+] Scanning for Tindeq Progressor...")
    
    device = await BleakScanner.find_device_by_filter(
        lambda d, ad: "progressor" in (d.name or "").lower(),
        timeout=6.0
    )

    if not device:
        print("[ERROR] No Tindeq found. Ensure LED is blinking.")
        return

    print(f"[+] Found: {device.name} ({device.address})")

    # Retry connection up to 3 times with increasing timeout
    client = BleakClient(device, timeout=15.0)
    for attempt in range(1, 4):
        try:
            print(f"[+] Connection attempt {attempt}/3...")
            await client.connect()
            if client.is_connected:
                print(f"[+] Connected on attempt {attempt}!")
                break
        except Exception as e:
            print(f"[!] Attempt {attempt} failed: {e}")
            await asyncio.sleep(2.0)
    
    if not client.is_connected:
        print("[ERROR] Could not connect after 3 attempts.")
        return

    try:
        # Subscribe to notifications on DATA char
        await client.start_notify(DATA_CHAR, notification_handler)
        print(f"[+] Subscribed to notify char: {DATA_CHAR}")
        
        # Tare
        print("[+] Sending TARE (0x64)...")
        await client.write_gatt_char(CTRL_CHAR, bytes([0x64, 0x00]))
        await asyncio.sleep(0.5)

        # Start weight stream
        print("[+] Sending START_WEIGHT (0x65)...")
        await client.write_gatt_char(CTRL_CHAR, bytes([0x65, 0x00]))
        
        print("[+] Streaming 4 seconds - PULL ON TINDEQ NOW!")
        await asyncio.sleep(4.0)

        # Stop
        print("[+] Sending STOP (0x66)...")
        await client.write_gatt_char(CTRL_CHAR, bytes([0x66, 0x00]))
        await client.stop_notify(DATA_CHAR)
        print(f"\n[RESULT] Total packets received: {sample_count}")
    finally:
        await client.disconnect()

if __name__ == "__main__":
    asyncio.run(test_hardware())
