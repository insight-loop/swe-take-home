# 2. Design note

## The shape of the problem

Every closed case holds a symptom (`customer_description`) and, separately, what was found (`technician_notes`, `resolution_text`, `parts_replaced`). No case holds a cause label. So the system has two halves:

- **Offline:** read each closed case and turn it into *(symptom → cause)*.
- **Online:** for a new symptom, count what similar symptoms turned out to be.

The rule is **LLMs read, counts decide.** An LLM is the right tool for reading "Hauptschuetz defekt" or "temp fix w/ sealant". It is the wrong tool for saying "35 %": its stated probabilities are not calibrated, not repeatable and cannot be counted. So no number a user sees comes from a model's opinion.

Probabilities, the van list, the questions and the evaluation are all counted in units of *cause*. That makes the **cause catalogue** the riskiest part, and it is the part I built ([03](03-component.md)).

## Pipeline

```text
OFFLINE   backfill once · nightly increment · weekly rebuild
  export ─▶ 1 Extract ─▶ 2 Validate ─▶ 3 Catalogue ─▶ 4 Index ─▶ 5 Fit
  (S3)      LLM/case     rules +       per family      pgvector    k, τ, α, β
                         weights       + review queue  + obs table on a time split
ONLINE    per description
  text ─▶ 6 Fast path (p95 ≤ 1.5 s) ─▶ causes + P ─▶ 7 Questions ─▶ answer ─▶ re-rank (≤ 300 ms)
          └▶ 6b Deep path (≤ 6 s): LLM-normalised query, re-retrieve, swap in only if the ranking changes
  close-out "What was it?" ─▶ confirmed label ─▶ back into 4 and 5
```

| # | Stage | Decision | What it costs |
| --- | --- | --- | --- |
| 1 | **Extract** | One LLM call per case. It returns the outcome (fixed / temporary fix / no fault found / unit swapped / non-technical / unclear), the root cause as *part + location + failure mode + verbatim evidence*, the SKUs that fixed it, the checks made, and the symptom in English. Outcome and failure mode come from closed lists; the part is open text. Model pinned, temperature 0. | A model or prompt change means re-extracting everything (~$150) and re-scoring on gold first. |
| 2 | **Validate** | Deterministic checks: the evidence must appear in the *technician's* text (≥ 90 % after folding); the SKUs must be on the case; a whole-unit swap is never a cause; outcome and cause must agree. Weight 1.0 for fixed, 0.5 for a temporary fix, otherwise 0. No LLM self-confidence. | Some true labels are rejected, e.g. when the model trims a quote. Measured on gold. |
| 3 | **Catalogue** | Per family: group cases into (part, location, part class) signatures, use a part-weighted name distance, and run constrained average-linkage clustering under a threshold. A shared part class is must-link; disjoint classes are cannot-link. Close or contested decisions go to a review queue. | Human review: about a day per large family, then weekly deltas. A cause is a *component*, so "worn" and "cracked" are one cause. |
| 4 | **Index** | Vectors of the symptom side only (raw description and normalised English), with cause, weight, type, date and error codes. The technician text is never embedded, because the live query never has it. | Two vectors per case. |
| 5 | **Fit** | Choose k, τ, α, β by minimising log loss on a **time split** (score the 8 weeks after T). A random split leaks rebooked visits. Calibration is checked per family. | Small families share parameters fitted across families. |
| 6 | **Fast path** | Embed the query (~150 ms), take the top 50 neighbours *within the family* plus cases sharing an error code, and vote: `p(c) ∝ Σᵢ exp(sᵢ/τ)·wᵢ·β^[same type]·1[cᵢ=c] + α·prior(c)`. "Something else" gets `α·prior(other)`. Small types fall back to their family automatically. Numbers are shown only if the Kish effective sample size is ≥ 8. | Quality is capped by how well raw symptom embeddings separate causes. |
| 6b | **Deep path** | An LLM expands shorthand ("hyd. lk @ boom cyl"), then retrieval runs again on the normalised vectors. Results stream over SSE. | One LLM call per query; kept off the critical path. |
| 7 | **Questions** | Expected information gain using P(answer \| cause) from the observation table (decision-theoretic troubleshooting, Heckerman et al. 1995). Dispatchers get phone-answerable questions; technicians get checks ranked by gain per minute. Naive-Bayes update, no LLM call. | Answers are not truly independent. The table starts thin, because notes record what was notable, and fills up from logged answers. |

**Why not the obvious alternatives?**

- **Parts replaced as the label.** In the sample, three of the 19 cases with a cause were fixed without a part (ground strap, intake screen, condensate drain). A warranty swap of `UNIT-CX450` says nothing about what failed, and SKUs differ by type for the same cause. So parts are the strongest *constraint*, not the label.
- **A supervised classifier.** It needs trusted labels, must be retrained whenever the catalogue changes, and handles causes with three examples badly. kNN shows its evidence and adapts as soon as a case is indexed.
- **An LLM with RAG producing causes and probabilities.** Uncalibrated and unrepeatable; see the rule above.

## Data structures

One labelled case. In C-49002 the symptom (a flat battery) is not the cause (the alternator):

```json
{
  "case_id": "C-49002", "equipment_family": "Air Compressor CX", "equipment_type": "CX-450",
  "created_at": "2026-02-17T08:30:00Z",
  "symptom": { "raw": "Battery dead again, third time this month.",
               "normalised_en": "Battery repeatedly flat, third time this month.",
               "error_codes": [], "vec_raw": "halfvec(1024)", "vec_norm": "halfvec(1024)" },
  "label":   { "outcome": "fixed", "part": "alternator", "location": "", "failure_mode": "no_output",
               "evidence": "Alternator output 12.1V at 1500rpm, not charging.",
               "root_cause_parts": ["ALT-450"], "weight": 1.0, "issues": [],
               "cause_id": "air-compressor-cx/alternator",
               "extractor": "<model-id>|2026-12-05.1", "catalogue": "cx-2026-w49" },
  "observations": [ { "check": "battery test", "finding": "serviceable" },
                    { "check": "alternator output voltage", "finding": "12.1 V at 1500 rpm" } ]
}
```

Raw exports are kept in S3 as monthly Parquet files. Everything else is in Aurora PostgreSQL:

| Table | Contents |
| --- | --- |
| `case_label` | The `label` block, one row per (case, extractor version), so a re-extraction can be compared before it is used |
| `case_symptom` | `case_id, family, type, created_at, cause_id, weight, error_codes text[], vec_raw, vec_norm`; B-tree index on `family`, GIN on `error_codes` |
| `cause` | `cause_id, family, name, name_i18n, status (proposed/approved/retired), part_classes, parts, support_by_type, superseded_by`. Retired IDs are kept so old feedback still resolves |
| `observation`, `cause_observation` | The question bank (wording in 4 languages, audience, minutes) and finding counts per cause |
| `session` | Description, answers, the distribution shown, versions, confirmed cause. Evaluation and calibration run on this |

**Matching against 100k cases.** First filter by family, which shrinks the set by an order of magnitude. Then run an **exact** cosine scan over `halfvec` within the family. The whole corpus is about 200 MB of vectors, so this takes tens of milliseconds and loses no recall. HNSW is not worth it until one family passes about 50k rows. At that point I'd use pgvector 0.8 *iterative scans*, since before 0.8 filtered HNSW queries could silently return too few rows. Error-code matches come from an indexed lookup and are unioned in: a shared "E207" outweighs any embedding similarity.

## Processing

- **Backfill (about a week elapsed, almost all of it human review).** Step Functions runs:
  1. A Bedrock **batch inference** job over 100k records. Half the on-demand price, results within 24 h. About 1,800 input tokens per case (the tool schema is ~1,100 of them; the case itself ~100), so roughly 180M input and 20M output tokens. With a small model at batch price that is **≈ $100–200**.
  2. Validation in an ECS task.
  3. Cohere Embed v4 embeddings, 96 texts per call, **< $5**.
  4. Catalogue build per family, in minutes.
  5. Review of the review queue.
  6. Fit.
  7. Publish.
- **Nightly (about 500 cases).** Each case goes through on-demand extraction (cents) and validation. `CauseAssigner` then places it by shared part class first, then by name distance under the same threshold, and otherwise **pools** it. The case is embedded and upserted, and priors are re-aggregated in SQL. Nothing is re-clustered nightly, because that would reshuffle causes under the users.
- **Weekly.** Rebuild per family. Cause IDs carry over by member overlap, and retired IDs are never reused (`versioning.py`). Reviewers see only what changed. A release is blocked if gold metrics get worse.
- **Monthly.** Re-fit k, τ, α, β and calibration on the latest 8 weeks.

## Failure modes, and how we would find out

| Where | Goes wrong quietly | How we find out |
| --- | --- | --- |
| Extract | Invents or paraphrases a cause | Grounding check rejects it; a technician audits 50 random labels a week; alarm on the rejection rate per family |
| Extract | A warranty swap or temporary fix becomes a confirmed cause | Outcome rules; whole-unit SKUs are never a cause by construction; weekly outcome mix per family |
| Validate | Exclusions are not random: messy notes (often intermittent faults) drop out, so the catalogue leans towards easy causes | Exclusion rate per family and per technician; compare the symptoms of excluded and included cases |
| Catalogue | **Over-merge**: two causes needing different parts become one | Cannot-links on part classes; review queue; B-cubed precision on gold; live, confirmed causes whose replaced part is not on the cause's list |
| Catalogue | No-part causes have no constraints. In the sample, at threshold ≥ 0.70 the intake screen joins *main contactor* and the ground strap joins *battery* | Review band around the threshold; threshold tuned for F0.5 (precision first) |
| Rebuild / embedder | Renames break feedback; a new embedder changes what the threshold means | ID carry-over with a rename report; each catalogue records its embedder, and the build refuses a mismatched config |
| Retrieval | A novel symptom or new type still produces confident-looking numbers | Low maximum similarity or ESS < 8 → ranking without numbers; daily share of such queries |
| Posterior | Miscalibration | Weekly reliability curve against close-out confirmations; alarm if ECE > 0.05 |
| Feedback | Technicians rubber-stamp the top suggestion | No preselection; compare confirmed causes with replaced parts; top-1 confirmation > 90 % with parts disagreeing → investigate |
| Latency | Bedrock throttles | 800 ms timeout on the embedding → fall back to error codes plus the family prior, flagged in the UI |

## Stack (AWS)

- **Region.** EU. Cohere Embed v4 runs in-region in eu-west-1; Claude-family models run through Bedrock EU cross-region inference. Customer text never leaves AWS or the EU.
- **Storage.** S3 (exports, batch I/O, versioned catalogue snapshots) and **Aurora PostgreSQL Serverless v2 with pgvector 0.8** (labels, catalogue, vectors, sessions). Labels and vectors share one transactional store, so renaming a cause is a single transaction. *Hurts when* lexical search matters: Postgres full-text search is weak on mixed-language text. Exact error-code matching is all we need today. If that changes, OpenSearch has a floor of about $350 a month.
- **Compute.** Step Functions with ECS Fargate tasks for the offline stages (Python 3.12, numpy, pydantic, boto3). Online, **FastAPI on Fargate**: at least 2 tasks behind an ALB, SSE for the deep path. Not Lambda, because cold starts with numpy and a DB pool eat into a 3 s p95. *Hurts:* we pay for idle tasks (about $70 a month).
- **Models.** Bedrock: a small Claude-class model for extraction and normalisation, and Cohere Embed v4 for multilingual vectors. *Hurts:* when a model is deprecated, everything is re-extracted, so versions are pinned and that cost is budgeted.
- **Frontend.** A React + TypeScript panel embedded in the dispatcher web app and the technician app (PWA or webview). It caches the last result for weak signal. *Hurts if* the technician app is native and offline-first: then the panel goes native against the same API.
- **Observability.** CloudWatch alarms on per-stage latency, pooled share, exclusion rate, ECE and fallback rate.
- **Cost.** Aurora $100–250, Fargate $70, Bedrock $5–20, S3 and CloudWatch $20: **about $200–400 a month**, plus about $200 one-off for the backfill.
