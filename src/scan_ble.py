"""
Tindeq BLE Device Discovery Tool
Scans for active Tindeq Progressor devices advertising over Bluetooth Low Energy.
"""

import asyncio
from bleak import BleakScanner

async def scan_tindeq():
    print("\n[+] Scanning for Bluetooth Low Energy (BLE) devices (5-second scan)...")
    devices = await BleakScanner.discover(timeout=5.0)
    
    tindeq_found = []
    all_devices = []
    
    for d in devices:
        name = d.name or "Unknown"
        addr = d.address
        all_devices.append((name, addr))
        if "progressor" in name.lower() or "tindeq" in name.lower():
            tindeq_found.append((name, addr))

    print("\n========================================================")
    print("BLE DISCOVERY RESULTS")
    print("========================================================")
    if tindeq_found:
        print(f"[SUCCESS] Found {len(tindeq_found)} Tindeq Device(s):")
        for name, addr in tindeq_found:
            print(f"   * Device Name: {name}")
            print(f"     MAC Address: {addr}\n")
    else:
        print("[WARNING] No device named 'Progressor' or 'Tindeq' was found.")
        print("          Ensure your Tindeq device is turned ON (green/blue LED active).")
        print("\nAll Nearby BLE Devices Detected:")
        for name, addr in all_devices[:10]:
            print(f"   * {name} ({addr})")
    print("========================================================\n")
    return tindeq_found

if __name__ == "__main__":
    asyncio.run(scan_tindeq())
