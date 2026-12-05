# 3. The component: the root-cause catalogue

## Why this part

Everything the product shows is counted in units of *cause*: the probabilities, the van list, the questions, and the evaluation. Nobody has ever defined those units. Retrieval, embeddings and kNN are established technology and will roughly work. But if the cause units are wrong, everything built on them is wrong in a way that does not show:

- Merge "main contactor" with "loose ground strap" because both read as *no power*, and the system confidently sends the wrong part.
- Split "Hauptschuetz defekt" from "main contactor coil open", and the system halves its own evidence.
- Let a warranty unit swap become a cause called "compressor unit", and the system learns nothing true.

The evaluation would not catch any of this, because it scores in the same units. That makes the catalogue the most likely single reason for the whole system to fail.

## What it does

```text
sample_cases.json
  └─ extract ............ LLM per case -> outcome, part + location, failure mode, verbatim evidence,
  │                      root-cause SKUs, checks, symptom in English       extraction/{schema,prompt,extractors}.py
  └─ validate ........... evidence in technician text? SKUs on the case? no unit swaps?
  │                      outcome consistent? -> label weight 1 / 0.5 / 0   extraction/validate.py
  └─ signatures ......... group cases by (part, location, diagnostic part classes)       catalogue/build.py
  └─ distance ........... 0.7 · d(part) + 0.3 · d(location), cosine                     catalogue/distance.py
  └─ constraints ........ shared part class -> must-link; disjoint -> cannot-link       catalogue/build.py, parts.py
  └─ cluster ............ constrained average linkage, distance threshold               catalogue/clustering.py
  └─ catalogue + review . causes with parts / types / failure modes, review queue       catalogue/{build,model}.py, report.py
  └─ nightly / weekly ... assign new cases or pool them; rebuild with stable IDs        catalogue/{assign,versioning}.py
  └─ evaluate ........... B-cubed against gold labels, threshold sweep                  evaluation.py
```

| Implemented | Stubbed (signature + note on the real implementation) |
| --- | --- |
| Schema, prompt, Bedrock Converse extractor, batch-record builder and parser (all written and tested with a fake client, but never run against AWS) | Error-code normaliser, symptom indexing, observation table, posterior fit, online `cause_distribution`, `next_questions` (`stubs.py`) |
| Recorded-response extractor for the sample | Real Bedrock runs. No credentials here, so `data/recorded_extractions.json` stands in for recorded responses, written to match the prompt |
| Validation and label weights | Parts master lookup. `SkuPartCatalog` derives part class and role from SKU conventions |
| Constrained clustering, catalogue, review queue | Embeddings. `CharNgramEmbedder` is a deterministic stand-in; `BedrockEmbedder` (Cohere Embed v4) is written but not run |
| Nightly assignment, ID carry-over, evaluation and sweep, CLI | Database, review UI, orchestration |

## Decisions that are in the code

- **Root causes are read only from technician text.** The grounding check rejects evidence quoted from the customer. C-48712's "oil" was condensate.
- **No LLM self-confidence.** Label weight comes from deterministic checks. A temporary fix counts 0.5: it is the technician's suspicion, but it is also exactly the visit that failed first-time fix, so dropping it would bias the catalogue towards easy causes.
- **A cause is a component, not component × failure mode.** It has to decide what goes on the van. "Coil open" and "defekt" are the same cause.
- **Part and location are separate fields.** I started with one `component` string. On the sample, the char-n-gram distance put "boom cylinder seal" (the temporary fix that ordered a seal kit) at 0.16 from "boom cylinder" (a full cylinder replacement) and 0.20 from "boom cylinder rod seal" (the seal kit). It would have attached to the wrong cause. I expect a semantic embedding to show the same bias, because most of the string is the shared location. After the split, with the part weighted at 0.7, the seal case sits 0.23 from the rod seal and 0.84 from the cylinder.
- **Parts are constraints, not labels.** Must-link joins "condenser water pump mechanical seal" (CH-350) with "seal (condenser water pump)" (CH-200) across types. Cannot-link keeps "seal kit" and "cylinder" apart, and the constraint propagates through merges. Consumables (refrigerant) and whole-unit swaps never create links; otherwise every refrigerant leak would collapse into one cause.
- **Average linkage, a threshold, and no k.** Rare causes survive as singletons instead of being dropped as noise (HDBSCAN) or forced into a big cluster (k-means). The threshold is tuned for **F0.5**, because an over-split is visible on screen while an over-merge is silent and sends the wrong part.
- **The review queue is part of the output.** It lists every merge or split within ±0.08 of the threshold and every place where names and parts disagree (`parts_forced_split`, `parts_forced_merge`, `constraint_conflict`).
- **Stable IDs.** A rebuild inherits IDs by member overlap and never reuses a retired ID. Confirmed-cause feedback points at IDs, so a rename must not break it.

## On the sample

```text
$ diagnostic-assist build
22 cases, 0 extraction failures, 86% usable as cause labels
Aerial Platform AP: 2 causes   rod-seal-boom-cylinder (C-48604, C-48801 at 0.5) · hydraulic-cylinder-boom
Air Compressor CX:  8 causes   main contactor (EN + DE) · valve plate (EN + IT) · connecting rod bearing (EN + DE) · …
                               excluded: C-49118 billing, C-49203 warranty unit swap, C-49301 no fault found
Water Chiller CH:   4 causes   seal (condenser water pump) across CH-350 + CH-200 · …
```

The `--sweep` grid shows a flat stretch of perfect scores from 0.25 to 0.65 at part weight 0.7. I took 0.45 from the middle. Below 0.25, the temporary-fix seal splits off. From 0.70 up, the two no-part causes are absorbed: the intake screen into *main contactor*, the ground strap into *battery*. That is the vulnerability recorded in the design note. On 22 cases, all of this shows the machinery behaves as intended. It is **not evidence that the method works**: the real gold set is described in [04-evaluation.md](04-evaluation.md).

`diagnostic-assist replay` splits the sample at 2026-02-20 and simulates the nightly and weekly paths:

- The later valve-plate case (C-49266, Italian) is assigned to the existing cause by its shared part.
- Causes never seen before are pooled rather than forced into a wrong cause.
- The weekly rebuild proposes the pooled ones as new causes.
- The valve-plate cause's display name changes in the rebuild, but its ID does not.

## Running it

```bash
pip install -e '.[dev]'          # numpy + pydantic; or: export PYTHONPATH=src
pytest                           # 57 tests
diagnostic-assist build          # -> out/catalogue/*.json, out/review.md
diagnostic-assist evaluate       # B-cubed vs data/gold_causes.json   (--sweep for the grid)
diagnostic-assist replay         # nightly assignment + weekly rebuild with ID carry-over
```

## What I would build next, in order

1. **Run the real extractor on 2,000 cases** through Bedrock (about $5) and have a technician audit 200 of them. This measures grounding rejections and outcome accuracy before anything else is built on top.
2. **The gold set and a labelling page** (see 04). Without it, the threshold and part weight are guesses.
3. **Swap in Cohere Embed v4**, re-tune the threshold and part weight on gold, and compare with the stand-in, so we know what the semantic model actually buys.
4. **A review UI** over the review queue: approve, merge, split, rename. Decisions are stored as constraints that the next rebuild respects.
5. **Observation canonicalisation**, using the same machinery on `Observation.check`, which unlocks the question ranking.
6. **Then the online path**: index, fit, fast path.
