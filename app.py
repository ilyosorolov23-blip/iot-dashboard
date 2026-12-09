import os

import paho.mqtt.client as mqtt
from flask import Flask, jsonify, render_template

from mqtt_store import DEFAULT_UNITS, SUPPORTED_TOPICS, SensorStore

app = Flask(__name__, template_folder="templates")
store = SensorStore()
mqtt_client = None

BROKER_HOST = os.getenv("MQTT_BROKER", "192.168.232.253")
BROKER_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_CLIENT_ID = os.getenv("MQTT_CLIENT_ID", "iot-dashboard")

store.set_status(broker=BROKER_HOST, port=BROKER_PORT)


def _reason_code_value(reason_code):
    return getattr(reason_code, "value", reason_code)


def on_connect(client, userdata, flags, reason_code, properties=None):
    code = _reason_code_value(reason_code)
    if code == 0:
        store.set_status(connected=True, state="connected", last_error=None)
        for topic in SUPPORTED_TOPICS:
            client.subscribe(topic, qos=0)
    else:
        store.set_status(
            connected=False,
            state="connection_error",
            last_error=f"MQTT reason code: {reason_code}",
        )


def on_connect_fail(client, userdata):
    store.set_status(
        connected=False,
        state="reconnecting",
        last_error=f"Unable to reach MQTT broker {BROKER_HOST}:{BROKER_PORT}; retrying...",
    )


def on_disconnect(client, userdata, disconnect_flags=None, reason_code=None, properties=None):
    # Support Paho v2 (5 args) and v1/direct calls (3 args: client, userdata, rc)
    rc = disconnect_flags if reason_code is None else reason_code
    code = _reason_code_value(rc)
    is_clean = code in (0, None)
    store.set_status(
        connected=False,
        state="disconnected" if is_clean else "reconnecting",
        last_error=None if is_clean else f"Disconnected (reason {rc}); reconnecting...",
    )


def on_message(client, userdata, message):
    try:
        record = store.process_message(message.topic, message.payload)
        if not record["unit"]:
            unit = DEFAULT_UNITS.get(message.topic, "")
            if unit:
                store.set_topic_unit(message.topic, unit)
    except ValueError as exc:
        store.record_invalid_message(str(exc))
    except Exception as exc:
        store.record_invalid_message(f"Unexpected message error: {exc}")


def create_mqtt_client():
    global mqtt_client
    try:
        mqtt_client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=MQTT_CLIENT_ID,
        )
    except (AttributeError, TypeError):
        mqtt_client = mqtt.Client(client_id=MQTT_CLIENT_ID)

    mqtt_client.on_connect = on_connect
    mqtt_client.on_connect_fail = on_connect_fail
    mqtt_client.on_disconnect = on_disconnect
    mqtt_client.on_message = on_message
    mqtt_client.reconnect_delay_set(min_delay=1, max_delay=30)
    return mqtt_client


def start_mqtt():
    client = create_mqtt_client()
    try:
        client.connect_async(BROKER_HOST, BROKER_PORT, keepalive=60)
        client.loop_start()
        return client
    except Exception as exc:
        store.set_status(connected=False, state="connection_error", last_error=str(exc))
        return client


@app.route("/")
def index():
    return render_template("dashboard.html", broker=BROKER_HOST, port=BROKER_PORT)


@app.route("/api/sensors")
def sensors():
    return jsonify({
        "sensors": store.snapshot(),
        "history": store.history_snapshot(),
        "status": store.get_status(),
        "topics": list(SUPPORTED_TOPICS),
    })


@app.route("/api/status")
def status():
    return jsonify(store.get_status())


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


if os.getenv("DISABLE_MQTT", "0") != "1":
    start_mqtt()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), threaded=True)
