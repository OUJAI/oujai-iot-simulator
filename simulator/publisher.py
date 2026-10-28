import argparse
import json
import os
import random
from datetime import datetime, timezone

PRESSURE_THRESHOLD_KPA = 1.80

def get_canonical_30_beds() -> list[tuple[str, str]]:
    beds: list[tuple[str, str]] = []
    for i in range(1, 11):
        beds.append(("ER", f"ER-{i:02d}"))
    for i in range(1, 9):
        beds.append(("ICU", f"ICU-{i:02d}"))
    for i in range(1, 13):
        beds.append(("GW", f"GW-{i:02d}"))
    return beds

def build_telemetry_message(department: str, bed_id: str, rng: random.Random, seq: int) -> tuple[str, dict]:
    is_occupied = rng.random() < 0.70
    pressure_kpa = round(rng.uniform(3.2, 6.8), 2) if is_occupied else round(rng.uniform(0.0, 0.4), 2)
    occupied_signal = pressure_kpa >= PRESSURE_THRESHOLD_KPA
    topic = f"oujai/v1/beds/{department}/{bed_id}/telemetry"
    payload = {
        "schema_version": "1.0",
        "event_id": f"evt-syn-{seq:06d}-{bed_id.lower()}",
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "department": department,
        "bed_id": bed_id,
        "pressure_kpa": pressure_kpa,
        "occupied_signal": occupied_signal,
        "sensor_health": "OK",
        "battery_pct": rng.randint(85, 100),
        "is_synthetic": True,
    }
    return topic, payload

def generate_cycle_batch(seed: int = 2026, cycle_index: int = 1) -> list[tuple[str, dict]]:
    rng = random.Random(seed + cycle_index)
    messages = []
    for idx, (dept, bed_id) in enumerate(get_canonical_30_beds(), start=1):
        messages.append(build_telemetry_message(dept, bed_id, rng, seq=cycle_index * 100 + idx))
    return messages

def main():
    parser = argparse.ArgumentParser(description="OUJAI 30-Bed MQTT Telemetry Simulator")
    parser.add_argument("--cycles", type=int, default=1)
    args = parser.parse_args()
    seed = int(os.getenv("SIM_SEED", "2026"))
    for c in range(1, args.cycles + 1):
        batch = generate_cycle_batch(seed=seed, cycle_index=c)
        for topic, payload in batch:
            print(f"{topic} -> {json.dumps(payload)}")

if __name__ == "__main__":
    main()
