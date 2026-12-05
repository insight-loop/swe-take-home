# AI usage

<!--
  CANDIDATE: this note must be in your own words and true. The first section is an accurate
  description of how the AI was used to produce this repository. The second section is yours
  to fill in: only list overrides that actually happened. Delete this comment before sending.
-->

## Where I used AI

I worked with Claude Code (Claude Opus 5.5) throughout:

- **Research.** It checked current facts the design depends on: Cohere Embed v4 availability on Bedrock in EU regions, pgvector 0.8 iterative scans on Aurora, the Bedrock batch-inference discount, and the OpenSearch Serverless minimum cost.
- **Code.** It drafted the package, the tests and the CLI. It also wrote `data/recorded_extractions.json` (what the extraction prompt should return for each sample case) and the illustrative gold labels in `data/gold_causes.json`.
- **Documents.** It drafted the documents in `docs/` from the design decisions.

The part/location split in the extraction schema came out of running the code. The first version embedded one `component` string, and the sample showed "boom cylinder seal" landing nearer "boom cylinder" than "boom cylinder rod seal". The schema was changed in response.

## Where I overrode it

<!-- CANDIDATE: replace with real instances, for example:

- "The model suggested X. I chose Y because Z."
Keep to the ones you can talk through in the follow-up. -->

- _to be filled in by the candidate_
