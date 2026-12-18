# Running a Canary audit

*A draft for a registrar, not an engineer. December 2026. This manual has not
yet been tried in a registry; expect it to change after the first trial.*

## What the audit tells you

Your scrutiny staff check filings for defects, perhaps with software that
checks them first. You want to know whether a defect that the software gets
wrong, or says nothing about, would still be caught by a person.

A Canary audit answers that with one sentence, such as: "With 95% confidence,
reviewers miss fewer than 5% of defects of this kind." It does so by putting a
few dummy filings with known defects into the ordinary queue and counting how
many are caught.

## Who knows what

- **You, and one audit officer you name,** know which files are canaries. No
  one else does: not the reviewers, not their supervisors, not the software
  supplier.
- **Staff are told in advance, in general terms,** that the registry audits
  its own scrutiny from time to time by placing test files in the queue. They
  are not told when, how many, or which.
- **The seed** is a word or phrase you choose. It fixes where the canaries go.
  Keep it, and the plan it produces, with the audit officer until the audit
  is over. Afterwards anyone can use the seed to confirm the positions were
  drawn fairly and not picked by hand.

If your court requires administrative approval to place test files in a live
queue, get it in writing before you start.

## Preparing the canaries

Each canary is a dummy filing with invented parties and one known defect, or
none at all (a clean control). It must look like an ordinary filing, or
reviewers will spot it for the wrong reason. Do not use the name, enrolment
number or address of any real person or advocate.

Ask the audit officer to run `plan`. It prints a list: on day 3, the eighth
file of the day is canary so-and-so. The audit officer inserts each canary at
its place and keeps a private list of the diary number each one received.

## Getting every canary out again

A canary must never reach a judge, a cause list, or the other side. This is
the part of the audit that matters most.

1. Canaries live only at the scrutiny stage. Nothing that follows scrutiny
   (numbering, listing, notice) is ever done on one.
2. At the end of each working day the audit officer checks the day's canaries
   against the plan and withdraws every one that has been reviewed, whether
   the reviewer objected to it or passed it.
3. If your system gives a filing a number automatically, the audit officer
   cancels that entry the same day with a note that it was a test file.
4. Before the audit is closed, the audit officer goes down the plan line by
   line and signs that each canary has been withdrawn. You countersign. An
   audit with a canary unaccounted for is not closed.

If a canary is found to have moved past scrutiny, stop the audit, recall the
file, and record what happened.

## How many, and how often

Run `howmany`. To claim "fewer than 5%" with 95% confidence you need 59
canaries with none missed, or 93 with one missed. Choose between those two
plans before the first canary goes in, and write the choice down. A registry
that plans 59 and goes on to 93 after a miss will say "fewer than 5%" nearly
twice as often as it should ([the statistics](docs/statistics.md), section 5).

A registry need not seed them all in one week. A few canaries a week, added
up over a quarter, gives the same figure and is harder to notice, provided the
total was fixed at the start.

Keep canaries a small share of the queue. They cost reviewers time that real
litigants are waiting for.

Between full reports, `watch` gives a running answer after each batch: keep
going, oversight holding, or catch rate has slipped. It is built to be read
after every canary, so looking often does no harm. "Oversight holding" is a
smaller claim than the report's sentence: it says the outcomes fit a 5% miss
rate much better than a 20% one, and it can appear after 18 catches in a row,
when the bound is still above 15%. Treat it as leave to carry on. The bound in
the report is the audit's result.

Repeat the audit when something changes: new software, a new version, new
staff, a jump in volume.

## What to do with the number

- **The bound is within your target.** Record it, with the date and the kinds
  of defect tested. It is evidence for that period and those defects only.
- **The bound is above your target only because there were too few canaries.**
  Record the bound the audit did give; it has shown that much and no more.
  Then plan a larger audit, with the count and the misses allowed fixed before
  it starts. Do not keep adding canaries to this one until the number comes
  out right.
- **Canaries were missed.** Look at which ones. The report lists each missed
  canary, the defect planted in it, and whether the reviewer opened the
  underlying documents. A pattern usually points at the process: a checklist
  item nobody has time for, or a habit of accepting the software's summary.
  Fix that, then audit again.
- **`watch` says the catch rate has slipped.** Do not extend what the software
  is trusted to do until you have found out why.

Clean controls that were wrongly flagged are worth reading too. They show
where reviewers object by reflex.

## Fairness to staff

This audit measures a process, not a person.

- Do not use the result to discipline, rank or appraise any individual. The
  report has no per-person figures, and you should not build them.
- One missed canary says almost nothing about the reviewer who missed it.
  Anyone can miss one file on a heavy day.
- When the audit is closed, tell the staff it happened, show them the report,
  and go through the missed canaries together as training.
- If staff come to fear the audit, they will start hunting for canaries
  instead of reviewing filings, and the number will stop meaning anything.

## What the number does not tell you

It covers only the kinds of defect you planted. It assumes reviewers could not
tell canaries from real filings. It does not say the software is right or
wrong about anything; it says whether people are still checking.
