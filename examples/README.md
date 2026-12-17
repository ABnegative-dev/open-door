# Worked example

This folder is a complete run of Canary on the twelve CheckSlip sample
bundles: eight with a planted defect, four clean controls.

**The reviewer outcomes in `results.csv` are made up.** Nobody reviewed these
files. The example exists to show what the tool prints. Everything else in the
folder is real output of the commands below, and `tests/test_examples.py`
regenerates it to make sure it stays that way.

Run from the top of the repository:

```
python -m canary plan --queue-size 240 --canaries 12 --seed navapura-demo-2026 --days 10 \
    --answer-key checkslip/sample/answer_key.json --out examples/plan.json
python -m canary record --plan examples/plan.json --results examples/results.csv --out examples/record.json
python -m canary report --plan examples/plan.json --results examples/results.csv \
    --label "Worked example with made-up reviewer outcomes. Not a real audit." --out examples/report.md
python -m canary watch --plan examples/plan.json --results examples/results.csv
python -m canary howmany --target-miss-rate 0.05 --confidence 0.95
```

| File | What it is |
|---|---|
| `results.csv` | The invented reviewer outcomes: 7 of the 8 defective canaries caught, 1 clean control wrongly flagged. |
| `plan.json`, `plan.csv` | The seeding plan: 12 canaries in a queue of 240 files over 10 days. |
| `plan.txt` | What `plan` printed. |
| `record.json`, `record.txt` | Outcomes matched to the plan, and what `record` printed. |
| `report.md`, `report.json` | The report. Start here. |
| `watch.txt` | What `watch` printed: `keep going`. |
| `howmany.txt` | What `howmany` printed: 59, 93 and 124 canaries. |

What the example shows: seven out of eight caught is an 87.5% catch rate, but
the report will only say that reviewers miss fewer than 47.07% of such
defects. Eight canaries cannot support a stronger claim. To say "fewer than
5%" the registry would need 59 canaries with none missed.

`packets/` holds the same twelve bundles as Open Door claim packets. See
[packets/README.md](packets/README.md).
