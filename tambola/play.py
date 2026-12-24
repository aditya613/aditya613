"""Runs the game on the profile page. The GitHub Action calls this when someone opens a "Draw three numbers" issue.

    python3 tambola/play.py          answer every open call, oldest first
    python3 tambola/play.py reset    throw the board away and start again
"""
import json
import os
import pathlib
import random
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

import draw
import game

HERE = pathlib.Path(__file__).resolve().parent
ROOT, STATE, TICKETS = HERE.parent, HERE / "state.json", HERE / "tickets"
REPO = os.environ.get("GITHUB_REPOSITORY", "aditya613/aditya613")
TITLE, WAIT, BATCH = "draw three numbers", 120, 40
LOGIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,38}")  # leaves out bots, and anything that could break the page
SMALL = "(max-width: 600px), (min-width: 768px) and (max-width: 920px)"
BODY = "Press **Create** and give it about 30 seconds. A bot will reply with your card and draw three numbers. There's nothing to write here."
CALL = f"https://github.com/{REPO}/issues/new?" + urllib.parse.urlencode({"title": "Draw three numbers for me", "body": BODY}, quote_via=urllib.parse.quote)


def listed(items):
    items = [str(i) for i in items]
    return " and ".join(filter(None, [", ".join(items[:-1]), items[-1]]))


def link(login):
    return f"[{login}](https://github.com/{login})"


def api(method, path, body=None):
    request = urllib.request.Request(
        os.environ.get("GITHUB_API_URL", "https://api.github.com") + path,
        method=method,
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json", "User-Agent": "tambola"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def open_calls():
    issues = api("GET", f"/repos/{REPO}/issues?state=open&sort=created&direction=asc&per_page=100")
    return [i for i in issues if "pull_request" not in i and i["title"].lower().startswith(TITLE) and LOGIN.fullmatch(i["user"]["login"])][:BATCH]


def answer(login, drawn, won, state):
    """What the bot says back."""
    if drawn is None:
        return "You can draw once every two minutes, so this one didn't count. Your card is still in play."
    says = [f"You drew **{listed(drawn)}**. Your card has {len(game.marked(state['players'][login]['ticket'], state['called']))} of 15 marked."]
    for prize, who in won.items():
        winners = listed("You" if w == login else link(w) for w in who)
        says.append(f"**{winners} {'win' if who == [login] or len(who) > 1 else 'wins'} the {game.PRIZES[prize].lower()}!**")
    if game.finished(state):
        says.append(f"That's game {state['game']} finished. The next draw starts game {state['game'] + 1}.")
    return " ".join(says)


def play(state, calls, rng):
    """Take a turn for every call. Returns the new state and the replies to post."""
    replies = []
    for issue in calls:
        login, at = issue["user"]["login"], datetime.fromisoformat(issue["created_at"].replace("Z", "+00:00")).timestamp()
        if game.finished(state):
            state = {**state, **game.new_game(state["game"] + 1, rng)}
        drawn, won, player = None, {}, state["players"].get(login)
        if not player or at - player["at"] >= WAIT:
            drawn, won = game.turn(state, login, rng)
            state["players"][login]["at"] = at
            if "house" in won:
                state["houses"].append({"game": state["game"], "by": won["house"]})
        replies.append({"issue": issue["number"], "login": login, "counted": drawn is not None, "text": answer(login, drawn, won, state), "svg": draw.ticket(login, state)})
    return state, replies


def section(state):
    """The part of the README that changes after every call."""
    v, last = state["version"], state["last"]
    news = f"{link(last['by'])} just drew {listed(last['numbers'])}." if last["by"] else f"The first five are {listed(last['numbers'])}, and every prize is still open."
    lines = [f"**Game {state['game']}.** {news}"]
    if state["prizes"]:
        lines.append(" ".join(f"{game.PRIZES[k]}: {listed(map(link, who))}." for k, who in state["prizes"].items()))
    if state["houses"]:
        lines.append("Past winners: " + listed(link(w) for h in state["houses"][-5:] for w in h["by"]) + ".")
    alt = f"Live number board. Game {state['game']}, {len(state['called'])} of 90 numbers drawn: {listed(sorted(state['called']))}."
    return (
        f'<a href="{CALL.replace("&", "&amp;")}">\n<picture>\n  <source media="{SMALL}" srcset="./tambola/board-phone.svg?v={v}">\n'
        f'  <img src="./tambola/board.svg?v={v}" width="100%" alt="{alt}">\n</picture>\n</a>\n\n' + "<br>\n".join(lines)
    )


def save(state, replies=()):
    """Write the state, the pictures and the README."""
    write = lambda path, text: path.write_bytes(text.encode("utf-8"))
    state["version"] += 1
    write(STATE, json.dumps(state) + "\n")
    write(HERE / "board.svg", draw.board(state))
    write(HERE / "board-phone.svg", draw.board(state, phone=True))
    TICKETS.mkdir(exist_ok=True)
    for r in replies:
        write(TICKETS / f"{r['login']}.svg", r["svg"])
    keep = set(state["players"]) | {r["login"] for r in replies}
    for old in TICKETS.glob("*.svg"):
        if old.stem not in keep:
            old.unlink()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    top, rest = readme.split("<!-- tambola -->", 1)
    write(ROOT / "README.md", f"{top}<!-- tambola -->\n{section(state)}\n<!-- /tambola -->{rest.split('<!-- /tambola -->', 1)[1]}")


def git(*args, check=True):
    return subprocess.run(["git", *args], cwd=ROOT, check=check, capture_output=True, text=True)


def publish(message):
    """Commit and push. Returns the commit, or None if someone else pushed first (the board is then reset to theirs)."""
    git("add", "-A", "README.md", "tambola")
    git("-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com", "commit", "-m", message)
    if git("push", "origin", "HEAD:main", check=False).returncode == 0:
        return git("rev-parse", "HEAD").stdout.strip()
    git("fetch", "origin", "main")
    git("reset", "--hard", "FETCH_HEAD")
    return None


def reply(r, commit):
    image = f"https://raw.githubusercontent.com/{REPO}/{commit}/tambola/tickets/{r['login']}.svg"
    body = f"{r['text']}\n\n<img src=\"{image}\" width=\"100%\" alt=\"Your card\">\n\n[Draw three more]({CALL}) in two minutes, or go [back to the board](https://github.com/{REPO.split('/')[0]}#play-a-round)."
    api("POST", f"/repos/{REPO}/issues/{r['issue']}/comments", {"body": body})
    api("PATCH", f"/repos/{REPO}/issues/{r['issue']}", {"state": "closed", "state_reason": "completed" if r["counted"] else "not_planned"})


def main():
    rng = random.SystemRandom()
    if sys.argv[1:] == ["reset"]:
        return save({"version": 0, "houses": [], **game.new_game(1, rng)})
    for _ in range(4):
        state, calls = json.loads(STATE.read_text(encoding="utf-8")), open_calls()
        if not calls and os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch":
            return print("No open calls.")
        state, replies = play(state, calls, rng)
        save(state, replies)
        commit = publish(listed(dict.fromkeys(r["login"] for r in replies)) + " drew three numbers" if replies else "Redraw the board")
        if commit:
            break
    else:
        sys.exit("Could not push the board.")
    failed = 0
    for r in replies:
        try:
            reply(r, commit)
        except urllib.error.URLError as error:
            print(f"Could not answer issue {r['issue']}: {error}")
            failed += 1
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
