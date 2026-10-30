import pytest

from simulator.publisher import (
    PRESSURE_THRESHOLD_KPA,
    build_heartbeat,
    generate_cycle_batch,
    get_canonical_30_beds,
    load_schema_validator,
    publish_message,
    run_simulation,
    validate_telemetry,
)

def test_canonical_30_beds_count_and_departments():
    beds = get_canonical_30_beds()
    assert len(beds) == 30
    assert sum(1 for d, _ in beds if d == "ER") == 10
    assert sum(1 for d, _ in beds if d == "ICU") == 8
    assert sum(1 for d, _ in beds if d == "GW") == 12

def test_generated_batch_topics_and_threshold_consistency():
    batch = generate_cycle_batch(seed=2026, cycle_index=1)
    assert len(batch) == 30
    for topic, payload in batch:
        dept = payload["department"]
        bed_id = payload["bed_id"]
        assert topic == f"oujai/v1/beds/{dept}/{bed_id}/telemetry"
        assert payload["is_synthetic"] is True
        assert payload["event_id"].startswith("evt-syn-")
        assert (payload["pressure_kpa"] >= PRESSURE_THRESHOLD_KPA) == payload["occupied_signal"]

def test_all_generated_messages_match_json_schema():
    validator = load_schema_validator()
    batch = generate_cycle_batch(seed=2026, cycle_index=1)

    assert len(batch) == 30

    for topic, payload in batch:
        validate_telemetry(payload, validator)


def test_invalid_telemetry_is_rejected():
    validator = load_schema_validator()
    payload = generate_cycle_batch()[0][1].copy()
    payload["schema_version"] = "2.0"

    with pytest.raises(ValueError, match="Invalid telemetry payload"):
        validate_telemetry(payload, validator)


def test_heartbeat_contract_fields():
    heartbeat = build_heartbeat(seed=2026)

    assert heartbeat["schema_version"] == "1.0"
    assert heartbeat["active_beds"] == 30
    assert heartbeat["simulation_speed_multiplier"] == 1.0
    assert heartbeat["seed"] == 2026
    assert "timestamp_utc" in heartbeat


def test_mqtt_publish_uses_qos_one_and_no_retain():
    class FakeResult:
        rc = 0

        def wait_for_publish(self, timeout):
            assert timeout == 10

        def is_published(self):
            return True

    class FakeClient:
        def __init__(self):
            self.arguments = None

        def publish(self, topic, payload, qos, retain):
            self.arguments = (topic, payload, qos, retain)
            return FakeResult()

    client = FakeClient()
    publish_message(client, "oujai/test", {"test": True})

    assert client.arguments[0] == "oujai/test"
    assert client.arguments[2] == 1
    assert client.arguments[3] is False


def test_dry_run_outputs_30_telemetry_messages_and_heartbeat(
    monkeypatch,
    capsys,
):
    monkeypatch.setenv("SIM_DRY_RUN", "true")
    monkeypatch.setenv("SIM_INTERVAL_SECONDS", "0")

    run_simulation(cycles=1, seed=2026)

    output = capsys.readouterr().out.splitlines()

    telemetry_lines = [
        line for line in output
        if "/telemetry ->" in line
    ]

    heartbeat_lines = [
        line for line in output
        if line.startswith("oujai/v1/sim/status ->")
    ]

    assert len(telemetry_lines) == 30
    assert len(heartbeat_lines) == 1



def test_mqtt_connection_rejection_is_reported(monkeypatch):
    from simulator import publisher

    class FakeReasonCode:
        is_failure = True

        def __str__(self):
            return "Not authorized"

    class FakeClient:
        def __init__(self):
            self.on_connect = None
            self.disconnected = False
            self.loop_stopped = False

        def connect(self, host, port, keepalive):
            pass

        def loop_start(self):
            self.on_connect(
                self,
                None,
                None,
                FakeReasonCode(),
                None,
            )

        def disconnect(self):
            self.disconnected = True

        def loop_stop(self):
            self.loop_stopped = True

    fake_client = FakeClient()

    monkeypatch.setenv("SIM_DRY_RUN", "false")
    monkeypatch.setenv("MQTT_BROKER_HOST", "localhost")
    monkeypatch.setenv("MQTT_BROKER_PORT", "1883")
    monkeypatch.setattr(
        publisher,
        "create_mqtt_client",
        lambda: fake_client,
    )

    with pytest.raises(ConnectionError, match="MQTT connection rejected"):
        publisher.run_simulation(cycles=1, seed=2026)

    assert fake_client.disconnected is True
    assert fake_client.loop_stopped is True
