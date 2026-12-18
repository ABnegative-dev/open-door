# How many canaries? The statistics behind a Canary audit

*For a reader who wants to check the method, and for a registrar who wants to
know what the number means. The numbers in the tables are recomputed from
`canary/stats.py` by `tests/test_statistics_note.py`; the figures are drawn
from the same code by `scripts/make_figures.py`.*

## 1. The question

A registry wants to know how often its review lets a defect through. It cannot
count this on real filings, because a missed defect leaves no trace. The
question presses hardest where software checks filings first: people who
review behind an automated aid tend to look less closely themselves
(Parasuraman and Manzey 2010). So the registry plants *n* dummy filings with
known defects in the ordinary queue and counts the *k* that the reviewer
misses. The reviewer may be a person, an AI system, or a person working behind
one. From *n* and *k* the audit works out the highest miss rate still
compatible with what was seen, and reports it in one sentence. For 60
canaries, all caught:

> With 95% confidence, reviewers miss fewer than 4.87% of defects of this kind.

The 95% describes the method, not this one audit. If the true miss rate were
4.87% or higher, a result this good would turn up in at most one audit in
twenty.

## 2. Zero misses

Suppose reviewers miss a share *p* of such defects, and each canary is caught
or missed independently of the others. The chance that all *n* are caught is
(1 − *p*)ⁿ. The bound is the *p* at which that chance has fallen to α, which
is one minus the confidence:

```math
(1 - p)^n = \alpha \quad\Longrightarrow\quad p = 1 - \alpha^{1/n}
```

At 95% confidence α is 0.05 and −ln α is 2.996, so the bound is
1 − exp(−2.996/*n*), which is a little under 3/*n*. This is the "rule of
three" (Hanley and Lippman-Hand 1983; Jovanovic and Levy 1997). The shorthand
always errs on the cautious side, and from 30 canaries up it is within half a
percentage point. At 99% confidence the same argument gives 4.6/*n*.

<!-- table: zero-misses -->

| Canaries, all caught | Exact bound | 3/*n* |
|---:|---:|---:|
| 8 | 31.23% | 37.50% |
| 30 | 9.50% | 10.00% |
| 60 | 4.87% | 5.00% |
| 100 | 2.95% | 3.00% |
| 300 | 0.99% | 1.00% |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="figures/bound-vs-n-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="figures/bound-vs-n-light.svg">
  <img src="figures/bound-vs-n-light.svg" width="720" alt="Upper bound on the miss rate against the number of canaries reviewed, on logarithmic axes, with one falling line each for none, one, two and three canaries missed. With none missed the bound is 4.87% at 60 canaries and 0.99% at 300.">
</picture>

*Figure 1. The bound at 95% confidence. Roughly, ten times the canaries buys
a bound ten times lower, and each miss moves the audit up a line.*

## 3. Some misses

With *k* misses the same reasoning needs the whole binomial distribution. The
one-sided Clopper–Pearson upper bound (Clopper and Pearson 1934) is the miss
rate *p* at which seeing *k* misses or fewer has probability exactly α:

```math
\sum_{i=0}^{k} \binom{n}{i}\, p^{i} (1 - p)^{n - i} = \alpha
```

The left side falls as *p* rises, so for *k* < *n* there is one solution; if
every canary is missed the bound is 1. `miss_rate_upper_bound` solves it by
bisection, with the binomial sum computed through the regularised incomplete
beta function. A statistics package would return the same number as the 1 − α
quantile of a Beta(*k* + 1, *n* − *k*) distribution.

<!-- table: bound-by-misses -->

| Canaries reviewed | None missed | 1 missed | 2 missed | 3 missed |
|---:|---:|---:|---:|---:|
| 8 | 31.23% | 47.07% | 59.97% | 71.08% |
| 30 | 9.50% | 14.86% | 19.53% | 23.86% |
| 60 | 4.87% | 7.66% | 10.12% | 12.42% |
| 100 | 2.95% | 4.66% | 6.16% | 7.57% |
| 300 | 0.99% | 1.57% | 2.08% | 2.56% |

Two things to know when checking this against other software. "Exact" means
that no normal approximation is used and that, whatever the true rate, the
bound falls below it in at most 5% of audits (usually fewer, because counts
are whole numbers). And the bound is one-sided: a two-sided 95%
Clopper–Pearson interval, which is what most packages print, has an upper end
of 5.96% for 60 caught out of 60, not 4.87%.

## 4. Watching as you go

`canary watch` runs Wald's sequential probability ratio test (Wald 1945,
1947), the function `sprt` in `canary/stats.py`. It weighs two simple
hypotheses against each other: that the miss rate is `p0`, and that it is
`p1`. The function and the command line share these defaults:

<!-- table: sprt-parameters -->

| Parameter | Default | What the code takes it to be |
|---|---:|---|
| `p0` | 0.05 | a miss rate the registry accepts |
| `p1` | 0.20 | a miss rate it does not accept |
| `alpha` | 0.05 | the chance of a false alarm when the true miss rate is `p0` |
| `beta` | 0.05 | the chance of a false all-clear when it is `p1` |

After each canary the test updates a score: the logarithm of how much more
likely the outcomes so far are under `p1` than under `p0`. After *c* catches
and *m* misses it is

```math
S = m \ln\frac{p_1}{p_0} + c \ln\frac{1 - p_1}{1 - p_0}
```

With the defaults a miss adds 1.386 and a catch takes away 0.172. The test
stops the first time the score reaches a threshold:

- **`catch rate has slipped`** when *S* ≥ ln((1 − β)/α) = +2.944. The outcomes
  are at least 19 times as likely under a 20% miss rate as under 5%.
- **`oversight holding`** when *S* ≤ ln(β/(1 − α)) = −2.944. They are at least
  19 times as likely under 5% as under 20%.
- **`keep going`** in between. The evidence does not yet favour either rate
  by that much.

So 18 catches in a row reach "oversight holding", each miss on the way costs
about eight more catches, and three misses within the first ten canaries
reach "catch rate has slipped".

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="figures/sprt-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="figures/sprt-light.svg">
  <img src="figures/sprt-light.svg" width="720" alt="The evidence score against canaries reviewed for three simulated audits, between two dashed thresholds. A path simulated with a 5% miss rate drifts down to the lower threshold, oversight holding, at canary 36. A path with a 20% miss rate jumps past the upper threshold, catch rate has slipped, at canary 16. A path with a 10% miss rate is still between the thresholds after 60 canaries.">
</picture>

*Figure 2. Three simulated audits. Each catch moves the score down a little;
each miss jumps it up. The seed was picked so that all three answers appear;
the picture illustrates the test and proves nothing about it.*

"Oversight holding" claims less than the bound of section 3. It says the
outcomes fit a 5% miss rate much better than a 20% one, and it can arrive
after 18 canaries, when the bound is still 15.33%. Read it as leave to carry
on, not as the audit's result.

Wald gave approximations for how often the test ends each way and how long
it takes. Write *A* = (1 − β)/α and *B* = β/(1 − α). The operating
characteristic *L*(*p*) is the chance of ending at "oversight holding" when
the true miss rate is *p*, and E(*N*) is the expected number of canaries to a
decision:

```math
L(p) \approx \frac{A^{h} - 1}{A^{h} - B^{h}}, \qquad
\mathrm{E}(N) \approx \frac{L(p)\,\ln B + \bigl(1 - L(p)\bigr)\ln A}{p \ln\frac{p_1}{p_0} + (1 - p)\ln\frac{1 - p_1}{1 - p_0}}
```

where *h* is the non-zero solution of
*p* (*p*₁/*p*₀)<sup>*h*</sup> + (1 − *p*) ((1 − *p*₁)/(1 − *p*₀))<sup>*h*</sup> = 1.
Both treat the score as landing exactly on a threshold. Here it overshoots,
because one miss covers nearly half the distance from zero to a threshold.
The table sets the approximations beside exact values, found by following
every possible run of catches and misses through the code's thresholds.

<!-- table: sprt-behaviour -->

| True miss rate | Ends at "oversight holding" (Wald) | (exact) | Expected canaries (Wald) | (exact) |
|---:|---:|---:|---:|---:|
| 2% | 99.7% | 99.9% | 20.8 | 21.9 |
| 5% (`p0`) | 95.0% | 96.8% | 28.2 | 30.6 |
| 10% | 60.1% | 63.5% | 36.9 | 44.1 |
| 20% (`p1`) | 5.0% | 4.5% | 19.0 | 22.6 |
| 30% | 0.3% | 0.2% | 9.9 | 11.8 |

With the defaults, then, the real error rates are a little better than the
nominal 5%: 3.2% false alarms at `p0` and 4.5% false all-clears at `p1`. A
decision takes about 31 canaries on average when the miss rate is `p0` and 23
when it is `p1`, a few more than Wald's formula says; a test of fixed size
with both error rates at or below 5% needs 50. These are averages: at a true
miss rate of 5%, 12% of watches are still undecided after 45 canaries. A rate
between `p0` and `p1` takes longest and can end either way. And each new watch
carries these error rates afresh, so a registry that runs one after another
will sooner or later see a false alarm.

## 5. What the number does not mean

- **It covers only defects like the ones planted.** It says nothing about
  kinds of defect that were not seeded.
- **It assumes canaries cannot be told from real filings, and that outcomes
  are independent.** If reviewers can spot a canary, the number measures how
  they treat canaries. If they warn each other, or the canaries are cut from
  one template, *n* canaries are worth fewer than *n* trials and the bound is
  too low.
- **Reviewers who know they are audited may take more care.** Whether that is
  a problem or the point depends on what they know. If they know only that a
  canary may arrive on any day, extra care is the ordinary state of the
  registry, the number describes it, and keeping it up is part of what the
  audit is for. If they can tell when an audit is running, the number
  describes those weeks alone.
- **A deterministic AI reviewer gives the same answer to the same canary.**
  One canary shown 60 times is one trial. Use many different canaries. The
  rate then describes defects like those canaries, and no others.
- **A pooled figure can hide a blind spot.** If 60 of 60 are caught but only
  5 carried a particular defect, the bound for that defect alone is 45.07%.
  Report each defect type with its own *n*. For the bounds on several types
  to hold all at once, compute each at a higher confidence: for five types,
  99% each.
- **Looking more than once inflates the error, unless the design is
  sequential.** The bound assumes *n* was fixed beforehand. A registry that
  plans 59 canaries, goes on to 93 after a miss and to 124 after a second
  will, at a true miss rate of exactly 5%, end up reporting "fewer than 5%"
  9.3% of the time (4.8% at the first look, 7.5% by the second). Fix *n* and
  the misses allowed in advance, or use `watch`, which is built to be read
  after every canary.
- **A canary counts as caught when any one of its defects is found.** A
  canary planted with three defects is one trial, and finding one of the
  three is a catch. Plant one defect in each canary if the sentence is to be
  about defects one at a time.
- **A bound is not an estimate.** 60 caught out of 60 does not mean the miss
  rate is 4.87%. The best single guess is *k*/*n*; the bound is how bad things
  could be and still look like this.

## 6. Choosing *n* in practice

Decide what the registry wants to be able to say, then read off the count.
`canary howmany` prints one row of this table.

<!-- table: how-many -->

| To say, with 95% confidence, that reviewers miss fewer than | None missed | 1 missed | 2 missed |
|---:|---:|---:|---:|
| 20% | 14 | 22 | 30 |
| 10% | 29 | 46 | 61 |
| 5% | 59 | 93 | 124 |
| 2% | 149 | 236 | 313 |
| 1% | 299 | 473 | 628 |

A plan that allows no misses is the cheapest and the most fragile. Even if
review is good and the true miss rate is 1%, 59 canaries include at least one
miss 45% of the time, and the audit then cannot say "fewer than 5%". A plan of
93 canaries with one miss allowed fails 24% of the time, and 124 with two
allowed, 13%.

Each canary costs something: a dummy filing that must differ from every other
canary and pass for real, a reviewer's minutes taken from litigants who are
waiting, and the audit officer's work in pulling it out again. Canaries must
also stay a small share of the queue: at one in every hundred filings, 59
canaries need a queue of 5,900 and 299 need 29,900. The count can be spread
over months, provided it was fixed at the start. A 1% claim costs five times
the canaries of a 5% claim, for each kind of defect. A registry that cannot
afford that should say what it did test, with each *n*, and not pool its way
to a better-sounding number.

## 7. References

- Clopper, C. J., and Pearson, E. S. (1934). The use of confidence or fiducial
  limits illustrated in the case of the binomial. *Biometrika* 26, 404–413.
- Hanley, J. A., and Lippman-Hand, A. (1983). If nothing goes wrong, is
  everything all right? Interpreting zero numerators. *JAMA* 249, 1743–1745.
- Jovanovic, B. D., and Levy, P. S. (1997). A look at the rule of three.
  *The American Statistician* 51, 137–139.
- Parasuraman, R., and Manzey, D. H. (2010). Complacency and bias in human use
  of automation: an attentional integration. *Human Factors* 52, 381–410.
- Wald, A. (1945). Sequential tests of statistical hypotheses. *The Annals of
  Mathematical Statistics* 16, 117–186.
- Wald, A. (1947). *Sequential Analysis*. New York: John Wiley & Sons.
