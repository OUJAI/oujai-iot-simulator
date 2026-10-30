import argparse
import json
import logging
import os
import random
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt
from dotenv import load_dotenv
from jsonschema import Draft202012Validator

PRESSURE_THRESHOLD_KPA = 1.80
TELEMETRY_TOPIC_PREFIX = "oujai/v1/beds"
HEARTBEAT_TOPIC = "oujai/v1/sim/status"
SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schemas" / "telemetry_event.schema.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("oujai-simulator")


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_canonical_30_beds() -> list[tuple[str, str]]:
    beds = []

    for i in range(1, 11):
        beds.append(("ER", f"ER-{i:02d}"))

    for i in range(1, 9):
        beds.append(("ICU", f"ICU-{i:02d}"))

    for i in range(1, 13):
        beds.append(("GW", f"GW-{i:02d}"))

    return beds


def load_schema_validator() -> Draft202012Validator:
    if not SCHEMA_PATH.is_file():
        raise FileNotFoundError(f"Telemetry schema not found: {SCHEMA_PATH}")

    with SCHEMA_PATH.open("r", encoding="utf-8") as schema_file:
        schema = json.load(schema_file)

    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def validate_telemetry(payload: dict, validator: Draft202012Validator) -> None:
    errors = sorted(
        validator.iter_errors(payload),
        key=lambda error: list(error.path),
    )

    if errors:
        details = "; ".join(error.message for error in errors)
        raise ValueError(f"Invalid telemetry payload: {details}")


def build_telemetry_message(
    department: str,
    bed_id: str,
    rng: random.Random,
    seq: int,
) -> tuple[str, dict]:
    is_occupied = rng.random() < 0.70

    pressure_kpa = (
        round(rng.uniform(3.2, 6.8), 2)
        if is_occupied
        else round(rng.uniform(0.0, 0.4), 2)
    )

    occupied_signal = pressure_kpa >= PRESSURE_THRESHOLD_KPA
    topic = f"{TELEMETRY_TOPIC_PREFIX}/{department}/{bed_id}/telemetry"

    payload = {
        "schema_version": "1.0",
        "event_id": f"evt-syn-{seq:06d}-{bed_id.lower()}",
        "timestamp_utc": utc_timestamp(),
        "department": department,
        "bed_id": bed_id,
        "pressure_kpa": pressure_kpa,
        "occupied_signal": occupied_signal,
        "sensor_health": "OK",
        "battery_pct": rng.randint(85, 100),
        "is_synthetic": True,
    }

    return topic, payload


def generate_cycle_batch(
    seed: int = 2026,
    cycle_index: int = 1,
) -> list[tuple[str, dict]]:
    if cycle_index < 1:
        raise ValueError("cycle_index must be greater than zero")

    rng = random.Random(seed + cycle_index)
    messages = []

    for idx, (department, bed_id) in enumerate(
        get_canonical_30_beds(),
        start=1,
    ):
        messages.append(
            build_telemetry_message(
                department,
                bed_id,
                rng,
                seq=cycle_index * 100 + idx,
            )
        )

    return messages


def build_heartbeat(seed: int) -> dict:
    return {
        "schema_version": "1.0",
        "timestamp_utc": utc_timestamp(),
        "active_beds": 30,
        "simulation_speed_multiplier": 1.0,
        "seed": seed,
    }


def publish_message(
    client: mqtt.Client,
    topic: str,
    payload: dict,
) -> None:
    result = client.publish(
        topic,
        json.dumps(payload),
        qos=1,
        retain=False,
    )

    if result.rc != mqtt.MQTT_ERR_SUCCESS:
        raise RuntimeError(
            f"MQTT publish failed for {topic}: {mqtt.error_string(result.rc)}"
        )

    result.wait_for_publish(timeout=10)

    if not result.is_published():
        raise TimeoutError(f"MQTT publish timed out for topic: {topic}")


def create_mqtt_client() -> mqtt.Client:
    client_id = os.getenv("MQTT_CLIENT_ID", "oujai-iot-simulator")

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
    )

    username = os.getenv("MQTT_USERNAME")
    password = os.getenv("MQTT_PASSWORD")

    if username:
        client.username_pw_set(username, password)

    return client


def run_simulation(cycles: int, seed: int) -> None:
    dry_run = os.getenv("SIM_DRY_RUN", "true").strip().lower() in {
        "1", "true", "yes", "on"
    }

    interval = float(os.getenv("SIM_INTERVAL_SECONDS", "5.0"))

    if interval < 0:
        raise ValueError("SIM_INTERVAL_SECONDS cannot be negative")

    validator = load_schema_validator()

    client = None
    connected_event = threading.Event()
    connection_result = {"error": None}

    if not dry_run:
        broker_host = os.getenv("MQTT_BROKER_HOST", "localhost")
        broker_port = int(os.getenv("MQTT_BROKER_PORT", "1883"))

        if not 1 <= broker_port <= 65535:
            raise ValueError("MQTT_BROKER_PORT must be between 1 and 65535")

        client = create_mqtt_client()

        def on_connect(client, userdata, flags, reason_code, properties):
            if reason_code.is_failure:
                connection_result["error"] = str(reason_code)
                logger.error("MQTT connection rejected: %s", reason_code)
            else:
                logger.info(
                    "Connected to MQTT broker at %s:%s",
                    broker_host,
                    broker_port,
                )

            connected_event.set()

        client.on_connect = on_connect
        client.connect(broker_host, broker_port, keepalive=60)
        client.loop_start()

        if not connected_event.wait(timeout=10):
            client.disconnect()
            client.loop_stop()
            raise TimeoutError(
                "Could not establish MQTT connection within 10 seconds"
            )

        if connection_result["error"] is not None:
            client.disconnect()
            client.loop_stop()
            raise ConnectionError(
                f"MQTT connection rejected: {connection_result['error']}"
            )

    try:
        for cycle in range(1, cycles + 1):
            batch = generate_cycle_batch(seed=seed, cycle_index=cycle)

            for topic, payload in batch:
                validate_telemetry(payload, validator)

                if dry_run:
                    print(f"{topic} -> {json.dumps(payload)}")
                else:
                    publish_message(client, topic, payload)

            heartbeat = build_heartbeat(seed)

            if dry_run:
                print(
                    f"{HEARTBEAT_TOPIC} -> {json.dumps(heartbeat)}"
                )
            else:
                publish_message(client, HEARTBEAT_TOPIC, heartbeat)

            logger.info(
                "Cycle %s/%s completed: 30 telemetry messages + 1 heartbeat",
                cycle,
                cycles,
            )

            if cycle < cycles and interval > 0:
                time.sleep(interval)

    finally:
        if client is not None:
            client.disconnect()
            client.loop_stop()


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(
        description="OUJAI 30-Bed MQTT Telemetry Simulator"
    )
    parser.add_argument(
        "--cycles",
        type=int,
        default=1,
        help="Number of telemetry cycles to publish",
    )

    args = parser.parse_args()

    if args.cycles < 1:
        parser.error("--cycles must be greater than zero")

    seed = int(os.getenv("SIM_SEED", "2026"))

    run_simulation(cycles=args.cycles, seed=seed)


if __name__ == "__main__":
    main()
