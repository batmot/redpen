#!/usr/bin/env python3
"""redpen: review Markdown docs in the browser.

`redpen.py <doc.md>` opens the doc as a review page and exits, printing the review, when the user clicks Send or Finish.
One background server, started on first use, serves every review and lists the ones in progress."""

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path(os.environ.get("REDPEN_HOME") or Path.home() / ".cache" / "redpen")
PORT = int(os.environ.get("REDPEN_PORT") or 41000)
ORIGIN = f"http://127.0.0.1:{PORT}"
VERSION = hashlib.sha1(Path(__file__).read_bytes()).hexdigest()[:12]
WAIT = 20  # seconds the server holds an agent's /wait request before the agent asks again
KEY = re.compile(r"[0-9a-f]{12}")
IMAGES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp", ".avif": "image/avif", ".svg": "image/svg+xml"}
EMPTY_STATE = {"threads": [], "answers": {}, "decisions": {}, "round": 0, "status": "open"}


def state_file(key: str) -> Path:
    return HOME / f"{key}.json"


def load_state(path: Path) -> dict:
    if not path.exists():
        return json.loads(json.dumps(EMPTY_STATE))
    state = json.loads(path.read_text(encoding="utf-8"))
    for key, value in EMPTY_STATE.items():
        state.setdefault(key, json.loads(json.dumps(value)))
    return state


def write_state(path: Path, state: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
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


def serve() -> None:
    """The background server. The state files are the only memory: the agent edits them between rounds."""
    # leave the family of the command that started it: an agent's command that times out is killed with all its descendants
    if hasattr(os, "fork") and os.fork():
        os._exit(0)
    HOME.mkdir(parents=True, exist_ok=True)
    changed = threading.Condition()  # guards the state files; notified when a review is sent
    agents: dict = {}  # review key -> last time an agent's command asked for it
    tabs: dict = {}  # review key -> last time a browser tab showed it

    def find(key: str):
        if not KEY.fullmatch(key) or not state_file(key).exists():
            return None
        state = load_state(state_file(key))
        return state if state.get("doc") else None

    def summary(key: str, state: dict) -> dict:
        now = time.time()
        return {
            "key": key,
            "name": Path(state["doc"]).name,
            "doc": state["doc"],
            "state": str(state_file(key)),
            "round": state["round"],
            "status": state["status"],
            "agent": state.get("agent"),
            "listening": now - agents.get(key, 0) < WAIT + 5,
            # shortcut: a tab closed in the last 65 s still counts as open (hidden tabs ping once a minute), so no new tab opens; the agent still gives the URL
            "tab": now - tabs.get(key, 0) < 65,
        }

    def reviews() -> list:
        found = []
        for path in HOME.glob("*.json"):
            try:
                state = json.loads(path.read_text(encoding="utf-8"))
                doc = Path(state["doc"])
            except (OSError, ValueError, KeyError, TypeError):
                continue  # not a review, or one from before reviews recorded their doc
            if KEY.fullmatch(path.stem) and state.get("status") in ("open", "submitted") and doc.is_file():
                found.append((state["status"] != "open", -path.stat().st_mtime, summary(path.stem, state)))
        return [review for *_, review in sorted(found, key=lambda f: f[:2])]

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, code: int, body: bytes, kind: str = "application/json", sandbox: bool = False) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if sandbox:  # an image opened on its own, such as an SVG with a script, must not run in redpen's origin
                self.send_header("Content-Security-Policy", "sandbox")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, payload: object, code: int = 200) -> None:
            self._reply(code, json.dumps(payload, ensure_ascii=False).encode())

        def _route(self):
            url = urllib.parse.urlsplit(self.path)
            return url.path, urllib.parse.parse_qs(url.query).get("d", [""])[0]

        def _trusted(self, from_command: "bool | None" = False) -> bool:
            # blocks DNS rebinding (Host) and other sites posting to localhost (Origin)
            if self.headers.get("Host") != f"127.0.0.1:{PORT}":
                return False
            if self.command == "GET":
                return True
            # browsers always send Origin on a POST, so a POST without one comes from the command, not from a page
            if from_command is None:  # either the page or the command
                return self.headers.get("Origin") in (None, ORIGIN)
            return self.headers.get("Origin") == (None if from_command else ORIGIN)

        def do_GET(self) -> None:
            if not self._trusted():
                return self._json({"error": "forbidden"}, 403)
            route, key = self._route()
            if route == "/":
                return self._reply(200, (HERE / "page.html").read_bytes(), "text/html; charset=utf-8")
            if route == "/health":
                return self._json({"redpen": VERSION})
            if route == "/ping":
                state = find(key)
                if state:
                    tabs[key] = time.time()
                return self._json({"review": state and summary(key, state), "reviews": reviews()})
            state = find(key)
            if not state:
                return self._json({"error": "not found"}, 404)
            if route == "/api":
                tabs[key] = time.time()
                try:
                    markdown = Path(state["doc"]).read_text(encoding="utf-8")
                except OSError:
                    return self._json({"error": "the document is gone"}, 404)
                return self._json({"review": summary(key, state), "markdown": markdown, "state": state})
            if route == "/file":
                # an image the document links to, by a path relative to the document or an absolute one
                wanted = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("p", [""])[0]
                path = (Path(state["doc"]).parent / Path(wanted).expanduser()).resolve()
                if path.suffix.lower() not in IMAGES or not path.is_file():
                    return self._json({"error": "not found"}, 404)
                return self._reply(200, path.read_bytes(), IMAGES[path.suffix.lower()], sandbox=True)
            if route == "/wait":
                agents[key] = time.time()
                deadline = time.time() + WAIT
                with changed:
                    state = find(key)
                    while state and state["status"] == "open" and time.time() < deadline:
                        changed.wait(deadline - time.time())
                        state = find(key)
                return self._json(summary(key, state)) if state else self._json({"error": "not found"}, 404)
            self._json({"error": "not found"}, 404)

        def do_POST(self) -> None:
            route, key = self._route()
            if not self._trusted(from_command=None if route == "/archive" else route in ("/open", "/ack", "/quit")):
                return self._json({"error": "forbidden"}, 403)
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            except ValueError:
                return self._json({"error": "bad json"}, 400)
            if not isinstance(body, dict):
                return self._json({"error": "bad request"}, 400)
            if route == "/quit":
                self._json({"ok": True})
                return threading.Thread(target=server.shutdown).start()
            if route == "/open":
                doc = Path(str(body.get("doc")))
                if not doc.is_absolute() or not doc.is_file():
                    return self._json({"error": "no such file"}, 400)
                key = hashlib.sha1(str(doc).encode()).hexdigest()[:12]
                with changed:
                    state = load_state(state_file(key))
                    # a new round starts only on a review the agent has read; otherwise the command waits on, or prints, the current one
                    if state["round"] == 0 or (state["status"] != "open" and state.get("delivered", True)):
                        start_round(state)
                    state["doc"] = str(doc)
                    agent = body.get("agent")
                    if isinstance(agent, dict) and (
                        (agent.get("app") == "Conductor" and str(agent.get("url", "")).startswith("conductor://workspace?"))
                        or (agent.get("app") == "Control Room" and isinstance(agent.get("workspace"), str))
                    ):
                        state["agent"] = agent
                    write_state(state_file(key), state)
                agents[key] = time.time()
                return self._json(summary(key, state))
            with changed:
                state = find(key)
                if not state:
                    return self._json({"error": "not found"}, 404)
                if route == "/ack":
                    state["delivered"] = True
                elif route == "/archive":
                    # off the list; an agent still waiting stops, and one that reopens the doc starts a new round
                    state.update(status="archived", delivered=True)
                elif route == "/reveal":
                    # Control Room has no link to a thread: bring the app forward, the page names the workspace
                    if (state.get("agent") or {}).get("app") != "Control Room":
                        return self._json({"error": "bad request"}, 400)
                    subprocess.run(["open", "-b", "com.nightshiftfactory.control-room"], check=False)
                    return self._json({"ok": True})
                elif route in ("/save", "/done") and is_valid_state(body.get("state")):
                    incoming = body["state"]
                    # a tab still showing an earlier round must not overwrite what the agent wrote since
                    if state["status"] != "open" or incoming.get("round") != state["round"]:
                        return self._json({"error": "this round is closed"}, 409)
                    incoming.update(round=state["round"], doc=state["doc"], status="open", agent=state.get("agent"))
                    if route == "/done":
                        incoming.update(status="final" if body.get("final") else "submitted", delivered=False)
                    state = incoming
                else:
                    return self._json({"error": "bad request"}, 400)
                write_state(state_file(key), state)
                changed.notify_all()
            self._json({"ok": True})

        def log_message(self, *args: object) -> None:
            pass

    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError as error:  # usually another redpen server that started at the same moment
        sys.exit(f"redpen: cannot serve on {ORIGIN}: {error}")
    server.serve_forever()


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never send these localhost calls through a proxy


def call(method: str, path: str, payload: object = None) -> dict:
    data = None if method == "GET" else json.dumps(payload or {}).encode()
    request = urllib.request.Request(ORIGIN + path, data=data, method=method)
    with OPENER.open(request, timeout=WAIT + 40) as response:
        return json.loads(response.read())


def ensure_server(same_version: bool = True) -> None:
    started = 0.0
    for _ in range(50):
        try:
            version = call("GET", "/health")["redpen"]
        except (OSError, ValueError, KeyError, TypeError):
            version = None
        if version == VERSION or (version and not same_version):
            return
        if version:
            try:
                call("POST", "/quit")  # another version of redpen.py is serving: replace it
            except OSError:
                pass
        elif time.time() - started > 2:
            started = time.time()
            HOME.mkdir(parents=True, exist_ok=True)
            with open(HOME / "server.log", "ab") as log:
                subprocess.Popen(
                    [sys.executable, "-I", str(Path(__file__).resolve()), "--serve"],
                    stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd=HOME, start_new_session=True,
                )
        time.sleep(0.2)
    sys.exit(f"redpen: the server did not start on {ORIGIN}; see {HOME / 'server.log'}")


def agent_app() -> "dict | None":
    """The app running this agent, so the page can link back to it: Conductor knows the session, Control Room only the workspace."""
    env = os.environ
    if env.get("CONDUCTOR_WORKSPACE_ID") and env.get("CONDUCTOR_SESSION_ID"):
        query = urllib.parse.urlencode({"id": env["CONDUCTOR_WORKSPACE_ID"], "session": env["CONDUCTOR_SESSION_ID"]})
        return {"app": "Conductor", "url": f"conductor://workspace?{query}"}
    if env.get("CONTROL_ROOM_WORKSPACE_NAME"):
        return {"app": "Control Room", "workspace": env["CONTROL_ROOM_WORKSPACE_NAME"]}
    return None


def review(doc: Path, open_tab: bool) -> None:
    ensure_server()
    info = call("POST", "/open", {"doc": str(doc), "agent": agent_app()})
    url = f"{ORIGIN}/?d={info['key']}"
    print(f"SERVING {url}  doc={doc}  state={info['state']}  round={info['round']}", flush=True)
    if open_tab and info["status"] == "open" and not info["tab"]:
        webbrowser.open(url)
    while info["status"] == "open":
        try:
            info = call("GET", f"/wait?d={info['key']}")
        except urllib.error.HTTPError:
            raise
        except OSError:
            # the server stopped, or a newer redpen.py replaced it: any version will do to keep waiting, the state files survive it
            ensure_server(same_version=False)
    # acknowledged before it is printed, so the state the agent reads, and may write back whole, says it was delivered
    call("POST", f"/ack?d={info['key']}")
    if info["status"] == "archived":
        return print("REVIEW_ARCHIVED: the user archived this review without answering it; stop working on it", flush=True)
    print(f"REVIEW_{'FINAL' if info['status'] == 'final' else 'SUBMITTED'} state={info['state']}")
    print(Path(info["state"]).read_text(encoding="utf-8"), flush=True)


def archive(doc: Path) -> None:
    """The agent closes a review it has nothing more to ask in: it leaves the list, and the open tab says so."""
    key = hashlib.sha1(str(doc).encode()).hexdigest()[:12]
    try:
        call("POST", f"/archive?d={key}")
    except urllib.error.HTTPError:
        sys.exit(f"redpen: no review of {doc}")
    except OSError:
        sys.exit("redpen: the server is not running, so there is nothing to archive")
    print(f"REVIEW_ARCHIVED doc={doc}")


def main() -> None:
    if sys.argv[1:] == ["--serve"]:
        return serve()
    if sys.argv[1:] == ["--stop"]:
        try:
            call("POST", "/quit")
        except OSError:
            pass
        return
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit("usage: redpen.py <doc.md> [--no-open] | --archive <doc.md> | --stop")
    doc = Path(args[0]).resolve()
    if "--archive" in sys.argv:
        return archive(doc)
    if not doc.is_file():
        sys.exit(f"no such file: {doc}")
    review(doc, "--no-open" not in sys.argv)


if __name__ == "__main__":
    main()
