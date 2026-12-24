"""Draws the board and the tickets as SVG. Letter shapes come from type/bricolage.json, so no fonts or packages are needed."""
import html
import json
import pathlib

import game

INK, PAPER, RULE, MUTED, MARIGOLD, RED = "#1B1035", "#FFF6E0", "#EAD9B0", "#77654A", "#FFB81C", "#C8181E"
BALLS = ["#E8332A", "#1E5BFF", "#00A088", "#E3157A", "#6A35D9", "#F2620F"]
TYPE = json.loads((pathlib.Path(__file__).parent / "type" / "bricolage.json").read_text(encoding="utf-8"))
STYLE = (
    ".pop{animation:pop .7s cubic-bezier(.2,1.7,.4,1) backwards}@keyframes pop{from{opacity:0;transform:scale(.1)}}"
    ".ring{animation:ring 2.4s ease-out infinite}@keyframes ring{from{opacity:.9;transform:scale(.8)}70%,to{opacity:0;transform:scale(1.45)}}"
    "@media (prefers-reduced-motion:reduce){*{animation:none!important}.ring{opacity:0}}"
)


def width(s, size, face="text"):
    glyphs = TYPE[face]["glyphs"]
    return sum(glyphs.get(c, glyphs["-"])[0] for c in s) * size / 1000


def fit(s, size, room, face="text"):
    """Cut a string to fit, ending in an ellipsis."""
    if width(s, size, face) <= room:
        return s
    while s and width(s + "…", size, face) > room:
        s = s[:-1]
    return s + "…"


class Sheet:
    def __init__(self, w, h, title):
        self.w, self.h, self.title, self.used, self.body = w, h, title, {}, []

    def add(self, markup):
        self.body.append(markup)

    def text(self, s, x, y, size, fill, face="text", anchor="start"):
        w = width(s, size, face)
        x -= w / 2 if anchor == "middle" else w if anchor == "end" else 0
        glyphs, at, out = TYPE[face]["glyphs"], 0, []
        for c in s:
            advance, path = glyphs.get(c, glyphs["-"])
            if path:
                name = f"{face[0]}{ord(c)}"
                self.used[name] = path
                out.append(f'<use href="#{name}" x="{at}"/>')
            at += advance
        self.add(f'<g fill="{fill}" transform="translate({x:.1f} {y:.1f}) scale({size / 1000:.4f})">{"".join(out)}</g>')

    def middle(self, s, cx, cy, size, fill, face="text"):
        """Text centred on a point, both ways."""
        self.text(s, cx, cy + TYPE[face]["cap"] * size / 2000, size, fill, face, "middle")

    def ball(self, n, cx, cy, r, new=None):
        """A numbered ball. If it was just called, `new` is its place in the queue and it pops in."""
        colour = BALLS[(n - 1) // 10 % 6]
        self.add(f'<g transform="translate({cx:.1f} {cy:.1f})">')
        if new is not None:
            self.add(f'<circle class="ring" r="{r}" fill="none" stroke="{colour}" stroke-width="{r * 0.14:.1f}" style="animation-delay:{0.6 + new * 0.35:.2f}s"/>')
            self.add(f'<g class="pop" style="animation-delay:{0.2 + new * 0.35:.2f}s">')
        self.add(f'<circle r="{r}" fill="{colour}"/><circle r="{r * 0.68:.1f}" fill="#fff"/>')
        self.middle(str(n), 0, 0, r * 0.8, INK, "bold")
        self.add(f'<circle r="{r}" fill="url(#shade)"/>' + ("</g></g>" if new is not None else "</g>"))

    def svg(self):
        defs = "".join(f'<path id="{k}" d="{v}"/>' for k, v in sorted(self.used.items()))
        shade = '<radialGradient id="shade" cx=".36" cy=".3" r=".78"><stop offset=".5" stop-opacity="0"/><stop offset="1" stop-opacity=".38"/></radialGradient>'
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" role="img" aria-labelledby="t">'
            f'<title id="t">{html.escape(self.title)}</title><defs>{shade}{defs}</defs><style>{STYLE}</style>{"".join(self.body)}</svg>\n'
        )


def names(logins):
    return " and ".join("@" + n for n in logins) if len(logins) < 3 else f"{len(logins)} players"


def board(state, phone=False):
    """The caller's board: all 90 numbers, the last call and who holds each prize."""
    called, last = set(state["called"]), state["last"]
    s = Sheet(*(600, 1052) if phone else (1200, 600), f"Live number board, game {state['game']}. {len(called)} of 90 numbers drawn.")
    s.add(f'<rect width="{s.w}" height="{s.h}" rx="26" fill="{PAPER}"/>')
    if phone:
        x0, y0, cw, ch, size, r = 30, 268, 54, 52, 25, 23.5
        left, right, title, count, label, row, first, step, big = 32, 568, 92, (568, 92, "end"), 146, 200, 798, 52, 28
    else:
        x0, y0, cw, ch, size, r = 40, 40, 63, 57.8, 25, 26
        left, right, title, count, label, row, first, step, big = 730, 1156, 104, (730, 148, "start"), 206, 258, 354, 48, 27
    s.text(f"Game {state['game']}", left, title, 76, INK, "bold")
    s.text(f"{len(called)} of 90 drawn", count[0], count[1], 28, MUTED, anchor=count[2])
    who = f"Latest, drawn by @{last['by']}" if last["by"] else "The first five numbers"
    s.text(fit(who, 26, right - left), left, label, 26, INK)
    for i, n in enumerate(last["numbers"]):
        s.ball(n, left + 34 + i * 80, row, 34, new=i)
    for n in range(1, 91):
        cx, cy = x0 + ((n - 1) % 10 + 0.5) * cw, y0 + ((n - 1) // 10 + 0.5) * ch
        if n in called:
            s.ball(n, cx, cy, r)
        else:
            s.middle(str(n), cx, cy, size, MUTED)
    for i, (key, name) in enumerate(game.PRIZES.items()):
        y, holders = first + i * step, state["prizes"].get(key)
        s.add(f'<rect x="{left}" y="{y + 14}" width="{right - left}" height="2" fill="{RULE}"/>')
        s.text(name, left, y, big, INK)
        room = right - left - width(name, big) - 24
        s.text(fit(names(holders), big, room) if holders else "Not won yet", right, y, big, RED if holders else MUTED, anchor="end")
    return s.svg()


def progress(ticket, state):
    """The prize this ticket is closest to that nobody has won yet, and how many numbers it still needs."""
    seen = set(state["called"])
    left = [sum(1 for n in row if n and n not in seen) for row in ticket]
    needs = {"five": max(0, 5 - len(game.marked(ticket, seen))), "top": left[0], "middle": left[1], "bottom": left[2], "house": sum(left)}
    still = [(v, k) for k, v in needs.items() if k not in state["prizes"]]
    return min(still, key=lambda p: p[0]) if still else None


def ticket(login, state):
    """One player's ticket, with every called number covered by a ball."""
    cells, seen, new = state["players"][login]["ticket"], set(state["called"]), state["last"]["numbers"]
    hits, won = len(game.marked(cells, seen)), [k for k, v in state["prizes"].items() if login in v]
    s = Sheet(1200, 580, f"@{login}'s card, game {state['game']}. {hits} of 15 numbers marked.")
    notch = lambda y: f"M0 26A26 26 0 0 1 26 0H1174A26 26 0 0 1 1200 26V{y - 22}A22 22 0 0 0 1200 {y + 22}V554A26 26 0 0 1 1174 580H26A26 26 0 0 1 0 554V{y + 22}A22 22 0 0 0 0 {y - 22}Z"
    s.add(f'<clipPath id="edge"><path d="{notch(118)}"/></clipPath><g clip-path="url(#edge)"><rect width="1200" height="580" fill="{PAPER}"/><rect width="1200" height="118" fill="{INK}"/>')
    s.add(f'<path d="M34 118H1166" stroke="{PAPER}" stroke-width="4" stroke-dasharray="2 14" stroke-linecap="round"/>')
    s.text(fit(f"@{login}", 60, 860, "bold"), 40, 80, 60, PAPER, "bold")
    s.text(f"Game {state['game']}", 1160, 78, 34, MARIGOLD, anchor="end")
    for r in range(3):
        for c in range(9):
            x, y, n = 33 + c * 126, 148 + r * 112, cells[r][c]
            s.add(f'<rect x="{x + 4}" y="{y + 4}" width="118" height="104" rx="12" fill="{"#fff" if n else "#F6E4B8"}"/>')
            if n in seen:
                s.ball(n, x + 63, y + 56, 47, new=new.index(n) if n in new else None)
            elif n:
                s.middle(str(n), x + 63, y + 56, 50, INK, "bold")
    s.text(f"{hits} of 15 marked", 40, 540, 34, INK)
    if won:
        s.text("Won: " + ", ".join(game.PRIZES[k].lower() for k in won), 1160, 540, 34, RED, anchor="end")
    elif progress(cells, state):
        need, prize = progress(cells, state)
        s.text(f"{game.PRIZES[prize]}: {need} to go", 1160, 540, 34, MUTED, anchor="end")
    s.add("</g>")
    return s.svg()
