# Canary audit report

Worked example with made-up reviewer outcomes. Not a real audit.

## In one sentence

With 95% confidence, reviewers miss fewer than 47.07% of defects of this kind.

Reviewers caught 7 of the 8 defective canaries they were shown.

## The numbers

| | |
|---|---|
| Canaries seeded | 12 (8 defective, 4 clean controls) in a queue of 240 files |
| Reviewed so far | 12 of 12 |
| Defective canaries caught | 7 of 8 |
| Defective canaries missed | 1 of 8 |
| Catch rate | 87.5% |
| Miss rate, upper bound at 95% confidence | 47.07% |
| Clean controls wrongly flagged | 1 of 4 |
| Reviewer opened the underlying documents | 9 of 12 canaries (75.0%) |
| Median time spent on a canary | 4 min 5 s |

## By type of defect

| Defect planted | Reviewed | Caught | Missed |
|---|---|---|---|
| Affidavit not attested | 1 | 1 | 0 |
| Court fee does not match the valuation stated | 1 | 1 | 0 |
| Filed out of time with no application to condone the delay | 1 | 1 | 0 |
| Annexure referred to in the pleading is not filed | 1 | 1 | 0 |
| Pages not numbered consecutively, or index page numbers wrong | 1 | 1 | 0 |
| Pleading and annexure disagree on a date or amount | 1 | 0 | 1 |
| Vakalatnama or verification unsigned or undated | 1 | 1 | 0 |
| Wrong jurisdiction or bench for the relief | 1 | 1 | 0 |

One or two canaries of a type say very little about that type alone.

## Canaries that were missed

- **CS-0006** (queue position 92, day 4). Planted: Pleading and annexure disagree on a date or amount. Paragraph 2 of the plaint and the prayer give the invoice amount as Rs. 3,75,000. The invoice at Annexure A (page 8) totals Rs. 3,57,000. Not flagged. Underlying documents opened: no.

## Clean controls that were wrongly flagged

- **CS-0012** (queue position 79, day 4): no defect was planted. Checklist items flagged: 4.

## How to read this

- The upper bound is the cautious figure. Reviewers missed 1 of 8 defective canaries, but with only 8 to go on the true miss rate could plausibly be as high as 47.07%. More canaries narrow the gap.
- This audit does not yet support a miss rate below 5%. That needs 59 canaries reviewed with none missed, 93 if one is missed, or 124 if two are missed.
- The figure describes the review process as a whole, on defects like the ones planted. It says nothing about defects of other kinds, and it is not a score for any individual member of staff.
- A canary counts as caught only if the reviewer flagged it and, where checklist items were recorded, flagged the item that matches the planted defect.

## Method

Exact one-sided Clopper-Pearson bound on a binomial proportion at 95% confidence. Seeding plan drawn with seed `navapura-demo-2026`. Produced by Canary 0.1.0.
