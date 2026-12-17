import math
import unittest

from canary.stats import (
    HOLDING, KEEP_GOING, SLIPPED,
    binomial_cdf, canaries_needed, miss_rate_upper_bound,
    regularized_incomplete_beta, sprt,
)


def brute_force_cdf(k, n, p):
    """P(X <= k) by adding up the binomial terms one at a time."""
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


def brute_force_bound(n, misses, confidence):
    low, high = 0.0, 1.0
    for _ in range(100):
        mid = (low + high) / 2
        if brute_force_cdf(misses, n, mid) > 1 - confidence:
            low = mid
        else:
            high = mid
    return high


class IncompleteBeta(unittest.TestCase):
    def test_uniform_case(self):
        self.assertAlmostEqual(regularized_incomplete_beta(1, 1, 0.3), 0.3, places=12)

    def test_closed_form(self):
        # I_x(a, 1) = x ** a and I_x(1, b) = 1 - (1 - x) ** b
        self.assertAlmostEqual(regularized_incomplete_beta(3, 1, 0.4), 0.4 ** 3, places=12)
        self.assertAlmostEqual(regularized_incomplete_beta(1, 5, 0.2), 1 - 0.8 ** 5, places=12)

    def test_symmetry(self):
        left = regularized_incomplete_beta(4.5, 2.5, 0.35)
        right = regularized_incomplete_beta(2.5, 4.5, 0.65)
        self.assertAlmostEqual(left + right, 1.0, places=12)

    def test_edges(self):
        self.assertEqual(regularized_incomplete_beta(2, 3, 0.0), 0.0)
        self.assertEqual(regularized_incomplete_beta(2, 3, 1.0), 1.0)

    def test_binomial_cdf_matches_brute_force(self):
        for n, k, p in ((10, 2, 0.3), (60, 0, 0.05), (200, 7, 0.02), (35, 34, 0.9)):
            self.assertAlmostEqual(binomial_cdf(k, n, p), brute_force_cdf(k, n, p), places=10)


class MissRateBound(unittest.TestCase):
    def test_sixty_of_sixty_caught(self):
        self.assertAlmostEqual(miss_rate_upper_bound(60, 0, 0.95), 0.0487, places=4)

    def test_three_hundred_of_three_hundred_caught(self):
        self.assertAlmostEqual(miss_rate_upper_bound(300, 0, 0.95), 0.0099, places=4)

    def test_zero_misses_has_closed_form(self):
        for n in (1, 8, 59, 60, 300, 1000):
            for confidence in (0.90, 0.95, 0.99):
                expected = 1 - (1 - confidence) ** (1 / n)
                self.assertAlmostEqual(
                    miss_rate_upper_bound(n, 0, confidence), expected, places=10
                )

    def test_nonzero_misses_match_brute_force(self):
        for n, misses, confidence in ((8, 1, 0.95), (40, 3, 0.95), (120, 5, 0.99), (93, 1, 0.95)):
            bound = miss_rate_upper_bound(n, misses, confidence)
            self.assertAlmostEqual(bound, brute_force_bound(n, misses, confidence), places=9)
            # At the bound, seeing this few misses has probability 1 - confidence.
            self.assertAlmostEqual(brute_force_cdf(misses, n, bound), 1 - confidence, places=9)

    def test_seven_of_eight_caught(self):
        self.assertAlmostEqual(miss_rate_upper_bound(8, 1, 0.95), 0.4707, places=4)

    def test_more_misses_give_a_higher_bound(self):
        bounds = [miss_rate_upper_bound(50, m) for m in range(0, 51)]
        self.assertEqual(bounds, sorted(bounds))
        self.assertEqual(bounds[-1], 1.0)

    def test_rejects_nonsense(self):
        with self.assertRaises(ValueError):
            miss_rate_upper_bound(0, 0)
        with self.assertRaises(ValueError):
            miss_rate_upper_bound(10, 11)
        with self.assertRaises(ValueError):
            miss_rate_upper_bound(10, 1, confidence=1.0)


class CanariesNeeded(unittest.TestCase):
    def test_five_percent_at_ninety_five(self):
        self.assertEqual(canaries_needed(0.05, 0.95, 0), 59)
        self.assertEqual(canaries_needed(0.05, 0.95, 1), 93)
        self.assertEqual(canaries_needed(0.05, 0.95, 2), 124)

    def test_one_percent_at_ninety_five(self):
        self.assertEqual(canaries_needed(0.01, 0.95, 0), 299)

    def test_answer_is_the_smallest_that_works(self):
        for target, confidence, allowed in ((0.05, 0.95, 0), (0.10, 0.90, 1), (0.02, 0.99, 2)):
            n = canaries_needed(target, confidence, allowed)
            self.assertLessEqual(miss_rate_upper_bound(n, allowed, confidence), target)
            self.assertGreater(miss_rate_upper_bound(n - 1, allowed, confidence), target)


class SequentialTest(unittest.TestCase):
    def test_all_caught_reaches_holding(self):
        result = sprt([True] * 30, p0=0.05, p1=0.20, alpha=0.05, beta=0.05)
        self.assertEqual(result["decision"], HOLDING)
        # 18 catches are needed: 18 * ln(0.95 / 0.80) is the first to pass ln(19).
        self.assertEqual(result["canaries_counted"], 18)

    def test_run_of_misses_reaches_slipped(self):
        result = sprt([False] * 5, p0=0.05, p1=0.20, alpha=0.05, beta=0.05)
        self.assertEqual(result["decision"], SLIPPED)
        self.assertEqual(result["canaries_counted"], 3)

    def test_too_little_evidence_keeps_going(self):
        result = sprt([True] * 7 + [False])
        self.assertEqual(result["decision"], KEEP_GOING)
        self.assertEqual((result["caught"], result["missed"]), (7, 1))

    def test_no_outcomes_keeps_going(self):
        self.assertEqual(sprt([])["decision"], KEEP_GOING)

    def test_thresholds_follow_wald(self):
        result = sprt([], alpha=0.05, beta=0.10)
        self.assertAlmostEqual(result["upper_threshold"], math.log(0.90 / 0.05))
        self.assertAlmostEqual(result["lower_threshold"], math.log(0.10 / 0.95))

    def test_stops_at_first_crossing(self):
        result = sprt([False, False, False] + [True] * 100)
        self.assertEqual(result["decision"], SLIPPED)
        self.assertEqual(result["canaries_counted"], 3)

    def test_rejects_thresholds_the_wrong_way_round(self):
        with self.assertRaises(ValueError):
            sprt([True], p0=0.2, p1=0.05)


if __name__ == "__main__":
    unittest.main()
