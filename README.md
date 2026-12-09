# AI-Assisted Real-Time IoT Monitoring Dashboard

Course project for **Programming with Python**, 2026.

## Features

- Paho MQTT v2 subscriptions for all five Arduino UNO R4 WiFi topics
- Thread-safe sensor storage (`threading.RLock`) with 30-point per-topic history
- JSON, sensor-key, and scalar MQTT payload parsing with strict malformed/null/`NaN` rejection
- Unsupported-topic rejection and non-crashing callback error reporting
- Automatic Paho MQTT reconnect (`reconnect_delay_set`, `connect_async`, `loop_start`)
- Flask JSON APIs (`/api/sensors`, `/api/status`, `/health`) and auto-refreshing SVG sparkline dashboard
- Operational offline mode even before sensor data arrives
- 26+ unit tests independent of physical Arduino hardware or a live MQTT broker
- Docker and Jenkins CI/CD (`Jenkinsfile`) configuration
- Ollama + Aider RAG-enabled coding agent (`agent/agent.py`)

## MQTT Topics & Investigation (Task 1)

Subscribed topics:
- `arduino/thermo`
- `arduino/distance`
- `arduino/knob`
- `arduino/movement`
- `arduino/buttons`

Default broker: `192.168.232.253:1883`.

To inspect live payloads on the lab/Arduino network:

```sh
python investigate_mqtt.py --broker 192.168.232.253 --port 1883 --duration 15
```

> **Note:** Direct TCP access to `192.168.232.253:1883` timed out from outside the lab network during development, so live physical Arduino payloads were not captured here. The parser supports JSON objects (`{"value": 24.5, "unit": "°C"}` or sensor-specific keys), JSON scalars, and plain numeric/boolean/string values.

## Run Locally

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
DISABLE_MQTT=1 python app.py
```

Open `http://127.0.0.1:5000/`. For live broker mode, omit `DISABLE_MQTT` or set `DISABLE_MQTT=0`.

Environment variables:
- `MQTT_BROKER` (default `192.168.232.253`)
- `MQTT_PORT` (default `1883`)
- `MQTT_CLIENT_ID` (default `iot-dashboard`)
- `DISABLE_MQTT=1` for test/offline mode
- `PORT` (default `5000`)

## Automated Tests (Task 5)

```sh
DISABLE_MQTT=1 python -m pytest -v
python agent/agent.py --test
```

## Docker (Task 6)

```sh
docker build -t iot-dashboard:latest .
docker run --rm -d --name iot-dashboard \
  -p 127.0.0.1:5000:5000 \
  -e MQTT_BROKER=192.168.232.253 \
  -e MQTT_PORT=1883 \
  iot-dashboard:latest
curl --fail http://127.0.0.1:5000/health
```

## RAG-Enabled Coding Agent (Tasks 2 & 3)

Uses Ollama (`nomic-embed-text` for embeddings, `qwen2.5-coder:3b` via Aider for code generation) and downloads documentation covering MQTT (`paho-mqtt`), Flask, JSON, `threading`, Fetch API visualization, and `pytest`:

```sh
python agent/agent.py --show-config
python agent/agent.py --index
python agent/agent.py --retrieve "MQTT client reconnect and thread-safe Flask JSON API"
python agent/agent.py --test
python agent/agent.py --generate "Add sensor alert threshold"
python agent/agent.py --publish
```

## GitHub & Jenkins CI/CD (Tasks 6 & 7)

```sh
git add -A
git commit -m "Initial IoT dashboard"
git remote add origin https://github.com/<USERNAME>/iot-dashboard.git
git push -u origin main
```

Configure a Jenkins Pipeline job pointing to the GitHub repository and `Jenkinsfile`. The pipeline polls GitHub (`H/2 * * * *`), checks Python syntax, runs `pytest` inside `python:3.12-slim`, builds the Docker image, deploys the container, and verifies `/health` and `/api/sensors`.
