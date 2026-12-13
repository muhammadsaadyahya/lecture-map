# LectureMap eval report (2026-12-14_0000)

Golden set: 28 questions (24 with expected moments are scored for retrieval; not-in-playlist questions have none and are scored in the generation evals).

Matching: a chunk is relevant if it is from the same video and overlaps an expected moment or starts within 30 s of it.

## Retrieval (counted in code, no LLM)

| Run | Hit@3 | Recall@3 | Precision@3 | Hit@5 | Recall@5 | Precision@5 | MRR |
|---|---|---|---|---|---|---|---|
| e5/dense | 0.71 | 0.64 | 0.57 | 0.88 | 0.77 | 0.56 | 0.66 |
| e5/sparse | 0.75 | 0.64 | 0.54 | 0.79 | 0.70 | 0.47 | 0.71 |
| e5/hybrid | 0.79 | 0.68 | 0.58 | 0.88 | 0.81 | 0.57 | 0.75 |
| minilm/dense | 0.75 | 0.69 | 0.50 | 0.96 | 0.84 | 0.47 | 0.64 |
| minilm/sparse | 0.75 | 0.64 | 0.54 | 0.79 | 0.70 | 0.47 | 0.71 |
| minilm/hybrid | 0.96 | 0.82 | 0.57 | 1.00 | 0.90 | 0.52 | 0.80 |

### Per type and language (minilm/hybrid)

| Group | n | Hit@3 | Recall@5 | MRR |
|---|---|---|---|---|
| type:explanation | 8 | 0.88 | 1.00 | 0.91 |
| lang:en | 20 | 0.95 | 0.88 | 0.79 |
| type:fact | 5 | 1.00 | 1.00 | 1.00 |
| type:multi-video | 7 | 1.00 | 0.71 | 0.48 |
| lang:ur | 4 | 1.00 | 1.00 | 0.83 |
| type:partial | 1 | 1.00 | 0.50 | 1.00 |
| type:tricky-wording | 3 | 1.00 | 1.00 | 0.83 |

### Worst 3 questions (minilm/hybrid)

- **u4** (multi-video) "RAG vs fine-tuning, when should I use which?": recall@5 0.50, MRR 0.33. Cause: retrieval miss. Top 5: bL92ALSZ2Cg@480, X0btK9X0Xnk@3500, pSVk-5WemQ0@2246, X0btK9X0Xnk@2150, X0btK9X0Xnk@3452
- **p9** (multi-video) "What are embedding models and what are they used for?": recall@5 0.50, MRR 0.33. Cause: retrieval miss. Top 5: HdcLE8JuMrA@479, HdcLE8JuMrA@4656, HdcLE8JuMrA@5544, HdcLE8JuMrA@288, HdcLE8JuMrA@4758
- **p11** (multi-video) "How do I get JSON back from an LLM instead of plain text?": recall@5 0.50, MRR 0.33. Cause: retrieval miss. Top 5: Op6PbJZ5b2Q@121, HdcLE8JuMrA@1795, Op6PbJZ5b2Q@1301, SEWS9P4ODmc@2345, Op6PbJZ5b2Q@1602
