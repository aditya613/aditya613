"""Tambola (Indian bingo) rules: tickets, calls and prizes. No I/O and no dependencies."""
import random

OPENING, PER_TURN = 5, 3
PRIZES = {"five": "Early five", "top": "Top line", "middle": "Middle line", "bottom": "Bottom line", "house": "Full house"}


def deal(rng):
    """Deal a proper ticket: 3 rows of 9, five numbers a row, at least one number a column, sorted downwards."""
    while True:
        counts = [1] * 9
        while sum(counts) < 15:
            c = rng.randrange(9)
            if counts[c] < 3:
                counts[c] += 1
        room, cells = [5, 5, 5], [[0] * 9 for _ in range(3)]
        for c in sorted(range(9), key=lambda c: (-counts[c], rng.random())):
            rows = sorted(sorted(range(3), key=lambda r: (-room[r], rng.random()))[: counts[c]])
            low, high = (1, 9) if c == 0 else (80, 90) if c == 8 else (c * 10, c * 10 + 9)
            for r, n in zip(rows, sorted(rng.sample(range(low, high + 1), counts[c]))):
                cells[r][c] = n
                room[r] -= 1
        if room == [0, 0, 0]:
            return cells


def numbers(ticket):
    return [n for row in ticket for n in row if n]


def marked(ticket, called):
    return [n for n in numbers(ticket) if n in set(called)]


def earned(ticket, called):
    """Every prize this ticket would qualify for."""
    seen = set(called)
    done = [all(n in seen for n in row if n) for row in ticket]
    hits = len(marked(ticket, called))
    checks = {"five": hits >= 5, "top": done[0], "middle": done[1], "bottom": done[2], "house": hits == 15}
    return [p for p, ok in checks.items() if ok]


def new_game(number, rng):
    """The house opens every game with a few numbers, so the board is never empty."""
    opening = rng.sample(range(1, 91), OPENING)
    return {"game": number, "called": opening, "players": {}, "prizes": {}, "last": {"by": None, "numbers": list(opening)}}


def claim(state):
    """Give each unclaimed prize to whoever has earned it. Ties share."""
    fresh = {}
    for login, p in state["players"].items():
        for prize in earned(p["ticket"], state["called"]):
            if prize not in state["prizes"]:
                fresh.setdefault(prize, []).append(login)
    state["prizes"].update(fresh)
    return fresh


def turn(state, login, rng):
    """One visitor's turn: a ticket if they need one, then three numbers. Returns (numbers called, prizes won)."""
    if login not in state["players"]:
        state["players"][login] = {"ticket": deal(rng), "turns": 0}
    won = claim(state)
    drawn = []
    while len(drawn) < PER_TURN and len(state["called"]) < 90 and "house" not in state["prizes"]:
        n = rng.choice([n for n in range(1, 91) if n not in state["called"]])
        state["called"].append(n)
        drawn.append(n)
        for prize, who in claim(state).items():
            won[prize] = who
    state["players"][login]["turns"] += 1
    state["last"] = {"by": login, "numbers": drawn}
    return drawn, won


def finished(state):
    return "house" in state["prizes"] or len(state["called"]) == 90
