"""End-to-end check of redpen.py: the real server and command, with this file playing the browser tab.

Run: python3 test_redpen.py
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REDPEN = Path(__file__).resolve().parent / "redpen.py"
PORT = 41999
ORIGIN = f"http://127.0.0.1:{PORT}"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class RedpenTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("CONDUCTOR_", "CONTROL_ROOM_"))}  # this test may itself run in one
        self.env = {**clean, "REDPEN_PORT": str(PORT), "REDPEN_HOME": str(Path(self.dir.name) / "home")}
        self.addCleanup(lambda: subprocess.run([sys.executable, "-I", str(REDPEN), "--stop"], env=self.env))
        self.doc = Path(self.dir.name).resolve() / "plan.md"
        self.doc.write_text("# Plan\n\n```question storage\nWhere?\n+ Database\n- Disk\n```\n")

    def agent(self, doc=None, env=None):
        """Start the agent's command and return it with the review key from its first line."""
        command = [sys.executable, "-I", str(REDPEN), str(doc or self.doc), "--no-open"]
        process = subprocess.Popen(command, env={**self.env, **(env or {})}, stdout=subprocess.PIPE, text=True)
        self.addCleanup(lambda: (process.kill(), process.communicate()))
        serving = process.stdout.readline()
        self.assertTrue(serving.startswith(f"SERVING {ORIGIN}/?d="), serving)
        return process, serving.split()[1].split("?d=")[1]

    def tab(self, path, payload=None, origin=ORIGIN):
        """A request as the page sends it. Returns (status, json)."""
        data = None if payload is None else json.dumps(payload).encode()
        request = urllib.request.Request(ORIGIN + path, data=data, headers={"Origin": origin} if origin else {})
        try:
            with OPENER.open(request, timeout=10) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.loads(error.read())

    def test_a_round_then_the_agent_replies(self):
        agent, key = self.agent()
        status, page = self.tab(f"/api?d={key}")
        self.assertEqual((status, page["review"]["name"], page["review"]["round"]), (200, "plan.md", 1))
        self.assertIn("question storage", page["markdown"])
        self.assertTrue(page["review"]["listening"])

        state = page["state"]
        state["answers"]["storage"] = {"choice": "Database"}
        state["threads"].append({"anchor": None, "messages": [{"by": "user", "text": "Pourquoi ?"}], "resolved": False})
        self.assertEqual(self.tab(f"/save?d={key}", {"state": state})[0], 200)
        self.assertIsNone(agent.poll(), "saving must not end the round")
        self.assertEqual(self.tab(f"/done?d={key}", {"state": state})[0], 200)

        out = agent.communicate(timeout=10)[0]
        self.assertEqual(agent.returncode, 0)
        self.assertTrue(out.startswith("REVIEW_SUBMITTED state="), out)
        review = json.loads(out.split("\n", 1)[1])
        self.assertEqual(review["answers"]["storage"]["choice"], "Database")
        self.assertEqual(self.tab(f"/save?d={key}", {"state": state})[0], 409, "the round is closed until the agent reopens it")

        # the agent replies in the state file, then runs the same command again
        state_path = Path(out.split("state=")[1].split("\n")[0])
        review["threads"][0]["messages"].append({"by": "agent", "text": "Parce que."})
        state_path.write_text(json.dumps(review, ensure_ascii=False))
        agent, same_key = self.agent()
        self.assertEqual(same_key, key)
        page = self.tab(f"/api?d={key}")[1]
        self.assertEqual(page["review"]["round"], 2)
        self.assertEqual(page["state"]["threads"][0]["messages"][-1], {"by": "agent", "text": "Parce que.", "round": 2})
        self.assertEqual(self.tab(f"/save?d={key}", {"state": state})[0], 409, "a tab still on round 1 cannot overwrite round 2")

        self.assertEqual(self.tab(f"/done?d={key}", {"state": page["state"], "final": True})[0], 200)
        self.assertTrue(agent.communicate(timeout=10)[0].startswith("REVIEW_FINAL"))

    def test_a_review_sent_while_no_agent_waits_reaches_the_next_one(self):
        agent, key = self.agent()
        state = self.tab(f"/api?d={key}")[1]["state"]
        agent.kill()  # the agent's command timed out
        agent.wait()
        agent, _ = self.agent()  # running it again before the user sends just waits on
        self.assertEqual(self.tab(f"/api?d={key}")[1]["review"]["round"], 1, "no new round, so the open tab does not reload")
        self.assertIsNone(agent.poll())
        agent.kill()
        agent.wait()
        state["answers"]["storage"] = {"choice": "Disk"}
        self.assertEqual(self.tab(f"/done?d={key}", {"state": state})[0], 200)

        agent, _ = self.agent()
        out = agent.communicate(timeout=10)[0]
        self.assertTrue(out.startswith("REVIEW_SUBMITTED"), out)
        self.assertEqual(json.loads(out.split("\n", 1)[1])["answers"]["storage"]["choice"], "Disk")
        self.assertEqual(json.loads(out.split("\n", 1)[1])["round"], 1, "no new round was started over the unread answers")

    def test_the_list_shows_every_review_in_progress(self):
        other = self.doc.with_name("spec.md")
        other.write_text("# Spec\n")
        _, plan = self.agent()
        _, spec = self.agent(other)
        state = self.tab(f"/api?d={spec}")[1]["state"]
        self.tab(f"/done?d={spec}", {"state": state})
        listed = self.tab("/ping")[1]["reviews"]
        self.assertEqual([(r["name"], r["status"]) for r in listed], [("plan.md", "open"), ("spec.md", "submitted")])

        self.tab(f"/done?d={plan}", {"state": self.tab(f"/api?d={plan}")[1]["state"], "final": True})
        other.unlink()
        self.assertEqual(self.tab("/ping")[1]["reviews"], [], "closed reviews and deleted documents leave the list")

    def test_archiving_hides_the_review_and_stops_its_agent(self):
        agent, key = self.agent()
        self.assertEqual(self.tab(f"/archive?d={key}", {})[0], 200)
        out = agent.communicate(timeout=10)[0]
        self.assertTrue(out.startswith("REVIEW_ARCHIVED"), out)
        self.assertEqual(self.tab("/ping")[1]["reviews"], [])
        self.assertEqual(self.tab(f"/save?d={key}", {"state": self.tab(f"/api?d={key}")[1]["state"]})[0], 409)

    def test_the_agent_archives_a_finished_review(self):
        agent, key = self.agent()
        self.tab(f"/done?d={key}", {"state": self.tab(f"/api?d={key}")[1]["state"]})
        agent.communicate(timeout=10)
        command = [sys.executable, "-I", str(REDPEN), "--archive", str(self.doc)]
        out = subprocess.run(command, env=self.env, capture_output=True, text=True, timeout=10)
        self.assertTrue(out.stdout.startswith("REVIEW_ARCHIVED"), out.stdout + out.stderr)
        self.assertEqual(self.tab(f"/api?d={key}")[1]["state"]["status"], "archived")
        other = subprocess.run([*command[:-1], str(self.doc.with_name("nope.md"))], env=self.env, capture_output=True, text=True, timeout=10)
        self.assertNotEqual(other.returncode, 0, "an unknown document is not archived")
        self.assertEqual(self.tab(f"/archive?d={key}", {}, origin="http://evil.example")[0], 403)

        _, same = self.agent()
        review = self.tab(f"/api?d={key}")[1]["review"]
        self.assertEqual((same, review["status"], review["round"]), (key, "open", 2), "reopening the doc brings it back")

    def test_other_sites_and_bad_keys_are_refused(self):
        _, key = self.agent()
        state = self.tab(f"/api?d={key}")[1]["state"]
        self.assertEqual(self.tab(f"/done?d={key}", {"state": state}, origin="https://evil.example")[0], 403)
        self.assertEqual(self.tab("/open", {"doc": "/etc/passwd"})[0], 403, "a page cannot register a file")
        self.assertEqual(self.tab("/quit", {})[0], 403)
        self.assertEqual(self.tab("/api?d=../../etc/passwd")[0], 404)
        self.assertEqual(self.tab(f"/save?d={key}", {"state": "nope"})[0], 400)

    def test_images_next_to_the_document_are_served(self):
        shots = self.doc.parent / "shots"
        shots.mkdir()
        (shots / "login.png").write_bytes(b"\x89PNG fake")
        (shots / "notes.txt").write_text("secret")
        _, key = self.agent()
        request = urllib.request.Request(f"{ORIGIN}/file?d={key}&p=shots%2Flogin.png")
        with OPENER.open(request, timeout=10) as response:
            self.assertEqual(response.read(), b"\x89PNG fake")
            self.assertEqual(response.headers["Content-Type"], "image/png")
            self.assertEqual(response.headers["Content-Security-Policy"], "sandbox")
        absolute = urllib.parse.quote(str(shots / "login.png"), safe="")
        self.assertEqual(OPENER.open(f"{ORIGIN}/file?d={key}&p={absolute}", timeout=10).status, 200)
        self.assertEqual(self.tab(f"/file?d={key}&p=shots%2Fnotes.txt")[0], 404, "only images are served")
        self.assertEqual(self.tab(f"/file?d={key}&p=shots%2Fmissing.png")[0], 404)

    def test_the_page_links_back_to_the_agents_app(self):
        _, key = self.agent()
        self.assertIsNone(self.tab(f"/api?d={key}")[1]["review"]["agent"], "an agent in a plain terminal gets no link")
        self.assertEqual(self.tab(f"/reveal?d={key}", {})[0], 400)
        _, key = self.agent(env={"CONDUCTOR_WORKSPACE_ID": "w-1", "CONDUCTOR_SESSION_ID": "s-2"})
        review = self.tab(f"/api?d={key}")[1]
        self.assertEqual(review["review"]["agent"], {"app": "Conductor", "url": "conductor://workspace?id=w-1&session=s-2"})
        self.assertEqual(self.tab(f"/save?d={key}", {"state": {**review["state"], "agent": None}})[0], 200)
        self.assertEqual(self.tab(f"/api?d={key}")[1]["review"]["agent"]["app"], "Conductor", "the page cannot erase or change it")
        other = self.doc.with_name("other.md")
        other.write_text("# Other\n")
        _, key = self.agent(other, env={"CONTROL_ROOM_WORKSPACE_NAME": "design-system"})
        self.assertEqual(self.tab(f"/api?d={key}")[1]["review"]["agent"], {"app": "Control Room", "workspace": "design-system"})


if __name__ == "__main__":
    unittest.main()
