"""
Sensor Data Quality Pipeline - Raw Data Generator
----------------------------------------------------
Generates synthetic sonar/telemetry-style sensor readings and writes
them to a raw CSV file. Deliberately injects missing values, out-of-range
readings, and duplicate rows, the same kinds of problems real sensor
feeds produce, so the staging layer has real work to do.

Run:
    python generate_raw_data.py
"""

import csv
import random
from datetime import datetime, timedelta

random.seed(42)  # reproducible runs

NUM_SENSORS = 5
HOURS = 24
READINGS_PER_HOUR = 4  # one every 15 minutes
OUTPUT_PATH = "raw_sensor_data.csv"

SENSOR_IDS = [f"S{str(i).zfill(2)}" for i in range(1, NUM_SENSORS + 1)]


def generate_reading(sensor_id: str, timestamp: datetime) -> dict:
    """
    Simulates one sensor reading. Each sensor has a baseline amplitude
    and frequency with normal noise on top, plus occasional anomalies
    (sudden amplitude spikes), missing values, and out-of-range glitches.
    """
    base_amplitude = {"S01": 2.0, "S02": 2.3, "S03": 1.8, "S04": 2.1, "S05": 1.9}[sensor_id]
    base_frequency = {"S01": 440, "S02": 450, "S03": 435, "S04": 445, "S05": 442}[sensor_id]

    amplitude = round(random.gauss(base_amplitude, 0.3), 3)
    frequency = round(random.gauss(base_frequency, 5), 2)
    noise_level = round(abs(random.gauss(0.15, 0.05)), 3)

    # ~3% chance of a real anomaly: amplitude spike
    is_anomaly = random.random() < 0.03
    if is_anomaly:
        amplitude = round(amplitude * random.uniform(3, 5), 3)

    # ~5% chance a field comes back missing (sensor dropout)
    if random.random() < 0.05:
        amplitude = ""
    if random.random() < 0.03:
        frequency = ""

    # ~2% chance of an impossible/out-of-range glitch (bad sensor read)
    if random.random() < 0.02:
        noise_level = -999.0  # clearly invalid, should get filtered downstream

    return {
        "timestamp": timestamp.isoformat(),
        "sensor_id": sensor_id,
        "amplitude": amplitude,
        "frequency": frequency,
        "noise_level": noise_level,
        "anomaly_flag": int(is_anomaly),
    }


def generate_dataset():
    rows = []
    start = datetime(2026, 6, 19, 0, 0, 0)

    for hour_step in range(HOURS * READINGS_PER_HOUR):
        ts = start + timedelta(minutes=15 * hour_step)
        for sensor_id in SENSOR_IDS:
            rows.append(generate_reading(sensor_id, ts))

    # Inject a handful of exact duplicate rows, a common real-world feed bug
    duplicates = random.sample(rows, 6)
    rows.extend(duplicates)

    random.shuffle(rows)
    return rows


def write_csv(rows, path):
    fieldnames = ["timestamp", "sensor_id", "amplitude", "frequency", "noise_level", "anomaly_flag"]
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    rows = generate_dataset()
    write_csv(rows, OUTPUT_PATH)
    print(f"Generated {len(rows)} raw rows ({NUM_SENSORS} sensors x {HOURS}h x {READINGS_PER_HOUR}/hr, plus 6 injected duplicates)")
    print(f"Saved to {OUTPUT_PATH}")
