# Cause catalogue review

## Aerial Platform AP

3 cases, 3 used as cause labels, 0 excluded. Embedder `char-ngram-3-5+words/4096`, threshold 0.45, extractor `recorded|2026-12-05.1`.

| cause_id | support | cases | aliases | parts | types |
| --- | ---: | ---: | --- | --- | --- |
| `aerial-platform-ap/rod-seal-boom-cylinder` | 1.5 | 2 | rod seal (boom cylinder); seal (boom cylinder) | SEALKIT-BC-120×1 | AP-120 1.5 |
| `aerial-platform-ap/hydraulic-cylinder-boom` | 1 | 1 | hydraulic cylinder (boom) | CYL-BOOM-120×1 | AP-120 1 |

**Needs review**

- nothing close to the threshold, no part/name disagreements

**Excluded cases**

- none

## Air Compressor CX

14 cases, 11 used as cause labels, 3 excluded. Embedder `char-ngram-3-5+words/4096`, threshold 0.45, extractor `recorded|2026-12-05.1`.

| cause_id | support | cases | aliases | parts | types |
| --- | ---: | ---: | --- | --- | --- |
| `air-compressor-cx/connecting-rod-bearing` | 2 | 2 | connecting rod bearing; connecting rod bearing (crankshaft) | BEARING-CR-CX×2 | CX-450 2 |
| `air-compressor-cx/main-contactor` | 2 | 2 | main contactor | CONTACTOR-M1×2 | CX-450 2 |
| `air-compressor-cx/valve-plate-compressor` | 2 | 2 | valve plate (compressor head); valve plate (compressor) | VALVEPLATE-CX×2 | CX-450 2 |
| `air-compressor-cx/alternator` | 1 | 1 | alternator | ALT-450×1 | CX-450 1 |
| `air-compressor-cx/battery` | 1 | 1 | battery | BATT-95AH×1 | CX-450 1 |
| `air-compressor-cx/ground-strap-frame` | 1 | 1 | ground strap (frame) | — | CX-450 1 |
| `air-compressor-cx/intake-screen-cooling-air-inlet` | 1 | 1 | intake screen (cooling air inlet) | — | CX-450 1 |
| `air-compressor-cx/reed-valve-cylinder-head` | 1 | 1 | reed valve (cylinder head) | REED-CX×1 | CX-300 1 |

**Needs review**

- nothing close to the threshold, no part/name disagreements

**Excluded cases**

- C-49118 (non_technical): not a technical case
- C-49203 (replaced_without_diagnosis): whole unit swapped without diagnosis: the failed component is unknown
- C-49301 (no_fault_found): no fault found: counts towards the family's no-fault-found rate, not a cause

## Water Chiller CH

5 cases, 5 used as cause labels, 0 excluded. Embedder `char-ngram-3-5+words/4096`, threshold 0.45, extractor `recorded|2026-12-05.1`.

| cause_id | support | cases | aliases | parts | types |
| --- | ---: | ---: | --- | --- | --- |
| `water-chiller-ch/seal-condenser-water-pump` | 2 | 2 | mechanical seal (condenser water pump); seal (condenser water pump) | SEAL-PMP-CH×2 | CH-200 1, CH-350 1 |
| `water-chiller-ch/compression-fitting-chilled-water-return-line` | 1 | 1 | compression fitting (chilled water return line) | FITTING-22MM×1 | CH-200 1 |
| `water-chiller-ch/drain-line-condensate-drain-pan` | 1 | 1 | drain line (condensate drain pan) | — | CH-200 1 |
| `water-chiller-ch/schrader-valve-suction-line` | 1 | 1 | schrader valve (suction line) | SCHRADER-SUC×1 | CH-200 1 |

**Needs review**

- nothing close to the threshold, no part/name disagreements

**Excluded cases**

- none
