"""docs/statistics.md states numbers and shows figures. Both are worked out again here.

The tables in the note are read back and every number in them is recomputed
from canary/stats.py, as are the numbers quoted in its sentences. The figures
on disk are compared with what scripts/make_figures.py draws.
"""

import importlib.util
import inspect
import itertools
import math
import os
import random
import re
import unittest
import xml.etree.ElementTree as ElementTree

from canary.cli import build_parser
from canary.stats import (
    HOLDING, KEEP_GOING, SLIPPED,
    binomial_cdf, canaries_needed, miss_rate_upper_bound, sprt,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIGURES = os.path.join(ROOT, "docs", "figures")
MINUS = "\u2212"


def load_figure_script():
    spec = importlib.util.spec_from_file_location(
        "make_figures", os.path.join(ROOT, "scripts", "make_figures.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_note():
    with open(os.path.join(ROOT, "docs", "statistics.md"), encoding="utf-8") as handle:
        return handle.read()


def table(note, name):
    """Body rows of the Markdown table that follows the marker <!-- table: name -->."""
    marker = f"<!-- table: {name} -->"
    rows = []
    for line in note[note.index(marker) + len(marker):].strip().splitlines():
        if not line.startswith("|"):
            break
        rows.append([cell.strip() for cell in line.strip("|").split("|")])
    return rows[2:]  # without the heading row and the rule under it


def percent(value, places=2):
    return f"{100 * value:.{places}f}%"


def leading_rate(cell):
    """'5% (`p0`)' -> 0.05"""
    return float(re.match(r"([\d.]+)%", cell).group(1)) / 100


def sprt_constants():
    """Thresholds and step sizes of the sequential test, read from the code itself."""
    start = sprt([])
    return (
        start["upper_threshold"], start["lower_threshold"],
        sprt([False])["score"], sprt([True])["score"],
    )


def wald(p):
    """Wald's approximations: chance of ending at "oversight holding", expected canaries."""
    upper, lower, miss, catch = sprt_constants()
    drift = p * miss + (1 - p) * catch

    def excess(h):
        return p * math.exp(h * miss) + (1 - p) * math.exp(h * catch) - 1

    # excess is zero at h = 0 and at one other h, on the side away from the drift.
    near, far = (1e-9, 1.0) if drift < 0 else (-1e-9, -1.0)
    while excess(far) < 0:
        far *= 2
    for _ in range(200):
        middle = (near + far) / 2
        if excess(middle) < 0:
            near = middle
        else:
            far = middle
    holding = (math.exp(far * upper) - 1) / (math.exp(far * upper) - math.exp(far * lower))
    return holding, (holding * lower + (1 - holding) * upper) / drift


def exact(p):
    """The same without approximation: follow every run of catches and misses.

    Returns the chance of ending at "oversight holding", the expected number of
    canaries to a decision, and for each n the chance of being undecided after n.
    """
    upper, lower, miss, catch = sprt_constants()
    undecided = {(0, 0): 1.0}  # (catches, misses) -> chance of being here with no decision
    holding = expected = 0.0
    still_running = [1.0]
    while still_running[-1] > 1e-13:
        canaries = len(still_running)
        following = {}
        for (catches, misses), chance in undecided.items():
            for c, m, share in ((catches + 1, misses, 1 - p), (catches, misses + 1, p)):
                score = m * miss + c * catch
                if score >= upper or score <= lower:
                    expected += canaries * chance * share
                    holding += chance * share if score <= lower else 0.0
                else:
                    following[c, m] = following.get((c, m), 0.0) + chance * share
        undecided = following
        still_running.append(sum(undecided.values()))
    return holding, expected, still_running


def chance_of_passing_by_each_look(p, target, confidence, looks):
    """A registry looks at the count that needs no misses, then one, then two, ...

    It stops at the first look where the bound is within the target. Returns
    the chance that it has stopped by each look when the true miss rate is p.
    """
    running = {0: 1.0}  # misses so far -> chance, among audits that have not stopped
    passed, seen, by_look = 0.0, 0, []
    for allowed in range(looks):
        n = canaries_needed(target, confidence, allowed)
        added, following = n - seen, {}
        for misses, chance in running.items():
            for more in range(added + 1):
                share = math.comb(added, more) * p ** more * (1 - p) ** (added - more)
                following[misses + more] = following.get(misses + more, 0.0) + chance * share
        passed += sum(chance for misses, chance in following.items() if misses <= allowed)
        running = {m: chance for m, chance in following.items() if m > allowed}
        seen = n
        by_look.append(passed)
    return by_look


class Figures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = load_figure_script()
        cls.figures = cls.script.build()
        cls.note = read_note()

    def test_figures_on_disk_are_what_the_script_draws(self):
        self.assertEqual(sorted(self.figures), [
            "bound-vs-n-dark.svg", "bound-vs-n-light.svg", "sprt-dark.svg", "sprt-light.svg",
        ])
        for name, svg in self.figures.items():
            with open(os.path.join(FIGURES, name), encoding="utf-8") as handle:
                self.assertEqual(handle.read(), svg, name)

    def test_drawing_again_gives_the_same_bytes(self):
        self.assertEqual(self.script.build(), self.figures)

    def test_figures_are_plain_svg_on_a_transparent_background(self):
        for name, svg in self.figures.items():
            root = ElementTree.fromstring(svg)
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg", name)
            self.assertRegex(root.get("viewBox"), r"^0 0 720 \d+$", name)
            tags = {element.tag.split("}")[1] for element in root.iter()}
            self.assertEqual(
                tags, {"svg", "title", "desc", "line", "polyline", "circle", "text"}, name
            )
            self.assertIsNone(
                re.search(r"https?://(?!www\.w3\.org/2000/svg)|href|style", svg), name
            )

    def test_light_and_dark_differ_only_in_colour(self):
        def without_colour(svg):
            return re.sub(r"#[0-9a-f]{6}", "#", svg)

        for stem in ("bound-vs-n", "sprt"):
            light, dark = self.figures[f"{stem}-light.svg"], self.figures[f"{stem}-dark.svg"]
            self.assertNotEqual(light, dark)
            self.assertEqual(without_colour(light), without_colour(dark))

    def test_note_shows_each_figure_in_both_variants(self):
        for stem in ("bound-vs-n", "sprt"):
            for theme in ("dark", "light"):
                self.assertIn(
                    f'<source media="(prefers-color-scheme: {theme})" '
                    f'srcset="figures/{stem}-{theme}.svg">',
                    self.note,
                )

    def test_points_labelled_on_the_bound_figure(self):
        svg = self.figures["bound-vs-n-light.svg"]
        for n in (60, 300):
            self.assertIn(f">{n} canaries: {percent(miss_rate_upper_bound(n, 0))}<", svg)

    def test_simulated_audits_end_the_way_the_note_says(self):
        endings = {}
        for miss_rate in self.script.AUDITS:
            scores, result = self.script.simulated_audit(miss_rate)
            self.assertEqual(len(scores), result["canaries_counted"] + 1)
            self.assertEqual(scores[-1], result["score"])
            endings[miss_rate] = (result["decision"], result["canaries_counted"])
        self.assertEqual(endings[0.05][0], HOLDING)
        self.assertEqual(endings[0.20][0], SLIPPED)
        self.assertEqual(endings[0.10], (KEEP_GOING, self.script.CANARIES_SHOWN))
        self.assertIn(f"oversight holding, at canary {endings[0.05][1]}.", self.note)
        self.assertIn(f"catch rate has slipped, at canary {endings[0.20][1]}.", self.note)
        self.assertIn(f"after {self.script.CANARIES_SHOWN} canaries.", self.note)


class Tables(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.note = read_note()

    def test_zero_misses(self):
        rows = table(self.note, "zero-misses")
        self.assertEqual([int(row[0]) for row in rows], [8, 30, 60, 100, 300])
        for canaries, bound, shorthand in rows:
            n = int(canaries)
            self.assertEqual(bound, percent(miss_rate_upper_bound(n, 0)))
            self.assertEqual(bound, percent(1 - 0.05 ** (1 / n)))
            self.assertEqual(shorthand, percent(3 / n))

    def test_bound_by_misses(self):
        rows = table(self.note, "bound-by-misses")
        self.assertEqual([int(row[0]) for row in rows], [8, 30, 60, 100, 300])
        for canaries, *bounds in rows:
            self.assertEqual(
                bounds, [percent(miss_rate_upper_bound(int(canaries), k)) for k in range(4)]
            )

    def test_how_many(self):
        rows = table(self.note, "how-many")
        self.assertEqual([row[0] for row in rows], ["20%", "10%", "5%", "2%", "1%"])
        for target, *counts in rows:
            self.assertEqual(
                [int(count) for count in counts],
                [canaries_needed(leading_rate(target), 0.95, allowed) for allowed in range(3)],
            )

    def test_sprt_parameters_are_the_defaults_in_the_code(self):
        rows = table(self.note, "sprt-parameters")
        in_function = inspect.signature(sprt).parameters
        on_command_line = build_parser().parse_args(["watch", "--outcomes", "C"])
        self.assertEqual([row[0] for row in rows], ["`p0`", "`p1`", "`alpha`", "`beta`"])
        for name, default, _ in rows:
            name = name.strip("`")
            self.assertEqual(default, f"{in_function[name].default:.2f}")
            self.assertEqual(default, f"{getattr(on_command_line, name):.2f}")

    def test_sprt_behaviour(self):
        rows = table(self.note, "sprt-behaviour")
        self.assertEqual(
            [leading_rate(row[0]) for row in rows], [0.02, 0.05, 0.10, 0.20, 0.30]
        )
        for rate, wald_holding, exact_holding, wald_canaries, exact_canaries in rows:
            p = leading_rate(rate)
            approximate, true = wald(p), exact(p)
            self.assertEqual(wald_holding, percent(approximate[0], 1))
            self.assertEqual(exact_holding, percent(true[0], 1))
            self.assertEqual(wald_canaries, f"{approximate[1]:.1f}")
            self.assertEqual(exact_canaries, f"{true[1]:.1f}")
        self.assertIn("`p0`", rows[1][0])
        self.assertIn("`p1`", rows[3][0])


class Sentences(unittest.TestCase):
    """Numbers quoted in the running text."""

    @classmethod
    def setUpClass(cls):
        cls.note = read_note()
        cls.upper, cls.lower, cls.miss, cls.catch = sprt_constants()

    def says(self, words):
        self.assertIn(words, " ".join(self.note.split()))

    def test_the_one_sentence_result(self):
        bound = percent(miss_rate_upper_bound(60, 0))
        self.says(
            f"With 95% confidence, reviewers miss fewer than {bound} of defects of this kind."
        )

    def test_rule_of_three(self):
        self.says(f"{MINUS}ln α is {-math.log(0.05):.3f}")
        self.says(f"gives {-math.log(0.01):.1f}/*n*")
        gaps = {n: 3 / n - miss_rate_upper_bound(n, 0) for n in range(1, 1001)}
        self.assertTrue(all(gap > 0 for gap in gaps.values()))  # always cautious
        self.says("from 30 canaries up it is within half a percentage point")
        self.assertTrue(all(gaps[n] < 0.005 for n in range(30, 1001)))
        self.assertGreater(gaps[29], 0.005)

    def test_two_sided_interval(self):
        two_sided = percent(miss_rate_upper_bound(60, 0, 0.975))
        self.says(f"upper end of {two_sided} for 60 caught out of 60")

    def test_steps_and_thresholds(self):
        self.says(f"a miss adds {self.miss:.3f} and a catch takes away {-self.catch:.3f}")
        self.says(f"= +{self.upper:.3f}.")
        self.says(f"= {MINUS}{-self.lower:.3f}.")
        self.says("at least 19 times as likely")
        self.assertAlmostEqual(math.exp(self.upper), 19)
        self.assertAlmostEqual(math.exp(-self.lower), 19)

    def test_what_the_thresholds_mean_in_canaries(self):
        self.says("18 catches in a row reach")
        self.assertEqual(sprt([True] * 17)["decision"], KEEP_GOING)
        self.assertEqual(sprt([True] * 18)["decision"], HOLDING)
        self.says("about eight more catches")
        self.assertEqual(round(self.miss / -self.catch), 8)
        self.says("three misses within the first ten canaries")
        for missed in itertools.combinations(range(1, 12), 3):
            result = sprt([n not in missed for n in range(1, 12)])
            if missed[-1] <= 10:
                self.assertEqual(
                    (result["decision"], result["canaries_counted"]), (SLIPPED, missed[-1])
                )
            else:
                self.assertEqual(result["decision"], KEEP_GOING)
        self.says("one miss covers nearly half the distance")
        self.assertTrue(0.45 < self.miss / self.upper < 0.5)

    def test_holding_is_weaker_than_the_bound(self):
        bound = percent(miss_rate_upper_bound(18, 0))
        self.says(f"after 18 canaries, when the bound is still {bound}")

    def test_exact_walk_stops_where_the_code_stops(self):
        # `exact` decides from the counts of catches and misses. Check that rule against sprt.
        draw = random.Random(2026)
        for _ in range(300):
            miss_rate = draw.choice((0.02, 0.05, 0.1, 0.2, 0.4))
            outcomes = [draw.random() >= miss_rate for _ in range(200)]
            result = sprt(outcomes)
            decision, counted = KEEP_GOING, len(outcomes)
            for n in range(1, len(outcomes) + 1):
                caught = sum(outcomes[:n])
                score = (n - caught) * self.miss + caught * self.catch
                if score >= self.upper or score <= self.lower:
                    decision, counted = (SLIPPED if score >= self.upper else HOLDING), n
                    break
            self.assertEqual(
                (result["decision"], result["canaries_counted"]), (decision, counted)
            )

    def test_real_error_rates_and_averages(self):
        at_p0, at_p1 = exact(0.05), exact(0.20)
        self.says(
            f"{percent(1 - at_p0[0], 1)} false alarms at `p0` and "
            f"{percent(at_p1[0], 1)} false all-clears at `p1`"
        )
        self.assertLess(1 - at_p0[0], 0.05)
        self.assertLess(at_p1[0], 0.05)
        self.says(
            f"about {at_p0[1]:.0f} canaries on average when the miss rate is `p0` and "
            f"{at_p1[1]:.0f} when it is `p1`"
        )
        self.assertGreater(at_p0[1], wald(0.05)[1])
        self.assertGreater(at_p1[1], wald(0.20)[1])
        self.says(f"{percent(at_p0[2][45], 0)} of watches are still undecided after 45 canaries")

    def test_wald_approximations_meet_the_nominal_rates(self):
        self.assertAlmostEqual(wald(0.05)[0], 0.95)
        self.assertAlmostEqual(wald(0.20)[0], 0.05)

    def test_fixed_size_comparison(self):
        def errors_can_both_be_kept_to(n, level):
            # Say "slipped" when at least `cut` of the n canaries are missed.
            return any(
                1 - binomial_cdf(cut - 1, n, 0.05) <= level
                and binomial_cdf(cut - 1, n, 0.20) <= level
                for cut in range(1, n + 1)
            )

        smallest = next(n for n in range(1, 200) if errors_can_both_be_kept_to(n, 0.05))
        self.says(f"both error rates at or below 5% needs {smallest}.")

    def test_pooled_figure(self):
        self.says(f"the bound for that defect alone is {percent(miss_rate_upper_bound(5, 0))}")
        self.says("for five types, 99% each")
        self.assertAlmostEqual(1 - 0.05 / 5, 0.99)

    def test_looking_more_than_once(self):
        self.says("plans 59 canaries, goes on to 93 after a miss and to 124 after a second")
        self.assertEqual([canaries_needed(0.05, 0.95, k) for k in range(3)], [59, 93, 124])
        first, second, third = chance_of_passing_by_each_look(0.05, 0.05, 0.95, looks=3)
        self.says(
            f"{percent(third, 1)} of the time ({percent(first, 1)} at the first look, "
            f"{percent(second, 1)} by the second)"
        )
        self.assertAlmostEqual(first, 0.95 ** 59)

    def test_fragile_plans(self):
        fails = [1 - binomial_cdf(k, canaries_needed(0.05, 0.95, k), 0.01) for k in range(3)]
        self.says(f"59 canaries include at least one miss {percent(fails[0], 0)} of the time")
        self.says(f"93 canaries with one miss allowed fails {percent(fails[1], 0)} of the time")
        self.says(f"124 with two allowed, {percent(fails[2], 0)}.")

    def test_queue_sizes_and_cost(self):
        self.says(f"59 canaries need a queue of {59 * 100:,} and 299 need {299 * 100:,}")
        self.says("A 1% claim costs five times the canaries of a 5% claim")
        self.assertEqual(round(canaries_needed(0.01) / canaries_needed(0.05)), 5)


if __name__ == "__main__":
    unittest.main()
