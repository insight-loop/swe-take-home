# 4. How I would know it works

## What to measure against

There are no labels, so the first job is to create a small set of labels we trust, and a stream of labels that keeps coming.

- **Gold set.** Draw 600 closed cases, stratified by family, language and extracted outcome, and oversampling small equipment types and no-part fixes. Two senior technicians label each case independently: the outcome, the root cause (picked from the catalogue or written as free text), and *"could you tell the cause from this record?"*. 100 cases are labelled by both, to measure agreement. At about 2 minutes a case, that is roughly 25 technician-hours. The gold set is never used for tuning: a separate 200-case tuning set is.
- **Parts as an independent check.** On every historical case, the parts actually replaced are a second opinion that costs nothing. It is not a label (see the design note), but it disagrees loudly when a cause is wrong.
- **Close-out confirmations.** Once live, the technician's *"What was it?"* tap and the logged answers become the ongoing label stream. They are used for calibration and drift, with one guard: they are compared with replaced parts to detect rubber-stamping.

## What to measure

| Layer | Metric | Why this one |
| --- | --- | --- |
| Extraction | Outcome accuracy; cause-component accuracy against gold; grounding-rejection rate | Catches a wrong reading of the notes before it becomes a wrong cause |
| Labels | Label precision and recall (did we use the right cases as cause labels?); exclusion rate per family | Exclusions that are not random bias every count downstream |
| Catalogue | **B-cubed precision and recall, F0.5**, per family and overall; share of gold causes present in the catalogue | Precision is weighted above recall because an over-merge is silent and sends the wrong part; an over-split is visible |
| Ranking (offline) | Top-1 and top-3 accuracy of the true cause; **van coverage**, the share of cases where the parts actually used were on the recommended list | Top-3 is what a dispatcher reads. Van coverage is the closest offline stand-in for first-time fix |
| Probabilities | Log loss; reliability curve and expected calibration error (ECE) per family | The product shows numbers, so the numbers have to mean what they say |
| Online | **First-time-fix rate**; repeat visits within 30 days; time from arrival to confirmed cause; share of sessions closed with a confirmed cause | The business outcome, plus whether people actually use it |

Offline ranking is scored on a **time split** (fit before T, score the 8 weeks after), sliced by language, by type size (head vs. tail) and by description length. "no crank, dead panel" is a different problem from a five-line description. Every ranking metric is compared with two baselines: the **family prior** (the static "top causes for this family" list) and **lexical retrieval** (BM25 plus error codes).

Online, I would roll out in three steps:

1. **Shadow mode.** Compute the panel's output but do not show it; score it against the eventual outcome.
2. **Pilot.** Two dispatch teams use it.
3. **A/B rollout by team.** First-time-fix rate is the primary metric. Teams, not individual cases, are randomised, because the panel changes how a dispatcher works.

One prerequisite: first-time fix cannot be measured from the fields we have. There is no asset ID linking a rebooked visit (C-48801) to the first one. Getting that link from the source system comes before the pilot.

## What would make me stop and rethink

| Result | What it would mean | What I would do instead |
| --- | --- | --- |
| Technicians agree on the root cause with Cohen's κ < 0.6 on the double-labelled 100 | "Root cause" at component level is not a well-defined label in this data | Coarsen to the part level (what goes on the van), or to the subsystem |
| Extraction cause accuracy < 85 % against gold | The labels are too noisy to count | A stricter prompt or a larger model; if that fails, labels come only from cases where parts and text agree |
| Catalogue B-cubed precision < 0.9 after tuning | Causes are being merged that need different parts | Tighten the threshold, add repair-action cannot-links, and spend more review time on the head families |
| Top-3 accuracy is less than 10 points above the family-prior baseline | Free-text descriptions carry little signal beyond the equipment type | Ship the static family list (no ML needed) and invest in the question flow, which is where the signal would have to come from |
| ECE > 0.05 after temperature scaling | The percentages are misleading | Show rankings only, until there is enough confirmation data to calibrate |
| In the pilot, > 90 % of close-outs confirm the top suggestion while replaced parts disagree | Automation bias: the feedback loop is poisoning its own labels | Change the close-out UI (shuffle the order, require the part) before using those labels |

The 10-point bar is a judgement call. The panel costs the dispatcher attention on every call. If it is only marginally better than a laminated card of top causes, the card is the better product.

## What the repository already does

`diagnostic-assist evaluate` scores the catalogue against `data/gold_causes.json` (outcome accuracy, label precision and recall, B-cubed per family). `--sweep` runs the threshold and part-weight grid. Both run on the 22 sample cases with gold labels I wrote. That only shows the harness works. The 600-case gold set is what would tell us whether the method does.
