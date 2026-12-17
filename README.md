# Canary

An audit kit a court registry can run itself to find out whether the staff who
review AI-checked filings still catch mistakes.

**Status: early prototype, December 2026.** It runs, it is tested, and it has
not yet been used in a live court.

## What it is

When software starts checking filings for defects, the people who review its
work tend to agree with it more and look less. Nobody can see this happening,
because a mistake that is missed leaves no trace.

Canary makes it visible. The registry slips a small number of dummy filings
with a known defect ("canaries") into its normal review queue. Reviewers do
not know which files are canaries. Canary records which were caught and
reports how high the miss rate could be.

It works with any AI system, or with none. It needs Python 3 and nothing else.

The companion, **CheckSlip** (`checkslip/`), is a public test set of synthetic
filings with planted defects and an answer key. A twelve-bundle sample is
included.

## Who it is for

Registrars, court IT committees, and anyone who has to sign off that human
review of machine-checked filings is still doing its job. The report is
written for a registrar. The manual ([MANUAL.md](MANUAL.md)) is written for a
registrar, not an engineer.

## The idea in five lines

1. Prepare a few dummy filings, each with one known defect.
2. Put them into the ordinary review queue at positions drawn at random.
3. Let reviewers work as usual, without telling them which files are dummies.
4. Take every dummy out again before it can reach a judge, and count how many were caught.
5. Turn the count into one sentence: "With 95% confidence, reviewers miss fewer than X% of defects of this kind."

## Quick start

From this folder, with Python 3.8 or later (developed and tested on 3.13):

```
python -m canary plan --queue-size 240 --canaries 12 --seed my-secret-seed --days 10 --answer-key checkslip/sample/answer_key.json
python -m canary report --plan plan.json --results examples/results.csv
python -m canary howmany --target-miss-rate 0.05 --confidence 0.95
```

The first command draws the seeding plan. The second reads the reviewers'
outcomes and writes `report.md` and `report.json`. The third says how many
canaries a given claim needs.

`examples/` holds a full worked run on the twelve sample bundles, with made-up
reviewer outcomes. Its headline reads:

> With 95% confidence, reviewers miss fewer than 47.07% of defects of this kind.
>
> Reviewers caught 7 of the 8 defective canaries they were shown.

Seven out of eight sounds good. The bound says that eight canaries prove very
little, which is the point of having a bound.

## The commands

| Command | What it does |
|---|---|
| `plan` | Draws which queue positions (and days) get a canary. The same seed always gives the same plan. Refuses more canaries than files. |
| `record` | Matches a CSV of reviewer outcomes to the plan and writes the matched record. |
| `report` | Writes the report: seeded, caught, missed, catch rate, upper bound on the miss rate, breakdown by defect type, share of canaries where the reviewer opened the underlying documents. |
| `howmany` | Says how many canaries are needed to support a target miss rate, with 0, 1 or 2 misses. |
| `watch` | A running check as outcomes come in. Says `keep going`, `oversight holding`, or `catch rate has slipped: review before trusting further automation`. |

Run `python -m canary <command> --help` for the options.

### The results file

One row per reviewed file. Only `file_id` and `flagged` are required.

```
file_id,flagged,items,seconds,evidence_opened
CS-0003,yes,5,188,yes
CS-0006,no,,142,no
```

`items` lists the checklist items the reviewer objected under, separated by
semicolons. `evidence_opened` records whether the reviewer opened the
underlying documents instead of relying on a summary. Rows for files that are
not in the plan are ignored.

A defective canary counts as **caught** only if the reviewer flagged it and,
where checklist items were recorded, flagged the item that matches the planted
defect. Clean canaries are controls: flagging one is counted separately as a
false alarm.

## The arithmetic, in two sentences

If reviewers really missed a share *p* of defects, the chance of their
catching all *n* canaries would be (1 − *p*)ⁿ, so the bound is the largest *p*
for which that chance is still 5%: 4.87% when 60 out of 60 are caught, 0.99%
when 300 out of 300 are. When some canaries are missed, the same reasoning
uses the exact binomial distribution (the Clopper–Pearson bound), worked out
in `canary/stats.py` with no approximation and no outside library.

`watch` uses Wald's sequential probability ratio test, so a registry can stop
as soon as the evidence is clear either way.

## What it is not

- **Not a verifier of AI output.** Canary never reads or judges what an AI
  system produced. It measures the human review around it.
- **Not tied to any vendor.** It does not know or care which system, if any,
  the registry uses.
- **Not tested in a live court yet.** The worked example uses invented
  reviewer outcomes on invented filings.
- **Not a way to score individual staff.** It reports on the process. See the
  manual.

## Limits you should know about

- The bound only holds if reviewers cannot tell canaries from real filings.
  The sample bundles are plain text and would not pass for real paper.
- It speaks only about defects like the ones planted.
- It treats each canary as an independent trial. Reviewers who talk to each
  other about a suspicious file break that assumption.
- Results are keyed by canary id. Linking a canary to the diary number it was
  given in the queue is, for now, a list the audit officer keeps by hand.

## Tests

```
python -m unittest -v
```

The tests check the bound against known values and against a brute-force
binomial sum, check that plans are reproducible, run the command line end to
end, and regenerate every file in `examples/` to confirm it is real output.

## Roadmap

1. **Reviewer study.** Find out, with real reviewers and CheckSlip bundles,
   whether canaries can be made indistinguishable and what catch rates look
   like with and without AI assistance.
2. **Manual in English and Kannada.** Finish [MANUAL.md](MANUAL.md) with
   registry staff and translate it.
3. **First registry trial.** One registry, one audit, published method and
   results.

## Licence

Code: [Apache License 2.0](LICENSE).
The CheckSlip sample data in `checkslip/` is released under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
