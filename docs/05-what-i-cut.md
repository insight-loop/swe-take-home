# 5. What I cut

**From the product**

- **Urgency prediction.** There is no urgency or SLA signal in the data to learn from, and getting it wrong is expensive. The dispatcher keeps that decision. It could come later from SLA and priority fields if those exist.
- **Asset history ("third time this month").** This would probably be the strongest single feature, but the export has no asset or serial ID. That same gap blocks measuring first-time fix, so it is the first thing I would ask for.
- **Service manuals, OEM bulletins and photos.** High value, but it is a second retrieval problem, over documents instead of cases. I designed one problem properly rather than two thinly.
- **Voice input.** It matters for a technician wearing gloves. It changes the input to the pipeline, not the pipeline itself, so it is the first UI follow-up.
- **Automatic parts ordering, stock and van-space optimisation.** The van list shows coverage and stops there. Optimising against stock and cost needs inventory data and buy-in from operations.
- **Technician skill matching and scheduling.** Out of scope for diagnosis.
- **Offline mode on the technician's phone.** The design caches the last result. A real offline mode needs the catalogue and question table on the device, which is a separate project.

**From the method**

- **A supervised classifier, or fine-tuned embeddings.** These need trusted labels first. Once the gold set confirms label quality, contrastive fine-tuning of the symptom embedding on (description, cause) pairs is the obvious next step for retrieval.
- **Splitting causes by failure mode.** A cause is a component. "Intake screen blocked → clean" and "intake screen torn → replace" are one cause, with the failure mode shown as an attribute. I would revisit this if the gold set shows technicians disagree with merged causes.
- **Multi-cause visits.** Each case gets one primary root cause. Two independent faults found on one visit lose the second.
- **Causes shared across families** (a battery on a compressor and on a platform). Clusters are per family. Sharing would help small families, but it risks merges across machines that work differently.
- **Recency weighting.** Old cases may reflect superseded part revisions. All cases currently count equally; a decay is one parameter in the fit, worth testing on the time split.
- **PII handling beyond the basics.** The prompt forbids copying personal data, and data stays in the EU region. Proper redaction before storage (names and phone numbers in descriptions) needs a decision on the redaction tool and a privacy review.
- **Translating catalogue names and questions.** Assumed to be a one-time LLM pass plus review per family. Not designed further.

**From the code**

- **Real Bedrock calls.** No credentials. The extractor, batch format and embedder are written and tested against a fake client, but have never hit AWS. The sample uses recorded responses I wrote to match the prompt.
- **A real embedding model.** The char-n-gram stand-in measures spelling, not meaning. The threshold of 0.45 belongs to it alone, and the build refuses to reuse that threshold with another embedder.
- **The parts master.** Part class and role (consumable, whole unit) are derived from SKU conventions in the sample. In production they come from the ERP material master.
- **Database, review UI, orchestration, and the whole online path.** Stubs with notes in `stubs.py`; design in 02.
- **Statistical evidence from 22 cases.** The tests and the sweep show the machinery does what it is designed to do. They say nothing about how well it works on 100k cases.
