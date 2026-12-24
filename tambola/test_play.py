"""Plays through the bot for real, against a pretend GitHub and a throwaway git remote."""
import http.server
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

HERE = pathlib.Path(__file__).resolve().parent


class GitHub(http.server.BaseHTTPRequestHandler):
    issues, comments = {}, {}

    def log_message(self, *args):
        pass

    def answer(self, body):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def sent(self):
        return json.loads(self.rfile.read(int(self.headers["Content-Length"])))

    def do_GET(self):
        self.answer([i for i in self.issues.values() if i["state"] == "open"])

    def do_POST(self):
        self.comments.setdefault(int(self.path.split("/")[-2]), []).append(self.sent()["body"])
        self.answer({})

    def do_PATCH(self):
        self.issues[int(self.path.split("/")[-1])].update(self.sent())
        self.answer({})


class Bot(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.git(self.tmp, "init", "-q", "--bare", "-b", "main", "remote")
        self.repo = self.clone("repo")
        shutil.copytree(HERE, self.repo / "tambola", ignore=shutil.ignore_patterns("tickets", "__pycache__", "state.json"))
        (self.repo / "README.md").write_text("Hello\n<!-- tambola -->\n<!-- /tambola -->\nBye\n", encoding="utf-8")
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), GitHub)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        GitHub.issues, GitHub.comments = {}, {}
        self.run_bot("reset")
        self.commit(self.repo, "start")

    def git(self, cwd, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout

    def clone(self, name):
        self.git(self.tmp, "clone", "-q", "remote", name)
        return self.tmp / name

    def commit(self, repo, message):
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-qm", message)
        self.git(repo, "push", "-q", "origin", "HEAD:main")

    def run_bot(self, *args, event="issues"):
        env = {**os.environ, "GITHUB_API_URL": f"http://127.0.0.1:{self.server.server_port}", "GITHUB_TOKEN": "fake", "GITHUB_REPOSITORY": "me/me", "GITHUB_EVENT_NAME": event}
        done = subprocess.run([sys.executable, "tambola/play.py", *args], cwd=self.repo, env=env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    def issue(self, number, login, minute, title="Draw three numbers for me", **extra):
        GitHub.issues[number] = {"number": number, "title": title, "user": {"login": login}, "created_at": f"2026-12-25T10:{minute:02}:00Z", "state": "open", **extra}

    def live(self):
        repo = self.clone(f"check{len(list(self.tmp.iterdir()))}")
        return repo, json.loads((repo / "tambola/state.json").read_text(encoding="utf-8")), (repo / "README.md").read_text(encoding="utf-8")

    def test_answers_every_call_and_nothing_else(self):
        self.issue(1, "ada", 1)
        self.issue(2, "linus", 1, title='draw three numbers "; rm -rf / $(whoami) <script>')
        self.issue(3, "ada", 2)  # too soon
        self.issue(4, "grace", 3, title="Love your profile")
        self.issue(5, "grace", 3, pull_request={})
        self.issue(6, "dependabot[bot]", 3)
        self.issue(7, '"><img src=x>', 3)
        self.run_bot()
        repo, state, readme = self.live()
        self.assertEqual({n for n, i in GitHub.issues.items() if i["state"] == "closed"}, {1, 2, 3})
        self.assertEqual(GitHub.issues[3]["state_reason"], "not_planned")
        self.assertIn("didn't count", GitHub.comments[3][0])
        self.assertEqual(len(state["called"]), 11)
        self.assertEqual(sorted(p.stem for p in (repo / "tambola/tickets").iterdir()), ["ada", "linus"])
        self.assertIn(self.git(repo, "rev-parse", "HEAD").strip() + "/tambola/tickets/ada.svg", GitHub.comments[1][0])
        self.assertTrue(readme.startswith("Hello\n") and readme.endswith("Bye\n") and "board.svg?v=2" in readme)
        self.assertNotIn("script", readme + "".join(map(str, GitHub.comments.values())))

    def test_replays_when_someone_else_pushed_first(self):
        other = self.clone("other")
        (other / "NOTE.md").write_text("edited meanwhile")
        self.commit(other, "edit")
        self.issue(1, "ada", 1)
        self.run_bot()
        repo, state, _ = self.live()
        self.assertTrue((repo / "NOTE.md").exists())
        self.assertEqual((len(state["called"]), len(GitHub.comments[1])), (8, 1))

    def test_a_whole_game_then_the_next_one(self):
        for n in range(1, 40):
            self.issue(n, ["ada", "linus", "grace"][n % 3], n)
        self.run_bot()
        _, state, readme = self.live()
        self.assertGreaterEqual(state["game"], 2)
        self.assertIn("Past winners: ", readme)
        self.assertTrue(any("the whole card!**" in c[0] for c in GitHub.comments.values()))

    def test_redraw_by_hand(self):
        self.run_bot(event="workflow_dispatch")
        self.assertIn("board.svg?v=2", self.live()[2])


if __name__ == "__main__":
    unittest.main()
