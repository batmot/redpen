#!/usr/bin/env python3
"""redpen: serve a Markdown doc as an interactive review page. Exits, printing the review, when the user clicks Send or Finish."""

import hashlib
import json
import sys
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
EMPTY_STATE = {"threads": [], "answers": {}, "decisions": {}, "round": 0, "status": "open"}


def load_state(path: Path) -> dict:
    if not path.exists():
        return json.loads(json.dumps(EMPTY_STATE))
    state = json.loads(path.read_text())
    for key, value in EMPTY_STATE.items():
        state.setdefault(key, json.loads(json.dumps(value)))
    return state


def write_state(path: Path, state: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    tmp.replace(path)


def move_card_comments_to_threads(state: dict) -> None:
    comments = {i: n for i, n in state.pop("notes", {}).items() if (n or "").strip()}
    for i, answer in state["answers"].items():
        text = (answer or {}).pop("text", None) or ""
        if text.strip():
            comments[i] = text
    state.pop("replies", None)
    for card, text in comments.items():
        message = {"by": "user", "text": text.strip(), "round": state["round"]}
        state["threads"].append({"id": uuid.uuid4().hex, "anchor": None, "card": card, "messages": [message], "resolved": False})


def start_round(state: dict) -> dict:
    move_card_comments_to_threads(state)
    state["round"] += 1
    state["status"] = "open"
    for thread in state["threads"]:
        thread.setdefault("id", uuid.uuid4().hex)
        thread.setdefault("messages", [])
        for message in thread["messages"]:
            message.setdefault("round", state["round"])
    return state


def is_valid_state(state: object) -> bool:
    return (
        isinstance(state, dict)
        and isinstance(state.get("threads"), list)
        and isinstance(state.get("answers"), dict)
        and isinstance(state.get("decisions"), dict)
    )


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit("usage: redpen.py <doc.md> [--no-open]")
    doc = Path(args[0]).resolve()
    if not doc.is_file():
        sys.exit(f"no such file: {doc}")

    key = hashlib.sha1(str(doc).encode()).hexdigest()[:12]
    state_path = Path.home() / ".cache" / "redpen" / f"{key}.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    # shortcut: one fixed port per doc so the open tab finds the next round; two docs on one port fail loudly at bind
    port = 41000 + int(key, 16) % 1000
    origin = f"http://127.0.0.1:{port}"

    lock = threading.Lock()
    state = start_round(load_state(state_path))
    write_state(state_path, state)
    seen = {"ping": 0.0}
    result: dict = {}

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, code: int, body: bytes, kind: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, payload: object, code: int = 200) -> None:
            self._reply(code, json.dumps(payload, ensure_ascii=False).encode())

        def _trusted(self) -> bool:
            # blocks DNS rebinding (Host) and other sites posting to localhost (Origin)
            if self.headers.get("Host") != f"127.0.0.1:{port}":
                return False
            return self.command == "GET" or self.headers.get("Origin") == origin

        def do_GET(self) -> None:
            if not self._trusted():
                return self._json({"error": "forbidden"}, 403)
            seen["ping"] = time.time()
            if self.path == "/":
                return self._reply(200, (HERE / "page.html").read_bytes(), "text/html; charset=utf-8")
            if self.path == "/ping":
                return self._json({"round": state["round"]})
            if self.path == "/api":
                with lock:
                    return self._json({"name": doc.name, "markdown": doc.read_text(), "state": state})
            self._json({"error": "not found"}, 404)

        def do_POST(self) -> None:
            if not self._trusted():
                return self._json({"error": "forbidden"}, 403)
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            except ValueError:
                return self._json({"error": "bad json"}, 400)
            incoming = body.get("state") if isinstance(body, dict) else None
            if not is_valid_state(incoming) or self.path not in ("/save", "/done"):
                return self._json({"error": "bad request"}, 400)
            with lock:
                incoming["round"] = state["round"]
                if self.path == "/done":
                    incoming["status"] = "final" if body.get("final") else "submitted"
                state.clear()
                state.update(incoming)
                write_state(state_path, state)
            self._json({"ok": True})
            if self.path == "/done":
                result["final"] = bool(body.get("final"))
                threading.Thread(target=server.shutdown).start()

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"SERVING {origin}/  doc={doc}  state={state_path}  round={state['round']}", flush=True)
    if "--no-open" not in sys.argv:
        def open_unless_a_tab_is_waiting() -> None:
            time.sleep(4)
            if not seen["ping"]:
                webbrowser.open(f"{origin}/")
        threading.Thread(target=open_unless_a_tab_is_waiting, daemon=True).start()
    server.serve_forever()

    print(f"REVIEW_{'FINAL' if result.get('final') else 'SUBMITTED'} state={state_path}")
    print(json.dumps(state, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
