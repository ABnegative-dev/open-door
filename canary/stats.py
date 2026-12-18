"""The arithmetic behind Canary, in pure Python.

Three things live here:

* an exact (Clopper-Pearson) one-sided upper bound on the miss rate,
* the number of canaries needed to support a given claim,
* Wald's sequential probability ratio test (SPRT) for a running check.
"""

import math

_EPS = 1e-15
_TINY = 1e-300
_MAX_ITERATIONS = 100000


def _beta_continued_fraction(a, b, x):
    """Continued fraction for the incomplete beta function (modified Lentz)."""
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > _TINY else _TINY)
    h = d
    for m in range(1, _MAX_ITERATIONS):
        m2 = 2 * m
        for numerator in (
            m * (b - m) * x / ((qam + m2) * (a + m2)),
            -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2)),
        ):
            d = 1.0 + numerator * d
            d = 1.0 / (d if abs(d) > _TINY else _TINY)
            c = 1.0 + numerator / c
            c = c if abs(c) > _TINY else _TINY
            delta = d * c
            h *= delta
        if abs(delta - 1.0) < _EPS:
            return h
    raise ArithmeticError("incomplete beta function did not converge")


def regularized_incomplete_beta(a, b, x):
    """I_x(a, b): the regularised incomplete beta function, for a, b > 0."""
    if a <= 0 or b <= 0:
        raise ValueError("a and b must be positive")
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_front = (
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log1p(-x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return math.exp(log_front) * _beta_continued_fraction(a, b, x) / a
    return 1.0 - math.exp(log_front) * _beta_continued_fraction(b, a, 1.0 - x) / b


def binomial_cdf(k, n, p):
    """P(X <= k) for X ~ Binomial(n, p), via the incomplete beta function."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    return 1.0 - regularized_incomplete_beta(k + 1, n - k, p)


def _check_probability(name, value):
    if not 0.0 < value < 1.0:
        raise ValueError(f"{name} must be strictly between 0 and 1, got {value}")


def miss_rate_upper_bound(n, misses, confidence=0.95):
    """Exact one-sided upper confidence bound on the true miss rate.

    `n` canaries were reviewed and `misses` of them were missed. The bound is
    the largest miss rate under which seeing this few misses still has
    probability at least 1 - confidence. With zero misses it equals
    1 - (1 - confidence) ** (1 / n).
    """
    _check_probability("confidence", confidence)
    if n <= 0:
        raise ValueError("need at least one reviewed canary")
    if not 0 <= misses <= n:
        raise ValueError("misses must be between 0 and n")
    if misses == n:
        return 1.0
    target = 1.0 - confidence
    low, high = 0.0, 1.0
    for _ in range(200):
        mid = (low + high) / 2.0
        if binomial_cdf(misses, n, mid) > target:
            low = mid
        else:
            high = mid
        if high - low < 1e-13:
            break
    return high


def canaries_needed(target_miss_rate, confidence=0.95, misses_allowed=0):
    """Smallest number of canaries that supports "miss rate below target".

    If that many canaries are reviewed and no more than `misses_allowed` are
    missed, the upper bound from `miss_rate_upper_bound` is at or below the
    target.
    """
    _check_probability("target miss rate", target_miss_rate)
    _check_probability("confidence", confidence)
    if misses_allowed < 0:
        raise ValueError("misses allowed cannot be negative")
    target = 1.0 - confidence

    def enough(n):
        return binomial_cdf(misses_allowed, n, target_miss_rate) <= target

    high = misses_allowed + 1
    while not enough(high):
        high *= 2
    low = high // 2
    while high - low > 1:
        mid = (low + high) // 2
        if enough(mid):
            high = mid
        else:
            low = mid
    return high


KEEP_GOING = "keep going"
HOLDING = "oversight holding"
SLIPPED = "catch rate has slipped: review before trusting further automation"


def sprt(outcomes, p0=0.05, p1=0.20, alpha=0.05, beta=0.05):
    """Wald's sequential probability ratio test on a stream of canary outcomes.

    `outcomes` is an iterable of booleans in the order the canaries were
    reviewed: True means caught, False means missed. `p0` is a miss rate the
    registry accepts, `p1` one it does not. `alpha` is the chance of a false
    alarm it will tolerate when the true miss rate is p0; `beta` the chance of
    a false all-clear when it is p1. The test stops at the first threshold
    crossed.

    alpha and beta are nominal. Wald's thresholds treat the score as landing
    exactly on a threshold, and here it overshoots, so the real error rates
    differ a little: 3.2% and 4.5% with the defaults. docs/statistics.md,
    section 4, has the exact figures.
    """
    for name, value in (("p0", p0), ("p1", p1), ("alpha", alpha), ("beta", beta)):
        _check_probability(name, value)
    if p1 <= p0:
        raise ValueError("p1 (unacceptable miss rate) must be larger than p0 (acceptable)")
    if alpha + beta >= 1.0:
        raise ValueError("alpha + beta must be below 1")
    upper = math.log((1.0 - beta) / alpha)
    lower = math.log(beta / (1.0 - alpha))
    step_miss = math.log(p1 / p0)
    step_catch = math.log((1.0 - p1) / (1.0 - p0))

    score, seen, caught, missed = 0.0, 0, 0, 0
    decision = KEEP_GOING
    for was_caught in outcomes:
        seen += 1
        if was_caught:
            caught += 1
            score += step_catch
        else:
            missed += 1
            score += step_miss
        if score >= upper:
            decision = SLIPPED
            break
        if score <= lower:
            decision = HOLDING
            break
    return {
        "decision": decision,
        "canaries_counted": seen,
        "caught": caught,
        "missed": missed,
        "score": score,
        "lower_threshold": lower,
        "upper_threshold": upper,
        "p0": p0,
        "p1": p1,
        "alpha": alpha,
        "beta": beta,
    }
