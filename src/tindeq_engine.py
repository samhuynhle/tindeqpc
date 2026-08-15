"""
Tindeq Signal Processing & Protocol Engine
Handles real-time RFD (Rate of Force Development), filtering, protocol timers, continuous telemetry logging, and session export.
"""

import os
import csv
import time
from datetime import datetime
from collections import deque
from typing import List, Dict, Any, Optional

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "Data")
LOGS_DIR = os.path.join(DATA_DIR, "telemetry_logs")

class ContinuousLogger:
    def __init__(self, logs_dir: str = LOGS_DIR):
        self.logs_dir = logs_dir
        os.makedirs(self.logs_dir, exist_ok=True)
        self.current_date = datetime.now().strftime("%Y-%m-%d")
        self.file_path = os.path.join(self.logs_dir, f"Continuous_Telemetry_{self.current_date}.csv")
        self._ensure_header()

    def _ensure_header(self):
        if not os.path.exists(self.file_path):
            with open(self.file_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["datetime", "elapsed_s", "raw_force_kg", "filtered_force_kg", "rfd_100ms", "rfd_200ms", "state"])

    def log_sample(self, elapsed_s: float, raw_kg: float, filtered_kg: float, rfd_100: float, rfd_200: float, state: str):
        now_date = datetime.now().strftime("%Y-%m-%d")
        if now_date != self.current_date:
            self.current_date = now_date
            self.file_path = os.path.join(self.logs_dir, f"Continuous_Telemetry_{self.current_date}.csv")
            self._ensure_header()

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        with open(self.file_path, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([now_str, round(elapsed_s, 4), round(raw_kg, 2), round(filtered_kg, 2), round(rfd_100, 1), round(rfd_200, 1), state])


class SignalProcessor:
    def __init__(self, window_size: int = 5):
        self.window_size = window_size
        self.buffer = deque(maxlen=window_size)
        self.history = [] # list of (time, raw_kg, filtered_kg)

    def process_sample(self, timestamp: float, raw_force: float) -> float:
        self.buffer.append(raw_force)
        filtered_force = sum(self.buffer) / len(self.buffer)
        self.history.append((timestamp, raw_force, filtered_force))
        return round(filtered_force, 2)

    def calculate_rfd(self, dt_ms: int = 100) -> float:
        """Calculate Rate of Force Development (N/s or kg/s) over recent dt_ms window."""
        if len(self.history) < 2:
            return 0.0

        current_t, _, current_f = self.history[-1]
        target_t = current_t - (dt_ms / 1000.0)

        # Find closest point in history to target_t
        prev_sample = self.history[-1]
        for sample in reversed(self.history):
            if sample[0] <= target_t:
                prev_sample = sample
                break

        dt = current_t - prev_sample[0]
        df = current_f - prev_sample[2]
        if dt > 0:
            rfd_kg_s = df / dt
            return round(rfd_kg_s, 1)
        return 0.0

    def reset(self):
        self.buffer.clear()
        self.history.clear()


class ProtocolEngine:
    def __init__(self):
        self.active_protocol = "Free Pull"
        self.state = "IDLE" # IDLE, READY, WORK, REST, FINISHED
        self.work_duration = 5.0 # seconds
        self.rest_duration = 3.0 # seconds
        self.total_reps = 1
        self.current_rep = 1
        self.start_time = 0.0
        self.rep_start_time = 0.0
        self.peak_force = 0.0
        self.rfd_100ms_max = 0.0
        self.rfd_200ms_max = 0.0
        self.recorded_samples = []
        self.continuous_logger = ContinuousLogger()

    def set_protocol(self, name: str, work_s: float = 5.0, rest_s: float = 3.0, reps: int = 1):
        self.active_protocol = name
        self.work_duration = work_s
        self.rest_duration = rest_s
        self.total_reps = reps
        self.current_rep = 1
        self.state = "IDLE"
        self.reset_metrics()

    def reset_metrics(self):
        self.peak_force = 0.0
        self.rfd_100ms_max = 0.0
        self.rfd_200ms_max = 0.0
        self.recorded_samples.clear()

    def start_protocol(self):
        self.state = "WORK"
        self.start_time = time.time()
        self.rep_start_time = self.start_time
        self.current_rep = 1
        self.reset_metrics()

    def update(self, elapsed_s: float, force_kg: float, rfd_100: float, rfd_200: float) -> Dict[str, Any]:
        """Update protocol state timer, compute live metrics, and log continuous sample."""
        now = time.time()

        # Continuous Logging
        try:
            self.continuous_logger.log_sample(elapsed_s, force_kg, force_kg, rfd_100, rfd_200, self.state)
        except Exception:
            pass
        
        if self.state == "WORK":
            if force_kg > self.peak_force:
                self.peak_force = force_kg
            if rfd_100 > self.rfd_100ms_max:
                self.rfd_100ms_max = rfd_100
            if rfd_200 > self.rfd_200ms_max:
                self.rfd_200ms_max = rfd_200

            self.recorded_samples.append((elapsed_s, force_kg))

            # Timer check
            rep_elapsed = now - self.rep_start_time
            if rep_elapsed >= self.work_duration:
                if self.current_rep < self.total_reps:
                    self.state = "REST"
                    self.rep_start_time = now
                else:
                    self.state = "FINISHED"

        elif self.state == "REST":
            rep_elapsed = now - self.rep_start_time
            if rep_elapsed >= self.rest_duration:
                self.current_rep += 1
                self.state = "WORK"
                self.rep_start_time = now

        return {
            "protocol": self.active_protocol,
            "state": self.state,
            "current_rep": self.current_rep,
            "total_reps": self.total_reps,
            "peak_force": self.peak_force,
            "rfd_100ms_max": self.rfd_100ms_max,
            "rfd_200ms_max": self.rfd_200ms_max,
        }

    def save_session_csv(self, hand: str = "Right", edge_mm: str = "20", grip: str = "Half Crimp") -> Optional[str]:
        """Save recorded session payload to TindeqPC/Data/ as CSV."""
        if not self.recorded_samples:
            return None

        os.makedirs(DATA_DIR, exist_ok=True)
        timestamp_str = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        filename = f"Tindeq_{self.active_protocol.replace(' ', '_')}_{hand}_{edge_mm}mm_{timestamp_str}.csv"
        file_path = os.path.join(DATA_DIR, filename)

        with open(file_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["date", "tag", "hand", "protocol", "left max weight", "right max weight", "duration (s)"])
            
            l_max = self.peak_force if hand.lower() == "left" else 0.0
            r_max = self.peak_force if hand.lower() == "right" else 0.0
            tag_str = f"{edge_mm}mm {grip}"
            dur_s = round(self.recorded_samples[-1][0] - self.recorded_samples[0][0], 2)
            
            writer.writerow([timestamp_str, tag_str, hand, self.active_protocol, l_max, r_max, dur_s])
            writer.writerow([])
            writer.writerow(["timestamp_s", "weight_kg"])
            for sample in self.recorded_samples:
                writer.writerow([sample[0], sample[1]])

        return file_path
