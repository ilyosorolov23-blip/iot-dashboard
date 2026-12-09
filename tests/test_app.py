import os
from types import SimpleNamespace
from unittest.mock import MagicMock

os.environ["DISABLE_MQTT"] = "1"

import app as app_module
from app import app, on_connect, on_connect_fail, on_disconnect, on_message, store
from mqtt_store import SUPPORTED_TOPICS


def test_home_page_available():
    response = app.test_client().get("/")
    assert response.status_code == 200
    assert b"Arduino IoT Monitor" in response.data


def test_sensors_api_is_json_when_empty():
    response = app.test_client().get("/api/sensors")
    assert response.status_code == 200
    data = response.get_json()
    assert "sensors" in data
    assert "history" in data
    assert "status" in data
    assert len(data["topics"]) == 5


def test_status_api_reports_offline_mode():
    response = app.test_client().get("/api/status")
    assert response.status_code == 200
    data = response.get_json()
    assert "connected" in data
    assert "state" in data


def test_health_endpoint():
    response = app.test_client().get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_on_connect_subscribes_all_topics_and_updates_status():
    mock_client = MagicMock()
    on_connect(mock_client, None, None, SimpleNamespace(value=0))

    assert mock_client.subscribe.call_count == len(SUPPORTED_TOPICS)
    for topic in SUPPORTED_TOPICS:
        mock_client.subscribe.assert_any_call(topic, qos=0)
    assert store.get_status()["connected"] is True
    assert store.get_status()["state"] == "connected"


def test_on_disconnect_and_reconnect_recovery():
    mock_client = MagicMock()
    on_connect(mock_client, None, None, SimpleNamespace(value=0))
    assert store.get_status()["connected"] is True

    # Paho v2 signature: (client, userdata, disconnect_flags, reason_code, properties)
    on_disconnect(mock_client, None, SimpleNamespace(is_disconnect_packet_from_server=False), SimpleNamespace(value=139), None)
    assert store.get_status()["connected"] is False
    assert store.get_status()["state"] == "reconnecting"

    on_connect_fail(mock_client, None)
    assert store.get_status()["state"] == "reconnecting"

    # Recover connection
    on_connect(mock_client, None, None, SimpleNamespace(value=0))
    assert store.get_status()["connected"] is True
    assert store.get_status()["state"] == "connected"
    assert store.get_status()["last_error"] is None


def test_on_message_valid_and_invalid_and_unsupported():
    mock_client = MagicMock()
    on_message(mock_client, None, SimpleNamespace(topic="arduino/thermo", payload=b"26.4"))
    on_message(mock_client, None, SimpleNamespace(topic="arduino/distance", payload=b'{"value":15.2,"unit":"cm"}'))
    on_message(mock_client, None, SimpleNamespace(topic="arduino/knob", payload=b"75"))
    on_message(mock_client, None, SimpleNamespace(topic="arduino/movement", payload=b"true"))
    on_message(mock_client, None, SimpleNamespace(topic="arduino/buttons", payload=b"BTN_1"))

    data = app.test_client().get("/api/sensors").get_json()
    assert data["sensors"]["arduino/thermo"]["value"] == 26.4
    assert data["sensors"]["arduino/thermo"]["unit"] == "°C"
    assert data["sensors"]["arduino/distance"]["value"] == 15.2
    assert data["sensors"]["arduino/buttons"]["value"] == "BTN_1"

    # Malformed payload should not crash and should increment invalid_messages
    before_invalid = store.get_status()["invalid_messages"]
    on_message(mock_client, None, SimpleNamespace(topic="arduino/thermo", payload=b"{broken_json"))
    assert store.get_status()["invalid_messages"] == before_invalid + 1
    assert store.get_topic("arduino/thermo")["value"] == 26.4

    # Unsupported topic should be rejected safely
    on_message(mock_client, None, SimpleNamespace(topic="arduino/other", payload=b"123"))
    assert store.get_status()["invalid_messages"] == before_invalid + 2
    assert "Unsupported MQTT topic" in store.get_status()["last_error"]
