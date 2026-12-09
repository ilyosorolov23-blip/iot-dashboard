from collections import deque
import json
import math
import threading
import time
from typing import Any, Deque, Dict, List, Optional

SUPPORTED_TOPICS = (
    "arduino/thermo",
    "arduino/distance",
    "arduino/knob",
    "arduino/movement",
    "arduino/buttons",
)

DEFAULT_UNITS = {
    "arduino/thermo": "°C",
    "arduino/distance": "cm",
    "arduino/knob": "",
    "arduino/movement": "",
    "arduino/buttons": "",
}

COMMON_VALUE_KEYS = (
    "value",
    "temperature",
    "temp",
    "distance",
    "knob",
    "angle",
    "percent",
    "movement",
    "motion",
    "detected",
    "button",
    "buttons",
    "pressed",
    "state",
)

MAX_HISTORY = 30


class SensorStore:
    """Thread-safe in-memory store for the latest sensor readings and broker status."""

    def __init__(self, max_history: int = MAX_HISTORY) -> None:
        self._lock = threading.RLock()
        self._max_history = max_history
        self._values: Dict[str, Dict[str, Any]] = {}
        self._history: Dict[str, Deque[Dict[str, Any]]] = {
            topic: deque(maxlen=max_history) for topic in SUPPORTED_TOPICS
        }
        self._status: Dict[str, Any] = {
            "connected": False,
            "state": "disconnected",
            "broker": None,
            "port": None,
            "last_error": None,
            "messages_received": 0,
            "invalid_messages": 0,
            "last_message_at": None,
        }

    def set_status(self, **changes: Any) -> None:
        with self._lock:
            self._status.update(changes)

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._status)

    def record_invalid_message(self, error_message: str) -> None:
        with self._lock:
            self._status["invalid_messages"] = self._status.get("invalid_messages", 0) + 1
            self._status["last_error"] = error_message

    def snapshot(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return {topic: dict(record) for topic, record in self._values.items()}

    def history_snapshot(self) -> Dict[str, List[Dict[str, Any]]]:
        with self._lock:
            return {
                topic: [dict(entry) for entry in entries]
                for topic, entries in self._history.items()
            }

    def process_message(self, topic: str, payload: bytes) -> Dict[str, Any]:
        if topic not in SUPPORTED_TOPICS:
            raise ValueError(f"Unsupported MQTT topic: {topic}")

        parsed = parse_payload(payload)
        now = time.time()
        record = {
            "topic": topic,
            "value": parsed["value"],
            "unit": parsed["unit"],
            "raw": parsed["raw"],
            "received_at": now,
        }
        with self._lock:
            self._values[topic] = record
            self._history[topic].append({
                "value": record["value"],
                "received_at": now,
            })
            self._status["messages_received"] = self._status.get("messages_received", 0) + 1
            self._status["last_message_at"] = now
            self._status["last_error"] = None
        return dict(record)

    def get_topic(self, topic: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            record = self._values.get(topic)
            return dict(record) if record else None

    def set_topic_unit(self, topic: str, unit: str) -> None:
        with self._lock:
            record = self._values.get(topic)
            if record:
                record["unit"] = unit


def _reject_json_constant(constant: str) -> None:
    raise ValueError(f"Invalid JSON numeric constant: {constant}")


def _extract_dict_value(document: Dict[str, Any]) -> Any:
    for key in COMMON_VALUE_KEYS:
        if key in document:
            return document[key]
    if len(document) == 1:
        return next(iter(document.values()))
    return document


def parse_payload(payload: bytes) -> Dict[str, Any]:
    """Decode and validate an MQTT sensor payload into value, unit, and raw string."""
    if not isinstance(payload, (bytes, bytearray)):
        raise ValueError("MQTT payload must be bytes")

    try:
        raw = bytes(payload).decode("utf-8").strip()
    except UnicodeDecodeError as exc:
        raise ValueError("MQTT payload is not UTF-8") from exc

    if not raw:
        raise ValueError("Empty MQTT payload")

    looks_like_structured_json = raw[0] in ("{", "[")
    unparsed = object()
    try:
        document = json.loads(raw, parse_constant=_reject_json_constant)
    except json.JSONDecodeError as exc:
        if looks_like_structured_json:
            raise ValueError("Malformed JSON MQTT payload") from exc
        document = unparsed

    if document is not unparsed:
        if isinstance(document, dict):
            if not document:
                raise ValueError("Empty JSON object MQTT payload")
            value = _extract_dict_value(document)
            unit = document.get("unit", "")
        elif isinstance(document, list):
            if not document:
                raise ValueError("Empty JSON array MQTT payload")
            value = document
            unit = ""
        elif isinstance(document, (int, float, bool, str)):
            if isinstance(document, float) and not math.isfinite(document):
                raise ValueError("Non-finite numeric MQTT payload")
            value = document
            unit = ""
        else:
            raise ValueError("Unsupported MQTT JSON payload")

        if value is None:
            raise ValueError("MQTT JSON payload has null value")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("Non-finite numeric MQTT payload")
        if isinstance(value, (dict, list)):
            value = json.dumps(value, sort_keys=True)
        if not isinstance(unit, str):
            unit = str(unit)
    else:
        lowered = raw.lower()
        if lowered in ("nan", "inf", "-inf", "infinity", "-infinity"):
            raise ValueError("Non-finite numeric MQTT payload")
        if lowered in ("true", "false"):
            value = lowered == "true"
        else:
            try:
                value = float(raw) if any(char in raw for char in ".eE") else int(raw)
                if isinstance(value, float) and not math.isfinite(value):
                    raise ValueError("Non-finite numeric MQTT payload")
            except ValueError:
                value = raw
        unit = ""

    return {"value": value, "unit": unit, "raw": raw}
