# Diagnostic Assist: take-home submission

A panel for dispatchers and technicians. It ranks the likely root causes of a fault, with honest probabilities. It asks the question or suggests the check that would most change that ranking. It closes with the technician confirming the actual cause in one tap, which produces the labelled data this corpus has never had.

The design rule is **LLMs read, counts decide**:

- **Offline**, an LLM reads each closed case and records what was actually wrong, and deterministic checks decide whether to believe it.
- **Online**, probabilities come from counting what similar symptoms turned out to be, never from a model's opinion.

**The component I built** is the root-cause catalogue: turning 100k unlabelled, multilingual cases into a stable set of causes per equipment family. Every probability, question and metric in the system is counted in those units. If they are wrong, the system is confidently wrong, and its own metrics will not notice.

## Reading order

| Deliverable | File |
| --- | --- |
| 1. What the product is, plus a walkthrough of C-48590 | [docs/01-product.md](docs/01-product.md) |
| 2. Design note | [docs/02-design-note.md](docs/02-design-note.md) |
| 3. The component: why this part, what is built, what is stubbed | [docs/03-component.md](docs/03-component.md) and [src/diagnostic_assist/](src/diagnostic_assist/) |
| 4. How I would know it works | [docs/04-evaluation.md](docs/04-evaluation.md) |
| 5. What I cut | [docs/05-what-i-cut.md](docs/05-what-i-cut.md) |
| AI usage | [docs/06-ai-usage.md](docs/06-ai-usage.md) |

The original brief is in [ASSIGNMENT.md](ASSIGNMENT.md).

## Running it

Python 3.10+, with numpy and pydantic. There are no network calls: the LLM and embedding calls are written against Bedrock but replaced here by recorded responses and a local stand-in embedder.

```bash
pip install -e '.[dev]'          # or: export PYTHONPATH=src
pytest                           # 57 tests, < 1 s
diagnostic-assist build          # catalogues -> out/catalogue/*.json, review report -> out/review.md
diagnostic-assist evaluate       # B-cubed against data/gold_causes.json   (--sweep: threshold x part weight)
diagnostic-assist replay         # nightly assignment + weekly rebuild with stable cause IDs
```

`out/` holds the output of `build` on the sample, so it can be read without running anything.

## Layout

```text
src/diagnostic_assist/
  domain.py, text.py, parts.py      case record, text folding, part class and role
  extraction/                       schema, prompt, Bedrock / batch / recorded extractors, validation
  catalogue/                        distance, constrained clustering, build, assign, versioning
  evaluation.py, report.py, cli.py
  pipeline.py                       where the component sits, and how it runs offline
  stubs.py                          the rest of the system: signatures and notes, not built
data/recorded_extractions.json      stand-in for recorded LLM responses on the 22 sample cases
data/gold_causes.json               illustrative gold labels for the evaluation harness
tests/
```
