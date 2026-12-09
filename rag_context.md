# Retrieved Technical Documentation

---

Source: local://reference/pytest-flask
Topic: testing
Score: 0.778

Automated Software Testing with Pytest: Set DISABLE_MQTT=1 before importing app so unit tests never depend on a physical Arduino or live MQTT broker. Test parse_payload, SensorStore thread safety, invalid payloads, unsupported topics, Flask test_client() status codes and JSON responses, and mocked on_connect / on_disconnect / on_message callbacks.

---

Source: local://reference/paho-mqtt
Topic: mqtt
Score: 0.749

Paho MQTT Python Client (v2): Use mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=...). Set on_connect(client, userdata, flags, reason_code, properties), on_disconnect(client, userdata, disconnect_flags, reason_code, properties), and on_message(client, userdata, message). Call client.reconnect_delay_set(min_delay=1, max_delay=30), client.connect_async(host, port, keepalive=60), and client.loop_start() so background reconnect recovers from temporary broker disconnections. Subscribe to all five Arduino topics inside on_connect so subscriptions are restored automatically after reconnect.

---

Source: local://reference/thread-safety
Topic: threading
Score: 0.743

Concurrent Execution and Thread Safety: The Paho MQTT network loop runs in a background thread while Flask handles HTTP requests across worker threads. Guard shared sensor dictionaries and broker status with threading.RLock(), and return shallow/deep copies from snapshot() and get_status() so readers never observe partial writes or mutate shared state.

---

Source: https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html
Topic: mqtt
Score: 0.721

eepalive , bind_address , clean_start and ) â see connect() property connect_timeout : float Â¶ Connection establishment timeout in seconds. This property may not be changed if the connection is already open. disable_logger ( ) → None Â¶ Disable logging using standard python logging package. This has no effect on the on_log callback. disconnect ( reasoncode : ReasonCode | None = None , properties : Properties | None = None ) → MQTTErrorCode Â¶ Disconnect a connected client from the broker. Parameters : reasoncode ( ReasonCode ) â (MQTT v5.0 only) a ReasonCode instance setting the MQTT v5.0
reasoncode to be sent with the disconnect packet. It is optional, the receiver
then assuming that 0 (success) is the value. properties ( Properties ) â (MQTT v5.0 only) a Properties instance setting the MQTT v5.0 properties
to be included. Optional - if not set, no properties are sent. drop_out_messages ( ) → list [ MQTTMessage ] Â¶ Drops all unacknowledged QoS >= 1 messages, and returns them.
For example, call this in on_connect to clear pending
messages with a topic alias before the Client
attempts to republish them on reconnection,
possibly to a rebooted new Broker instance
that may not 

---

Source: https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html
Topic: mqtt
Score: 0.721

client module Â¶ This is an MQTT client module. MQTT is a lightweight pub/sub messaging
protocol that is easy to implement and suitable for low powered devices. class paho.mqtt.client. Client ( callback_api_version : CallbackAPIVersion = CallbackAPIVersion.VERSION1 , client_id : str | None = '' , clean_session : bool | None = None , userdata : Any = None , protocol : MQTTProtocolVersion = MQTTProtocolVersion.MQTTv311 , transport : Literal [ 'tcp' , 'websockets' , 'unix' ] = 'tcp' , reconnect_on_failure : bool = True , manual_ack : bool = False ) Â¶ MQTT version 3.1/3.1.1/5.0 client class. This is the main class for use communicating with an MQTT broker. General usage flow: Use connect() , connect_async() or connect_srv() to connect to a broker Use loop_start() to set a thread running to call loop() for you. Or use loop_forever() to handle calling loop() for you in a blocking function. Or call loop() frequently to maintain network traffic flow with the broker Use subscribe() to subscribe to a topic and receive messages Use publish() to send messages Use disconnect() to disconnect from the broker Data returned from the broker is made available with the use of callback
functions as de