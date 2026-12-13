# LectureMap eval report (2026-12-14_0014)

Golden set: 28 questions (24 with expected moments are scored for retrieval; not-in-playlist questions have none and are scored in the generation evals).

Matching: a chunk is relevant if it is from the same video and overlaps an expected moment or starts within 30 s of it.

## Retrieval (counted in code, no LLM)

| Run | Hit@3 | Recall@3 | Precision@3 | Hit@5 | Recall@5 | Precision@5 | MRR |
|---|---|---|---|---|---|---|---|
| e5/dense | 0.75 | 0.65 | 0.60 | 0.88 | 0.78 | 0.58 | 0.71 |
| e5/sparse | 0.75 | 0.64 | 0.60 | 0.79 | 0.70 | 0.51 | 0.73 |
| e5/hybrid | 0.83 | 0.73 | 0.62 | 0.88 | 0.82 | 0.62 | 0.76 |
| minilm/dense | 0.83 | 0.72 | 0.54 | 1.00 | 0.87 | 0.50 | 0.67 |
| minilm/sparse | 0.75 | 0.64 | 0.60 | 0.79 | 0.70 | 0.51 | 0.73 |
| minilm/hybrid | 0.96 | 0.83 | 0.61 | 1.00 | 0.91 | 0.57 | 0.81 |

### Per type and language (minilm/hybrid)

| Group | n | Hit@3 | Recall@5 | MRR |
|---|---|---|---|---|
| type:explanation | 8 | 0.88 | 1.00 | 0.91 |
| lang:en | 20 | 0.95 | 0.90 | 0.80 |
| type:fact | 5 | 1.00 | 1.00 | 1.00 |
| type:multi-video | 7 | 1.00 | 0.77 | 0.52 |
| lang:ur | 4 | 1.00 | 1.00 | 0.83 |
| type:partial | 1 | 1.00 | 0.50 | 1.00 |
| type:tricky-wording | 3 | 1.00 | 1.00 | 0.83 |

### Worst 3 questions (minilm/hybrid)

- **p11** (multi-video) "How do I get JSON back from an LLM instead of plain text?": recall@5 0.50, MRR 0.33. Cause: retrieval miss. Top 5: Op6PbJZ5b2Q@121, HdcLE8JuMrA@1795, Op6PbJZ5b2Q@1301, SEWS9P4ODmc@2345, Op6PbJZ5b2Q@1602
- **p15** (multi-video) "How do I make my chatbot remember earlier messages?": recall@5 0.50, MRR 0.50. Cause: retrieval miss. Top 5: 3TGqlQxpuU0@3160, 3TGqlQxpuU0@2509, 3TGqlQxpuU0@4598, 3TGqlQxpuU0@4149, 3TGqlQxpuU0@2709
- **u6** (partial) "What is computer vision?": recall@5 0.50, MRR 1.00. Cause: retrieval miss. Top 5: YcAYmIFtA0o@2521, X0btK9X0Xnk@751, X0btK9X0Xnk@1150, YcAYmIFtA0o@1463, X0btK9X0Xnk@1401
