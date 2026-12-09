"""Task 1 helper: connect to an MQTT broker and inspect Arduino sensor payloads."""

import argparse
import json
import sys
import time
from typing import Any, Dict

import paho.mqtt.client as mqtt

TOPICS = (
    "arduino/thermo",
    "arduino/distance",
    "arduino/knob",
    "arduino/movement",
    "arduino/buttons",
)


def inspect_payload(raw_bytes: bytes) -> Dict[str, Any]:
    """Decode and summarize payload structure, Python type, and unit."""
    text = raw_bytes.decode("utf-8", errors="replace").strip()
    info: Dict[str, Any] = {
        "raw_bytes": repr(raw_bytes),
        "text": text,
        "format": "plain",
        "python_type": "str",
        "value": text,
        "unit": "",
    }

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        lowered = text.lower()
        if lowered in ("true", "false"):
            info["python_type"] = "bool"
            info["value"] = lowered == "true"
        else:
            try:
                num = float(text) if any(c in text for c in ".eE") else int(text)
                info["python_type"] = type(num).__name__
                info["value"] = num
            except ValueError:
                pass
        return info

    info["format"] = "json"
    info["python_type"] = type(parsed).__name__
    if isinstance(parsed, dict):
        info["keys"] = list(parsed.keys())
        info["value"] = parsed.get("value", parsed)
        info["unit"] = str(parsed.get("unit", ""))
    else:
        info["value"] = parsed
    return info


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect MQTT payloads from Arduino topics")
    parser.add_argument("--broker", default="192.168.232.253", help="MQTT broker host")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker TCP port")
    parser.add_argument("--duration", type=int, default=15, help="Listen duration in seconds")
    args = parser.parse_args()

    samples: Dict[str, Dict[str, Any]] = {}

    def on_connect(client, userdata, flags, reason_code, properties=None):
        code = getattr(reason_code, "value", reason_code)
        if code != 0:
            print(f"Connection failed with reason code: {reason_code}", file=sys.stderr)
            return
        print(f"Connected to {args.broker}:{args.port}")
        for topic in TOPICS:
            client.subscribe(topic, qos=0)
            print(f"Subscribed: {topic}")

    def on_message(client, userdata, message):
        summary = inspect_payload(message.payload)
        samples[message.topic] = summary
        print(f"[{message.topic}] {json.dumps(summary, ensure_ascii=False)}")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="iot-inspector")
    client.on_connect = on_connect
    client.on_message = on_message

    try:
        client.connect(args.broker, args.port, keepalive=60)
    except Exception as exc:
        print(f"Unable to connect to {args.broker}:{args.port}: {exc}", file=sys.stderr)
        return 1

    client.loop_start()
    try:
        time.sleep(args.duration)
    finally:
        client.loop_stop()
        client.disconnect()

    print("\nSummary of observed topics:")
    for topic in TOPICS:
        if topic in samples:
            print(f"  {topic}: {samples[topic]}")
        else:
            print(f"  {topic}: (no messages received within {args.duration}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
