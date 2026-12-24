"""python3 -m unittest discover -s tambola"""
import random
import unittest

import game


class Tickets(unittest.TestCase):
    def test_every_ticket_is_legal(self):
        rng = random.Random(1)
        for _ in range(4000):
            t = game.deal(rng)
            self.assertEqual([sum(map(bool, r)) for r in t], [5, 5, 5])
            self.assertEqual(len(set(game.numbers(t))), 15)
            for c in range(9):
                col = [r[c] for r in t if r[c]]
                self.assertTrue(1 <= len(col) <= 3 and col == sorted(col))
                low, high = (1, 9) if c == 0 else (80, 90) if c == 8 else (c * 10, c * 10 + 9)
                self.assertTrue(all(low <= n <= high for n in col))


class Prizes(unittest.TestCase):
    ticket = [[1, 10, 20, 30, 40, 0, 0, 0, 0], [0, 0, 21, 0, 0, 50, 60, 70, 80], [2, 11, 0, 31, 0, 51, 0, 0, 81]]

    def test_lines_and_house(self):
        self.assertEqual(game.earned(self.ticket, [1, 10, 20, 30]), [])
        self.assertEqual(game.earned(self.ticket, [1, 10, 21, 50, 81]), ["five"])
        self.assertEqual(game.earned(self.ticket, [1, 10, 20, 30, 40]), ["five", "top"])
        self.assertEqual(game.earned(self.ticket, game.numbers(self.ticket)), ["five", "top", "middle", "bottom", "house"])

    def test_first_to_a_prize_keeps_it(self):
        s = {"game": 1, "called": [1, 10, 20, 30, 40], "players": {"a": {"ticket": self.ticket, "turns": 0}}, "prizes": {}, "last": {}}
        self.assertEqual(game.claim(s), {"five": ["a"], "top": ["a"]})
        s["players"]["b"] = {"ticket": self.ticket, "turns": 0}
        self.assertEqual(game.claim(s), {})
        self.assertEqual(s["prizes"]["top"], ["a"])


class WholeGames(unittest.TestCase):
    def test_house_opens_with_five(self):
        s = game.new_game(3, random.Random(5))
        self.assertEqual(s["last"], {"by": None, "numbers": s["called"]})
        game.turn(s, "ada", random.Random(5))
        self.assertEqual((s["last"]["by"], s["last"]["numbers"], len(s["called"])), ("ada", s["called"][-3:], 8))

    def test_games_always_finish_fairly(self):
        for seed in range(150):
            rng = random.Random(seed)
            s = game.new_game(1, rng)
            players = [f"p{i}" for i in range(rng.randint(1, 12))]
            turns = 0
            while not game.finished(s):
                drawn, won = game.turn(s, rng.choice(players), rng)
                turns += 1
                self.assertLessEqual(len(drawn), 3)
                self.assertEqual(len(s["called"]), len(set(s["called"])))
            self.assertLessEqual(turns, 30)
            for prize, who in s["prizes"].items():
                for w in who:
                    self.assertIn(prize, game.earned(s["players"][w]["ticket"], s["called"]))
            if "house" in s["prizes"]:
                self.assertEqual(set(s["prizes"]), set(game.PRIZES))


if __name__ == "__main__":
    unittest.main()
