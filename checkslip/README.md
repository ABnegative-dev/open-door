# CheckSlip

CheckSlip is the companion test set to Canary: synthetic court filings with
defects planted in them, and an answer key that says what was planted and
where. A registry can use the bundles as canaries in its own review queue.
Anyone else can use them to test a person, a checklist or a piece of software
against a known answer.

## What is here now

`sample/` holds twelve bundles for a court that does not exist, the High
Court of Navapura. **This sample is hand-written.** Every party, case number,
date and amount was made up. Nothing in it is taken from a real case file.

| File | What it is |
|---|---|
| `sample/CS-0001.md` to `CS-0012.md` | The bundles. Each has a filing sheet, the filer's index, a short pleading, and a table of the annexures and other papers as they were actually filed. |
| `sample/RULES.md` | Invented filing rules for the fictional court (which seat, time limits, court fee, form of the papers), so that every defect can be decided from the papers alone. |
| `sample/answer_key.json` | For each bundle: the defect planted, where it is, and which checklist item it falls under. |
| `checklist.md` | A generic twelve-item scrutiny checklist. Illustrative only; not any court's official list. |

Eight bundles carry one planted defect each, one for each of these types:

1. an annexure referred to in the pleading is not filed;
2. the pleading and an annexure disagree on a date or an amount;
3. the court fee paid does not match the valuation stated;
4. the matter is filed out of time with no application to condone the delay;
5. the pages are not numbered consecutively, or the index page numbers are wrong;
6. the vakalatnama or the verification is unsigned or undated;
7. the matter is in the wrong court or bench for the relief asked;
8. the affidavit is not attested.

Four bundles are clean. They are controls: a reviewer who objects to
everything will be caught out by them. One of the four is an appeal filed
late *with* a proper application to condone the delay, so it looks like a
defect and is not.

Do not read the answer key before trying the bundles. The file names give
nothing away.

## How to read a bundle

The **index** is what the filer says is in the bundle. The table headed
**Annexures and other papers as filed** is what a scrutiny officer would find
on turning the pages: the page numbers actually written on them, and what
each paper shows, including who signed it and who attested it. Most planted
defects sit in the gap between the two, or between the pleading and the
annexures, or between the filing sheet and `RULES.md`.

Lines of the form `<!-- page 3 -->` in the pleading mark where each numbered
page begins. They do not show when the file is rendered. They are there so
that the pleading can be cited by page, and they follow the page range the
index gives for it.

## How the full test set will be built

The sample is small and one person wrote it. The full set has not been built
yet. The plan is:

1. **Start from public judgments and orders.** Courts regularly publish
   orders that say why a filing was returned or an office objection upheld:
   delay not explained, court fee short, wrong bench, papers incomplete.
   These show which defects really occur and how they look in practice.
2. **Keep the pattern, not the case.** From each order, record only the type
   of defect and the kind of proceeding it arose in. No names, case numbers,
   facts or text are carried over.
3. **Write a fresh synthetic bundle** around that pattern, with invented
   parties and an invented court, as in this sample.
4. **Check the key.** A second person works through every bundle without the
   answer key. Any bundle where the two disagree is rewritten or dropped.
5. **Publish** the bundles, the key and the list of public orders the
   patterns were drawn from, so the taxonomy can be checked and corrected.

The taxonomy of eight defect types above is public knowledge of the kind found
in any court's filing instructions. It will grow as the survey of public
orders shows which defects are common and which are rare.

## Limits

- Twelve bundles are far too few to measure anything. They are here to show
  the format and to make the worked example in `examples/` runnable.
- The bundles are text, not scanned paper. A real filing has stamps,
  handwriting and poor photocopies. The full set will need to deal with that.
- The fictional rules are much simpler than any real court's rules.

## Licence

The CheckSlip sample data (everything under `checkslip/`) is released under
[Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).
