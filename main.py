"""
TindeqPC Launcher CLI
Launch the standalone Tindeq Progressor PC Web Application.
"""

import argparse
import sys
import os

# Add project root to Python path
sys.path.insert(0, os.path.dirname(__file__))

def main():
    parser = argparse.ArgumentParser(description="TindeqPC: Real-Time Force Telemetry & Training Web App")
    parser.add_argument("--port", type=int, default=8050, help="Port to run local web app server on (Default: 8050)")
    parser.add_argument("--mock", action="store_true", help="Run in mock simulation mode (Default: Real BLE hardware mode)")

    args = parser.parse_args()

    use_mock = args.mock
    mode_str = "MOCK SIMULATION" if use_mock else "REAL BLE HARDWARE (Progressor_4284)"
    
    print("\n========================================================")
    print("JUST A DUDE'S TINDEQ")
    print("========================================================")
    print(f"Mode:       {mode_str}")
    print(f"Dashboard:  http://localhost:{args.port}")
    print("========================================================\n")

    from src.server import start_server
    start_server(port=args.port, mock=use_mock)

if __name__ == "__main__":
    main()
