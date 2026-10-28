from simulator.publisher import (
    PRESSURE_THRESHOLD_KPA,
    generate_cycle_batch,
    get_canonical_30_beds,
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
