import threading

import pytest

from mqtt_store import SUPPORTED_TOPICS, SensorStore, parse_payload


def test_json_payload_processing():
    parsed = parse_payload(b'{"value":24.5,"unit":"C"}')
    assert parsed["value"] == 24.5
    assert parsed["unit"] == "C"


def test_json_sensor_specific_key_processing():
    parsed = parse_payload(b'{"temperature": 23.4, "unit": "C"}')
    assert parsed["value"] == 23.4
    assert parsed["unit"] == "C"


def test_scalar_payload_processing():
    assert parse_payload(b"42")["value"] == 42
    assert parse_payload(b"3.14")["value"] == 3.14
    assert parse_payload(b"true")["value"] is True
    assert parse_payload(b"PRESSED")["value"] == "PRESSED"


def test_sensor_data_storage_and_retrieval():
    store = SensorStore()
    record = store.process_message("arduino/thermo", b'{"value":25.1,"unit":"C"}')
    assert store.get_topic("arduino/thermo")["value"] == 25.1
    assert record["unit"] == "C"
    assert len(store.history_snapshot()["arduino/thermo"]) == 1
    assert store.get_status()["messages_received"] == 1


def test_snapshot_returns_isolated_copies():
    store = SensorStore()
    store.process_message("arduino/knob", b"512")
    snap = store.snapshot()
    snap["arduino/knob"]["value"] = 999
    assert store.get_topic("arduino/knob")["value"] == 512


@pytest.mark.parametrize(
    "bad_payload",
    [
        b"",
        b"   ",
        b"\xff\xfe\xfd",
        b"{malformed",
        b"[1, 2",
        b"{}",
        b"[]",
        b"null",
        b"NaN",
        b'{"value": null}',
        b'{"value": NaN}',
    ],
)
def test_invalid_payload_raises(bad_payload):
    with pytest.raises(ValueError):
        parse_payload(bad_payload)


def test_unsupported_topic_is_rejected():
    store = SensorStore()
    with pytest.raises(ValueError, match="Unsupported MQTT topic"):
        store.process_message("arduino/unknown", b"123")


def test_supported_topic_count():
    assert len(SUPPORTED_TOPICS) == 5


def test_thread_safe_concurrent_updates():
    store = SensorStore()
    errors = []

    def writer(topic, count):
        try:
            for idx in range(count):
                store.process_message(topic, str(idx).encode("utf-8"))
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=writer, args=(topic, 50)) for topic in SUPPORTED_TOPICS]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    assert store.get_status()["messages_received"] == 50 * len(SUPPORTED_TOPICS)
