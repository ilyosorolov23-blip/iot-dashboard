import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import requests
from bs4 import BeautifulSoup

# Configuration
ROOT = Path(__file__).resolve().parent.parent
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
CODING_MODEL = os.getenv("CODING_MODEL", "ollama_chat/qwen2.5-coder:3b")

DATABASE = ROOT / "knowledge.json"
CONTEXT = ROOT / "rag_context.md"
REQUIREMENTS_FILE = ROOT / "requirements.txt"

CHUNK_SIZE = 1200
CHUNK_OVERLAP = 200
TOP_K = 5
MAX_ATTEMPTS = 3

# MQTT broker connection parameters
MQTT_BROKER = os.getenv("MQTT_BROKER", "192.168.232.253")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_TOPICS = [
    "arduino/thermo",
    "arduino/distance",
    "arduino/knob",
    "arduino/movement",
    "arduino/buttons",
]

# Application source and test files
SOURCE_FILES = [
    "app.py",
    "mqtt_store.py",
    "templates/dashboard.html",
]
TEST_FILES = [
    "tests/test_app.py",
    "tests/test_mqtt_store.py",
]

# Preset development prompts for the IoT dashboard
DEVELOPMENT_PROMPTS = [
    "Connect to MQTT broker and subscribe to all five Arduino topics with automatic reconnect.",
    "Parse JSON and scalar sensor payloads safely and reject malformed messages or unsupported topics.",
    "Expose thread-safe Flask JSON endpoints and a real-time auto-refreshing dashboard UI.",
    "Add comprehensive pytest unit tests that run independently of the physical Arduino and MQTT broker.",
]

# Technical documentation sources covering all 6 required areas
DOCUMENTATION = [
    ("mqtt", "https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html"),
    ("flask", "https://flask.palletsprojects.com/en/stable/quickstart/"),
    ("flask_testing", "https://flask.palletsprojects.com/en/stable/testing/"),
    ("json", "https://docs.python.org/3.12/library/json.html"),
    ("threading", "https://docs.python.org/3.12/library/threading.html"),
    ("visualization", "https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API/Using_Fetch"),
    ("testing", "https://docs.pytest.org/en/stable/how-to/assert.html"),
    ("testing_fixtures", "https://docs.pytest.org/en/stable/how-to/fixtures.html"),
    ("mocking", "https://docs.python.org/3.12/library/unittest.mock.html"),
]

# Curated technical reference notes included alongside fetched documentation
CURATED_DOCS = [
    (
        "mqtt",
        "local://reference/paho-mqtt",
        "Paho MQTT Python Client (v2): Use mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=...). "
        "Set on_connect(client, userdata, flags, reason_code, properties), "
        "on_disconnect(client, userdata, disconnect_flags, reason_code, properties), and "
        "on_message(client, userdata, message). Call client.reconnect_delay_set(min_delay=1, max_delay=30), "
        "client.connect_async(host, port, keepalive=60), and client.loop_start() so background reconnect "
        "recovers from temporary broker disconnections. Subscribe to all five Arduino topics inside on_connect "
        "so subscriptions are restored automatically after reconnect.",
    ),
    (
        "flask",
        "local://reference/flask-api",
        "Flask Web Application Development: Define routes with @app.route('/'). Return rendered HTML via "
        "render_template('dashboard.html') and JSON payloads via jsonify({...}). Run with "
        "app.run(host='0.0.0.0', port=5000, threaded=True) so multiple dashboard polling requests are served "
        "concurrently without blocking the MQTT background thread.",
    ),
    (
        "json",
        "local://reference/json-processing",
        "JSON Data Processing in Python: Decode MQTT payload bytes with payload.decode('utf-8').strip(). "
        "Parse JSON with json.loads(raw, parse_constant=...) to reject NaN/Infinity. Validate JSON objects "
        "for sensor fields like 'value' and 'unit', handle scalar JSON numbers/booleans/strings, and raise "
        "ValueError for empty payloads, invalid UTF-8, null JSON, or malformed JSON objects/arrays.",
    ),
    (
        "threading",
        "local://reference/thread-safety",
        "Concurrent Execution and Thread Safety: The Paho MQTT network loop runs in a background thread while "
        "Flask handles HTTP requests across worker threads. Guard shared sensor dictionaries and broker status "
        "with threading.RLock(), and return shallow/deep copies from snapshot() and get_status() so readers "
        "never observe partial writes or mutate shared state.",
    ),
    (
        "visualization",
        "local://reference/realtime-dashboard",
        "Real-Time Web-Based Data Visualization: Use browser JavaScript fetch('/api/sensors', {cache: 'no-store'}) "
        "inside setInterval(refresh, 1500) to update DOM cards, connection status badges, timestamps, and SVG "
        "sparkline trends without reloading the page. Escape or assign text via textContent to avoid XSS.",
    ),
    (
        "testing",
        "local://reference/pytest-flask",
        "Automated Software Testing with Pytest: Set DISABLE_MQTT=1 before importing app so unit tests never "
        "depend on a physical Arduino or live MQTT broker. Test parse_payload, SensorStore thread safety, "
        "invalid payloads, unsupported topics, Flask test_client() status codes and JSON responses, and "
        "mocked on_connect / on_disconnect / on_message callbacks.",
    ),
]

os.chdir(ROOT)
os.environ["OLLAMA_API_BASE"] = OLLAMA_URL


def embed(texts):
    """Generate embedding vectors via Ollama."""
    response = requests.post(
        OLLAMA_URL + "/api/embed",
        json={"model": EMBED_MODEL, "input": texts},
        timeout=300,
    )
    response.raise_for_status()
    return response.json()["embeddings"]


def _chunk_text(text):
    step = max(1, CHUNK_SIZE - CHUNK_OVERLAP)
    return [text[i : i + CHUNK_SIZE] for i in range(0, len(text), step) if text[i : i + CHUNK_SIZE].strip()]


def build_knowledge():
    """Download technical documentation, generate embeddings, and save knowledge.json."""
    records = []
    raw_items = []

    for topic, source, text in CURATED_DOCS:
        raw_items.append((topic, source, text))

    for topic, url in DOCUMENTATION:
        print("Downloading:", url)
        try:
            response = requests.get(
                url,
                timeout=30,
                headers={"User-Agent": "IoT-Dashboard-RAG-Agent/1.0"},
            )
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "html.parser")
            for tag in soup.select("script, style, nav, header, footer"):
                tag.decompose()
            main = soup.find("main") or soup.body
            if main is None:
                continue
            text = main.get_text(" ", strip=True)
            if len(text) < 100:
                continue
            for chunk in _chunk_text(text)[:25]:
                raw_items.append((topic, url, chunk))
        except Exception as exc:
            print(f"Warning: skipped {url} ({exc})")

    for start in range(0, len(raw_items), 16):
        batch = raw_items[start : start + 16]
        vectors = embed(["search_document: " + item[2] for item in batch])
        for (topic, source, chunk), vector in zip(batch, vectors):
            records.append({
                "topic": topic,
                "source": source,
                "text": chunk,
                "embedding": vector,
            })

    DATABASE.write_text(json.dumps(records), encoding="utf-8")
    print("Indexed chunks:", len(records))


def retrieve(task, top_k=TOP_K):
    """Retrieve the top-k most relevant documentation chunks using cosine similarity."""
    if not DATABASE.exists():
        build_knowledge()

    records = json.loads(DATABASE.read_text(encoding="utf-8"))
    if not records:
        raise RuntimeError("Knowledge base is empty. Run with --index first.")

    query = np.array(embed(["search_query: " + task])[0], dtype=float)
    vectors = np.array([record["embedding"] for record in records], dtype=float)

    scores = (vectors @ query) / (
        np.linalg.norm(vectors, axis=1) * np.linalg.norm(query) + 1e-12
    )
    indexes = np.argsort(scores)[-top_k:][::-1]

    sections = ["# Retrieved Technical Documentation"]
    print("Retrieved documentation:")
    for index in indexes:
        record = records[int(index)]
        score = float(scores[int(index)])
        print(f"- [{record['topic']}] ({score:.3f}) {record['source']}")
        sections.append(
            f"Source: {record['source']}\nTopic: {record['topic']}\nScore: {score:.3f}\n\n{record['text']}"
        )

    CONTEXT.write_text("\n\n---\n\n".join(sections), encoding="utf-8")
    return [records[int(i)] for i in indexes]


def run(command, env=None):
    """Execute a shell command in the project root and return (returncode, combined_output)."""
    result = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        errors="replace",
        env=env,
    )
    output = result.stdout + result.stderr
    print(output, end="")
    return result.returncode, output


def test_project():
    """Validate dependencies, Python syntax, unit tests, and Flask endpoints."""
    if not REQUIREMENTS_FILE.exists():
        print("Missing requirements.txt")
        return 1, "Missing requirements.txt"

    env = dict(os.environ)
    env["DISABLE_MQTT"] = "1"
    env.setdefault("MQTT_BROKER", MQTT_BROKER)
    env.setdefault("MQTT_PORT", str(MQTT_PORT))

    checks = [
        [
            sys.executable,
            "-m",
            "py_compile",
            "app.py",
            "mqtt_store.py",
            "investigate_mqtt.py",
            "agent/agent.py",
            *TEST_FILES,
        ],
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        [
            sys.executable,
            "-c",
            (
                "from app import app; "
                "c = app.test_client(); "
                "assert c.get('/').status_code == 200; "
                "assert c.get('/health').status_code == 200; "
                "r = c.get('/api/sensors'); "
                "assert r.status_code == 200 and len(r.get_json()['topics']) == 5"
            ),
        ],
    ]

    all_output = []
    for command in checks:
        code, output = run(command, env=env)
        all_output.append(output)
        if code != 0:
            return code, "\n".join(all_output)
    return 0, "\n".join(all_output)


def generate_code(task):
    """Invoke Aider with retrieved RAG context and project configuration."""
    if subprocess.run(["which", "aider"], capture_output=True).returncode != 0:
        print("Aider is not installed. Install it with: pip install aider-chat")
        return 1

    cmd = [
        "aider",
        "--model", CODING_MODEL,
        "--edit-format", "whole",
        "--map-tokens", "0",
        "--no-analytics",
        "--no-auto-commits",
        "--no-dirty-commits",
        "--yes-always",
        "--read", str(CONTEXT),
        "--read", str(REQUIREMENTS_FILE),
        *(arg for tf in TEST_FILES for arg in ("--read", tf)),
        "--message", task,
        *SOURCE_FILES,
    ]
    return subprocess.run(cmd, cwd=ROOT).returncode


def run_dev_workflow(task):
    """Retrieve docs, generate code, test, and retry up to MAX_ATTEMPTS on failures."""
    if not task.strip():
        print("No development task provided.")
        return 1

    print("\nRetrieving documentation...")
    retrieve(task)

    prompt = (
        f"{task}\n"
        f"Target MQTT broker: {MQTT_BROKER}:{MQTT_PORT}, topics: {', '.join(MQTT_TOPICS)}.\n"
        "Use the retrieved documentation as reference.\n"
        "Preserve existing functionality and do not break existing tests."
    )

    for attempt in range(1, MAX_ATTEMPTS + 1):
        print(f"\nAttempt {attempt}/{MAX_ATTEMPTS}")
        code = generate_code(prompt)
        if code != 0:
            print("Aider execution failed.")
            return code

        test_code, output = test_project()
        if test_code == 0:
            print("\nAll automated checks passed.")
            return 0

        prompt = (
            f"{task}\n"
            "Correct the following test/syntax errors:\n"
            f"{output[-4000:]}\n"
            "Preserve existing functionality."
        )

    print("Maximum correction attempts reached. Changes were not published.")
    return 1


def publish(remote="origin", branch="main"):
    """Show diff/status and push changes to GitHub only after explicit human approval."""
    run(["git", "diff", "--", *SOURCE_FILES, *TEST_FILES, "Dockerfile", "Jenkinsfile", "requirements.txt"])
    code, status = run(["git", "status", "--porcelain"])
    if code != 0:
        return code
    if not status.strip():
        print("No uncommitted changes to publish.")
        return 0

    approval = input("\nCommit and push changes to GitHub? [y/N]: ").strip().lower()
    if approval != "y":
        print("Publication cancelled. Changes remain local.")
        return 0

    for command in (
        ["git", "add", "-A"],
        ["git", "commit", "-m", "RAG agent: update IoT dashboard"],
        ["git", "push", "-u", remote, branch],
    ):
        code, _ = run(command)
        if code != 0:
            print("Git operation failed.")
            return code

    print("Code pushed successfully. Jenkins will detect the repository update.")
    return 0


def main():
    parser = argparse.ArgumentParser(description="RAG-enabled coding agent for the IoT dashboard")
    parser.add_argument("--index", action="store_true", help="Rebuild the RAG knowledge base")
    parser.add_argument("--retrieve", help="Retrieve documentation for a query")
    parser.add_argument("--generate", help="Run full RAG generation + test + error-correction loop")
    parser.add_argument("--test", action="store_true", help="Run syntax, pytest, and Flask checks")
    parser.add_argument("--publish", action="store_true", help="Review diff and push with human approval")
    parser.add_argument("--show-config", action="store_true", help="Print configured files, broker, and prompts")
    args = parser.parse_args()

    if args.show_config:
        print(json.dumps({
            "ollama_url": OLLAMA_URL,
            "embed_model": EMBED_MODEL,
            "coding_model": CODING_MODEL,
            "mqtt_broker": MQTT_BROKER,
            "mqtt_port": MQTT_PORT,
            "mqtt_topics": MQTT_TOPICS,
            "source_files": SOURCE_FILES,
            "test_files": TEST_FILES,
            "requirements_file": str(REQUIREMENTS_FILE.name),
            "development_prompts": DEVELOPMENT_PROMPTS,
        }, indent=2))
        return 0

    if args.index:
        build_knowledge()
        return 0
    if args.retrieve:
        retrieve(args.retrieve)
        return 0
    if args.test:
        code, _ = test_project()
        return code
    if args.generate:
        return run_dev_workflow(args.generate)
    if args.publish:
        return publish()

    # Interactive mode (matches the original agent.py workflow)
    code, status = run(["git", "status", "--porcelain"])
    if code != 0 or status.strip():
        print("Start with a clean Git working tree (or pass --test / --retrieve / --index).")
        return 1
    if not DATABASE.exists():
        build_knowledge()
    code, _ = test_project()
    if code != 0:
        print("Fix existing errors before starting.")
        return code
    task = input("\nEnter development task: ")
    if not task.strip():
        return 0
    rc = run_dev_workflow(task)
    if rc == 0:
        return publish()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
