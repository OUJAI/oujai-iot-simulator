# OUJAI — IoT Bed-Pressure Telemetry Simulator (`oujai-iot-simulator`)

## 1. Project Name and Summary
**`oujai-iot-simulator`** is the Python MQTT telemetry generator for **OUJAI — Hospital Digital Twin**. It simulates physical mattress pressure sensors across all **30 hospital beds** (`ER-01..10`, `ICU-01..08`, `GW-01..12`), publishing JSON telemetry payloads to Eclipse Mosquitto on `oujai/v1/beds/{department}/{bed_id}/telemetry` and periodic simulator heartbeats on `oujai/v1/sim/status`.

## 2. Purpose and Responsibilities
- Deterministically simulate physical bed load-cell pressure signals (`pressure_kpa`, `occupied_signal`, `sensor_health`, `battery_pct`) for all 30 beds.
- **Planned, not yet implemented:** injectable scenarios such as sensor faults and premature pressure during `CLEANING`. These require implementation and integration with backend operational-state context.
- Validate outgoing payloads against the canonical schema (`schemas/telemetry_event.schema.json`) before publishing.

## 3. Scope and Explicit Exclusions
- **In Scope:** Python telemetry generator, `paho-mqtt` publisher, JSON schema validator, and `pytest` unit tests.
- **Planned:** Scenario injection modes. They are not part of the current implementation.
- **Explicit Exclusions:** Direct database writes to PostgreSQL (only `oujai-backend` writes to PostgreSQL), and direct overwrites of staff operational states (`RESERVED`, `CLEANING`, `MAINTENANCE`).

## 4. Primary Owner and Supporting Contributors
- **Primary Owner:** Member 2 — DS-1: Data Engineering and IoT Simulation (`<GITHUB_USERNAME_DS1>`)
- **Supporting Contributors:**
  - Member 1 — IT (`<GITHUB_USERNAME_IT>`): Mosquitto broker configuration & backend consumer integration

## 5. Technology Stack and Prerequisites
- Python 3.11+
- `paho-mqtt` 2.0+
- `jsonschema` (Draft 2020-12 telemetry contract validation)
- `python-dotenv` (environment variable loading)
- `pytest`

## 6. Installation and Setup Instructions
```bash
git clone https://github.com/oujai/oujai-iot-simulator.git
cd oujai-iot-simulator
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## 7. Required Environment Variables
See [`.env.example`](./.env.example):
- `MQTT_BROKER_HOST`: Mosquitto hostname (default `localhost` or `mosquitto` in Docker)
- `MQTT_BROKER_PORT`: Mosquitto port (default `1883`)
- `SIM_INTERVAL_SECONDS`: Publish interval in seconds (default `5.0`)
- `SIM_SEED`: Deterministic random seed (default `2026`)
- `SIM_DRY_RUN`: Set `true` to print validated MQTT messages to stdout without requiring an active broker

## 8. Exact Commands to Run the Repository Locally
```bash
# Run a single deterministic 30-bed dry-run cycle (no external broker required)
SIM_DRY_RUN=true python3 -m simulator.publisher --cycles 1
```

## 9. Expected Successful Startup Result
Outputs 30 validated JSON telemetry events covering `ER-01..10`, `ICU-01..08`, and `GW-01..12` plus 1 heartbeat message on `oujai/v1/sim/status`.

## 10. Testing Commands and Expected Results
```bash
pytest -v
```
Expected result: All tests in `tests/test_simulator.py` pass (`PASSED`), confirming 30 unique bed topics, schema validity, pressure threshold consistency (`pressure_kpa >= 1.8 <=> occupied_signal == True`), and `is_synthetic == True`.

## 11. Folder Structure
```text
oujai-iot-simulator/
├── .env.example                        # Proposed template environment variables
├── .gitignore                          # Python ignore rules
├── README.md                           # Repository documentation
├── requirements.txt                    # Python simulator dependencies
├── schemas/
│   └── telemetry_event.schema.json     # JSON Schema matching oujai-docs contract
├── simulator/
│   ├── __init__.py
│   └── publisher.py                    # 30-bed telemetry generator & MQTT publisher
└── tests/
    └── test_simulator.py               # Unit tests for topics, bounds & schema compliance
```

## 12. MQTT Topics and Schemas Owned by This Repository
- **Telemetry Topic:** `oujai/v1/beds/{department}/{bed_id}/telemetry`
- **Heartbeat Topic:** `oujai/v1/sim/status`
- **JSON Schema:** `schemas/telemetry_event.schema.json`

## 13. Dependencies on Other OUJAI Repositories
- [`oujai-docs`](https://github.com/oujai/oujai-docs): Follows the MQTT contract in `contracts/INTERFACE_CONTRACTS.md`.
- [`oujai-infrastructure`](https://github.com/oujai/oujai-infrastructure): Connects to the Mosquitto container.
- [`oujai-backend`](https://github.com/oujai/oujai-backend): Consumes the published MQTT messages.

## 14. How to Contribute
Branch from `main` (`feat/<id>-<slug>`), ensure `pytest -v` passes, and submit a PR reviewed by Member 2 (DS-1).

## 15. Troubleshooting
- **Simulator exits with `ConnectionRefusedError`:** Either start Mosquitto via `oujai-infrastructure` (`docker compose up -d mosquitto`) or run with `SIM_DRY_RUN=true`.

## 16. Security and Synthetic-Data Requirements
Every MQTT payload must contain `"is_synthetic": true` and synthetic event IDs (`evt-syn-*`).

## 17. Definition of Done
- [x] Generates telemetry for all 30 canonical beds (`ER=10`, `ICU=8`, `GW=12`).
- [x] Topic format strictly matches `oujai/v1/beds/{department}/{bed_id}/telemetry`.
- [x] Verified by automated `pytest` suite.

## 18. Related Repositories
- Central Contracts: [`oujai-docs`](https://github.com/oujai/oujai-docs)
- Backend Consumer: [`oujai-backend`](https://github.com/oujai/oujai-backend)
- Infrastructure & Mosquitto: [`oujai-infrastructure`](https://github.com/oujai/oujai-infrastructure)
