# LectureMap eval report (2026-12-14_0110)

Golden set v3: 28 questions, all verified by the user. 24 have expected moments and are scored for retrieval; the 4 not-in-playlist questions are scored by the not-covered floor.

Matching: a chunk is relevant if it is from the same video and overlaps an expected moment or starts within 30 s of it. Each expected moment counts once. Precision@k divides by k even when fewer than k results come back. MRR looks at the first 10 results.

Avg returned: fixed-k runs always return 10 ranked chunks (metrics read the first 3 or 5); grouped runs return 2 per kept video, at most 8.

## (a) What the vectors see: mixed (English + Roman Urdu + Hindi) vs English only

e5 / minilm = mixed text; -en = prefix + English only (dense and BM25). app = MiniLM dense on the mixed text, plus two BM25 vectors: English-only for English questions, mixed for Roman Urdu questions (routed by the app's own language detector). MiniLM reads only the first 128 word-pieces, so 1513 of 1561 MiniLM vectors are identical in mixed and English-only; for MiniLM the change is really in BM25.

| Run | Hit@3 | Recall@3 | Precision@3 | Hit@5 | Recall@5 | Precision@5 | MRR | Avg returned |
|---|---|---|---|---|---|---|---|---|
| e5/dense | 0.75 | 0.65 | 0.60 | 0.88 | 0.78 | 0.58 | 0.71 | 10.0 |
| e5/sparse | 0.75 | 0.64 | 0.60 | 0.79 | 0.70 | 0.51 | 0.73 | 10.0 |
| e5/hybrid | 0.83 | 0.73 | 0.62 | 0.88 | 0.82 | 0.62 | 0.76 | 10.0 |
| minilm/dense | 0.83 | 0.72 | 0.54 | 1.00 | 0.87 | 0.50 | 0.67 | 10.0 |
| minilm/sparse | 0.75 | 0.64 | 0.60 | 0.79 | 0.70 | 0.51 | 0.73 | 10.0 |
| minilm/hybrid | 0.96 | 0.83 | 0.61 | 1.00 | 0.91 | 0.57 | 0.81 | 10.0 |
| e5-en/dense | 0.75 | 0.63 | 0.65 | 0.79 | 0.70 | 0.62 | 0.68 | 10.0 |
| e5-en/sparse | 0.75 | 0.64 | 0.56 | 0.79 | 0.69 | 0.48 | 0.73 | 10.0 |
| e5-en/hybrid | 0.83 | 0.72 | 0.61 | 0.83 | 0.76 | 0.62 | 0.73 | 10.0 |
| minilm-en/dense | 0.79 | 0.68 | 0.53 | 0.96 | 0.83 | 0.49 | 0.65 | 10.0 |
| minilm-en/sparse | 0.75 | 0.64 | 0.56 | 0.79 | 0.69 | 0.48 | 0.73 | 10.0 |
| minilm-en/hybrid | 0.92 | 0.78 | 0.58 | 0.96 | 0.87 | 0.54 | 0.81 | 10.0 |
| app/dense | 0.83 | 0.72 | 0.54 | 1.00 | 0.87 | 0.50 | 0.67 | 10.0 |
| app/sparse | 0.75 | 0.64 | 0.56 | 0.79 | 0.69 | 0.48 | 0.71 | 10.0 |
| app/hybrid | 0.96 | 0.81 | 0.58 | 1.00 | 0.91 | 0.55 | 0.82 | 10.0 |

## (b) and (c) Diversity strategies on hybrid (app)

Multi-video columns are the focus (7 questions).

| Run | Hit@3 | Recall@5 | MRR | Multi-video Recall@5 | Multi-video MRR | Avg returned | Avg videos |
|---|---|---|---|---|---|---|---|
| app/hybrid | 0.96 | 0.91 | 0.82 | 0.74 | 0.74 | 10.0 | 2.6 |
| app/cap2 | 0.92 | 0.80 | 0.81 | 0.63 | 0.74 | 10.0 | 3.7 |
| app/mmr0.5 | 0.92 | 0.89 | 0.82 | 0.67 | 0.71 | 10.0 | 4.1 |
| app/mmr0.7 | 0.96 | 0.92 | 0.83 | 0.77 | 0.73 | 10.0 | 3.6 |
| app/group-rrf-0.80 | 0.88 | 0.77 | 0.80 | 0.60 | 0.75 | 2.8 | 1.4 |
| app/group-rrf-0.85 | 0.88 | 0.77 | 0.80 | 0.60 | 0.75 | 2.8 | 1.4 |
| app/group-rrf-0.90 | 0.88 | 0.75 | 0.80 | 0.52 | 0.75 | 2.7 | 1.3 |
| app/group-dense-0.80 | 0.88 | 0.76 | 0.80 | 0.52 | 0.75 | 4.4 | 2.2 |
| app/group-dense-0.85 | 0.88 | 0.72 | 0.79 | 0.48 | 0.79 | 3.8 | 1.9 |
| app/group-dense-0.90 | 0.83 | 0.68 | 0.75 | 0.48 | 0.79 | 3.2 | 1.6 |
| app/final | 0.96 | 0.92 | 0.83 | 0.77 | 0.73 | 10.0 | 3.6 |
| app/final-camel-split | 0.96 | 0.92 | 0.84 | 0.77 | 0.73 | 10.0 | 3.4 |
| app/final-camel-append | 0.96 | 0.92 | 0.86 | 0.77 | 0.73 | 10.0 | 3.3 |

Cap = at most 2 chunks per video in the top 5. MMR: relevance is the RRF score scaled to 0-1, redundancy is cosine between chunk vectors. Grouped = Qdrant query_points_groups(group_by=video_id), 2 chunks per video, at most 4 videos, keeping videos whose best score >= ratio x the top video's; 'rrf' compares fused scores, 'dense' compares the best chunk's cosine to the query.

## Low-confidence flag (top dense cosine, not the RRF score)

Tested first as a hard refusal; now a soft signal: results are always returned, and `low_confidence` is set when an English question's closest chunk is under the floor. The final 'not covered' decision is made by the answer step and evaluated there (Phase 7). Counts below read 'kept' = not flagged, 'refused' = flagged.

| Index | Floor | Covered still answered | Not-covered refused | Lowest covered | Highest not-covered |
|---|---|---|---|---|---|
| e5 (best single floor) | 0.0000 | 24/24 | 0/4 | 0.790 | 0.879 |
| minilm (best single floor) | 0.4966 | 22/24 | 3/4 | 0.364 | 0.547 |
| e5-en (best single floor) | 0.0000 | 24/24 | 0/4 | 0.794 | 0.877 |
| minilm-en (best single floor) | 0.4966 | 22/24 | 3/4 | 0.364 | 0.547 |
| app (best single floor) | 0.4966 | 22/24 | 3/4 | 0.364 | 0.547 |
| **app, English questions only (shipped as a flag)** | 0.500 | 23/24 | 3/4 | | |

No single floor separates them: covered questions go as low as 0.364 and a not-covered one reaches 0.547. app curve (covered kept / not-covered refused): 0.36: 24/0, 0.44: 23/0, 0.46: 23/1, 0.48: 22/2, 0.5: 21/3, 0.55: 20/4.
Not flagged although not covered: u7; covered but flagged: u6.

| Question | Covered | Language | Top dense cosine |
|---|---|---|---|
| u6 | yes | en | 0.364 |
| p20 | no | en | 0.445 |
| p12 | yes | ur | 0.477 |
| p19 | no | en | 0.478 |
| p21 | no | en | 0.490 |
| p13 | yes | ur | 0.497 |
| p8 | yes | en | 0.518 |
| u7 | no | en | 0.547 |
| p6 | yes | en | 0.553 |
| p1 | yes | en | 0.560 |
| p7 | yes | en | 0.564 |
| p14 | yes | ur | 0.572 |
| p11 | yes | en | 0.577 |
| p10 | yes | en | 0.580 |
| p16 | yes | en | 0.594 |
| u4 | yes | en | 0.609 |
| u1 | yes | en | 0.609 |
| p15 | yes | en | 0.611 |
| u5 | yes | ur | 0.621 |
| u3 | yes | en | 0.642 |
| u2 | yes | en | 0.645 |
| p5 | yes | en | 0.657 |
| p9 | yes | en | 0.683 |
| p18 | yes | en | 0.699 |
| p4 | yes | en | 0.706 |
| p17 | yes | en | 0.733 |
| p2 | yes | en | 0.768 |
| p3 | yes | en | 0.816 |

## Decisions (a change is kept only if the numbers improve)

- (a) English-only dense vectors: not kept. For MiniLM 97% of vectors are identical anyway (128-token limit); the 3% that differ are short-English chunks where the Roman Urdu text is what Roman Urdu questions match (p12 drops from recall@5 1.00 to 0.00). For e5 it is worse on every overall metric.
- (a) English-only BM25: kept, for English questions only (routed by language). Multi-video MRR 0.52 -> 0.74 with hit@3 and recall@5 unchanged; Roman Urdu questions keep the mixed BM25 (recall@5 stays 1.00).
- (b) Cap of 2 per video: not kept (recall@5 0.91 -> 0.80). MMR 0.5: not kept (multi-video recall@5 0.74 -> 0.67).
- (b) MMR 0.7: kept, but its effect is within noise, not an improvement: recall@5 +0.01, MRR +0.01, multi-video recall@5 +0.03, multi-video MRR -0.01, about one moment on 24 questions. It is kept because it is the only diversity step that does not cost recall.
- (c) Grouped: not kept. Every ratio loses recall@5 (0.68-0.77) because it returns only 2.7-4.4 chunks; its slightly higher multi-video MRR (0.75-0.79) comes from returning fewer results, not better ones. With the RRF score the ratio is unusable: Qdrant's fused scores fall off steeply, so 0.80+ keeps about 1.4 videos.
- Not-covered floor: no single value separates covered from not-covered questions, so it is shipped as a soft low_confidence flag (English questions only, 0.50), not a refusal. 'Not covered' is decided by the answer step (Phase 7).
- CamelCase in questions (RecursiveCharacterTextSplitter -> recursive character text splitter): tested on the golden set only (final without it: hit@3 0.96, recall@5 0.92, MRR 0.83); split: hit@3 0.96, recall@5 0.92, MRR 0.84; append: hit@3 0.96, recall@5 0.92, MRR 0.86. Kept 'append' (keep the word, add the split form): it equals or beats every overall metric; 'split' alone lowers p5's MRR because the transcript also has the one-word form AgentExecutor.

## Winner: app/final-camel-append

| Run | Hit@3 | Recall@3 | Precision@3 | Hit@5 | Recall@5 | Precision@5 | MRR | Avg returned |
|---|---|---|---|---|---|---|---|---|
| app/final-camel-append | 0.96 | 0.82 | 0.63 | 1.00 | 0.92 | 0.57 | 0.86 | 10.0 |
| app/final (without CamelCase) | 0.96 | 0.82 | 0.58 | 1.00 | 0.92 | 0.53 | 0.83 | 10.0 |
| app/final-camel-split | 0.96 | 0.82 | 0.61 | 1.00 | 0.92 | 0.57 | 0.84 | 10.0 |
| e5/hybrid (app before Phase 3 tuning) | 0.83 | 0.73 | 0.62 | 0.88 | 0.82 | 0.62 | 0.76 | 10.0 |

| Type | n | Hit@3 | Recall@5 | MRR | Avg returned |
|---|---|---|---|---|---|
| type:explanation | 8 | 1.00 | 1.00 | 1.00 | 10.0 |
| lang:en | 20 | 1.00 | 0.91 | 0.87 | 10.0 |
| type:fact | 5 | 1.00 | 1.00 | 0.90 | 10.0 |
| type:multi-video | 7 | 0.86 | 0.77 | 0.73 | 10.0 |
| lang:ur | 4 | 0.75 | 1.00 | 0.81 | 10.0 |
| type:partial | 1 | 1.00 | 0.75 | 0.50 | 10.0 |
| type:tricky-wording | 3 | 1.00 | 1.00 | 0.83 | 10.0 |

### Worst 3 questions (app/final-camel-append)

- **p11** (multi-video) "How do I get JSON back from an LLM instead of plain text?": recall@5 0.50, MRR 0.33. Cause: Video 5's JSON moment is only 26 s (1:02:32-1:02:58) inside a chunk that is mostly about TypedDict vs Pydantic, so it never ranks; the Video 6 JsonOutputParser chapter is found at rank 3, and Video 3 model-setup chunks take ranks 2 and 4. Top 5: Op6PbJZ5b2Q@121, HdcLE8JuMrA@1795, Op6PbJZ5b2Q@1301, HdcLE8JuMrA@591, SEWS9P4ODmc@2345
- **p15** (multi-video) "How do I make my chatbot remember earlier messages?": recall@5 0.50, MRR 0.50. Cause: the Video 4 chat-history demo matches 'remember earlier messages' most strongly and fills 4 of the top 5; MMR lets one other video in, but it's Video 17 (tool calling), not Video 2's Memory chapter or the Ollama chat-history section. Top 5: 3TGqlQxpuU0@3160, 3TGqlQxpuU0@2509, EzYaFF7ahKw@2676, 3TGqlQxpuU0@4598, 3TGqlQxpuU0@2560
- **u4** (multi-video) "RAG vs fine-tuning, when should I use which?": recall@5 0.67, MRR 1.00. Cause: finds 2 of 3 moments at ranks 1-2 (Video 14's RAG-vs-fine-tuning recap at 58:20 and the roadmap section), but not Video 14's main 11-minute fine-tuning explanation (10:56-22:40), which talks about fine-tuning without the 'RAG vs' contrast the question uses; MMR then spends ranks 3-5 on other videos. Top 5: X0btK9X0Xnk@3500, pSVk-5WemQ0@2246, bL92ALSZ2Cg@480, X0btK9X0Xnk@2150, J5_-l7WIO_w@0

## Held-out set (6 questions, never used for tuning)

Written and committed before tuning (commit 548fb2c). Scored twice: the first run used a wrong label for h1 (it was missing Video 2, 28:34-30:07, a real parallel-chain explanation found in the user's review). The setup was the same frozen one both times; only the label changed.

Both runs used the setup frozen at the time: hard not-covered floor, no CamelCase handling. Since then the floor became a soft flag (no effect on the covered questions, all of which returned results) and CamelCase 'append' was added after the golden-set test. The held-out set is not re-scored for those changes: a third run would turn it into a tuning set. h4 (RecursiveCharacterTextSplitter) is the question CamelCase targets.

### Run 2026-12-14_0100: labels v1 (first run; h1 label later found to miss Video 2 28:34-30:07)

Setup: app/final, not-covered floor 0.50 (hard refusal at the time).

| Covered questions | Hit@3 | Recall@3 | Precision@3 | Hit@5 | Recall@5 | Precision@5 | MRR | Avg returned |
|---|---|---|---|---|---|---|---|---|
| 5 | 0.80 | 0.67 | 0.47 | 0.80 | 0.67 | 0.44 | 0.70 | 10.0 |

| Question | Type | Hit@3 | Recall@5 | MRR | Returned | Top dense cosine |
|---|---|---|---|---|---|---|
| h1 How do I run two chains at the same time and combine their outputs? | multi-video | 1.00 | 0.33 | 1.00 | 10 | 0.687 |
| h2 How can I write if-else logic inside a LangChain chain? | multi-video | 1.00 | 1.00 | 1.00 | 10 | 0.675 |
| h3 Kisi website ka content LangChain mein kaise load karte hain? | explanation | 1.00 | 1.00 | 0.50 | 10 | 0.522 |
| h4 RecursiveCharacterTextSplitter kaise kaam karta hai? | explanation | 0.00 | 0.00 | 0.00 | 10 | 0.529 |
| h5 What does the @tool decorator do? | fact | 1.00 | 1.00 | 1.00 | 10 | 0.597 |
| h6 How do I build a text-to-SQL agent that queries my Postgres database? | not-in-playlist | | | | 0 (refused) | 0.434 |

### Run 2026-12-14_0109: labels v2 (second run: h1 label fixed (Video 2 28:34-30:07 added after user review); same frozen setup)

Setup: app/final, not-covered floor 0.50 (hard refusal at the time).

| Covered questions | Hit@3 | Recall@3 | Precision@3 | Hit@5 | Recall@5 | Precision@5 | MRR | Avg returned |
|---|---|---|---|---|---|---|---|---|
| 5 | 0.80 | 0.70 | 0.53 | 0.80 | 0.70 | 0.48 | 0.70 | 10.0 |

| Question | Type | Hit@3 | Recall@5 | MRR | Returned | Top dense cosine |
|---|---|---|---|---|---|---|
| h1 How do I run two chains at the same time and combine their outputs? | multi-video | 1.00 | 0.50 | 1.00 | 10 | 0.687 |
| h2 How can I write if-else logic inside a LangChain chain? | multi-video | 1.00 | 1.00 | 1.00 | 10 | 0.675 |
| h3 Kisi website ka content LangChain mein kaise load karte hain? | explanation | 1.00 | 1.00 | 0.50 | 10 | 0.522 |
| h4 RecursiveCharacterTextSplitter kaise kaam karta hai? | explanation | 0.00 | 0.00 | 0.00 | 10 | 0.529 |
| h5 What does the @tool decorator do? | fact | 1.00 | 1.00 | 1.00 | 10 | 0.597 |
| h6 How do I build a text-to-SQL agent that queries my Postgres database? | not-in-playlist | | | | 0 (refused) | 0.434 |


## Answer quality (Phase 7)

Answers: openai/gpt-oss-120b on Groq (reasoning effort low), 6 retrieved excerpts per question, citations verified in code. Judge: qwen/qwen3.8-27b on Groq, temperature 0, prompt v3, every verdict cached (re-runs are reproducible). The judge and the answering model are different models from different families.

**Judge change.** The plan was Gemini as judge. Its free tier allows 20 requests per model per day and a full run needs about 110, so the judge moved to Qwen on Groq (separate quota, 1000 requests a day). Gemini stays selectable (JUDGE_PROVIDER=gemini).

**Models on this Groq account.** `llama-3.3-70b-versatile` isn't available on this account (HTTP 404, model_not_found); the only general chat models are openai/gpt-oss-20b, openai/gpt-oss-120b and qwen/qwen3.8-27b. Each has a rolling 24-hour token quota, which is the real limit on long runs. Per-video summaries use gpt-oss-20b; when it hit its quota with 3 videos left (19-21), those were left to finish on the same model the next day rather than moved to gpt-oss-120b, which serves the app's answers. `reasoning_effort` is sent only to gpt-oss models, so the summary model can be swapped for one that doesn't take it.

**Metrics: Ragas-style, own implementation** (no Ragas install). Faithfulness = share of the answer's atomic claims supported by the retrieved excerpts. Answer relevancy = mean cosine (local MiniLM) between the question and 3 questions the judge writes from the answer, multiplied by a focus check (1 / 0.5 / 0 for answers the question / a related one / not at all); the focus check is our addition, because similarity alone scored an answer to the wrong comparison (u5) at 0.82. Correctness = 0.75 x F1 of answer vs reference statements (TP / FP / FN) + 0.25 x cosine(answer, reference).

### Judge validation (10 answers labelled by the user)

The user labelled 10 answers (good, partly wrong and not-covered cases) as supported / partly supported / unsupported, reading only the excerpts the model saw. Judge labels come from faithfulness (all claims supported / some / none) or, for 'not covered' answers, from whether the excerpts answer the question.

| Judge prompt | Agreement | Disagreements |
|---|---|---|
| v1 | 8/10 (80%) | h5 (user: supported, judge: partly supported), u6 (user: partly supported, judge: supported) |
| v2 | 8/10 (80%) | h5 (user: supported, judge: partly supported), h6 (user: supported, judge: partly supported) |
| v3 | 8/10 (80%) | h5 (user: supported, judge: partly supported), u6 (user: partly supported, judge: supported) |

Split by check: faithfulness agrees on 6/7 answered questions in every version; the refusal check (u6, u7, h6) agrees on 2/3 in every version, but on a different item each time.

- v1 -> v2: faithfulness counts paraphrases and direct consequences as supported (only added facts or contradictions are unsupported); the refusal check gained 'partly' for excerpts that mention the topic in passing (fixes u6); relevancy gained the focus check (u5: 0.82 -> 0.41).
- v2 -> v3: 'partly' narrowed to mentions of the specific thing asked, because v2 also counted a related term (a SQL chain, for h6). That fixed h6 and flipped u6 back.
- Stopped there: further rewording would only fit these 3 labels. The refusal check is unreliable at the 'passing mention' boundary, so it feeds no reported score: not-covered and partial results below come from code (did the system say 'not covered'?) plus the behaviour check.
- h5 stays a disagreement: the judge flags claims the excerpts don't state (the decorator exposes a description; the LLM calls invoke; the LLM invokes tools 'automatically' though Video 17 says binding is needed). That is stricter than the user's reading, not a prompt bug.
- The judge flagged the same claims the user did on p5 (the executor sends the query to the agent, not the tools), u4 ('change behavior more fundamentally') and p12 (general Pydantic knowledge filling a retrieval gap).
- Caveat: all three versions are measured on the same 10 answers that motivated the changes.

### Counted in code (no judge)

| Metric | Value |
|---|---|
| Timestamp validity (cited timestamps that resolve to a retrieved excerpt) | 100% (64/64) |
| Citations on an expected moment (covered questions) | 87% (52/60) |
| Not-covered rate (not-in-playlist questions answered 'not covered') | 100% (5/5) |
| False refusals (covered questions answered 'not covered', partial excluded) | 0% (0/28) |

### Not-covered and partial questions (scored on behaviour, not faithfulness)

| Question | Type | Expected | Result | Low-confidence flag |
|---|---|---|---|---|
| u6 What is computer vision? | partial | point to the passing mentions | pass: The answer correctly states the playlist doesn't explain the concept and points to the specific mention, adhering to the required behavior without providing a textbook definition. (citations on a mention: 1) | yes |
| u7 How do I deploy a LangChain app to AWS Lambda? | not-in-playlist | say not covered | pass: system answered 'not covered' | no |
| p19 How do I trace and debug my chains with LangSmith? | not-in-playlist | say not covered | pass: system answered 'not covered' | yes |
| p20 How do I build a GraphRAG system with a knowledge graph in Neo4j? | not-in-playlist | say not covered | pass: system answered 'not covered' | yes |
| p21 How do I serve my chain as an API with FastAPI and stream the tokens? | not-in-playlist | say not covered | pass: system answered 'not covered' | yes |
| h6 How do I build a text-to-SQL agent that queries my Postgres database? | not-in-playlist | say not covered | pass: system answered 'not covered' | yes |

**u6 fix (passing mentions).** A first attempt changed the main answer prompt to point to passing mentions; it also turned u4 and p12 (covered) into mention-only replies and made h6 (not covered) cite a 'SQL databases' chain as a mention of a text-to-SQL agent. The shipped fix keeps the answer prompt unchanged and adds a separate step that runs only after the model says NOT_COVERED: it proposes the question's subject and the excerpts that name it, and code keeps a mention only if that excerpt literally contains the subject phrase; the reply ('The playlist doesn't explain this, but it's mentioned at ...') is written by code. Re-run on all 34 questions: u6 passes, the 5 not-covered questions are still refused, and no covered question is refused.

### Judge metrics (28 answered covered questions)

| Group | n | Faithfulness | Answer relevancy | Correctness |
|---|---|---|---|---|
| all | 28 | 0.94 | 0.71 | 0.68 |
| golden | 23 | 0.95 | 0.72 | 0.67 |
| held-out | 5 | 0.91 | 0.64 | 0.70 |
| type: fact | 6 | 0.90 | 0.78 | 0.58 |
| type: explanation | 10 | 0.92 | 0.68 | 0.75 |
| type: tricky-wording | 3 | 1.00 | 0.84 | 0.65 |
| type: multi-video | 9 | 0.98 | 0.65 | 0.66 |
| language: English | 22 | 0.96 | 0.73 | 0.69 |
| language: Roman Urdu | 6 | 0.86 | 0.64 | 0.62 |

Fully faithful answers (every claim supported): 24/28.

### Weakest answers

- **p12** "TypedDict aur Pydantic mein kya farq hai, kab kaunsa use karein?": faithfulness 0.17, relevancy 0.65, correctness 0.74. Cause: retrieval missed the 1:02:58 moment where the teacher says when to use which, so the answer filled the gap with general Pydantic knowledge (user review agrees: partly supported).
- **h5** "What does the @tool decorator do?": faithfulness 0.56, relevancy 0.71, correctness 0.58. Cause: judge stricter than the user (who labelled it supported): it flags 'exposes the description', 'the LLM calls invoke' and 'automatically' as not stated in the excerpts.
- **u4** "RAG vs fine-tuning, when should I use which?": faithfulness 0.78, relevancy 0.59, correctness 0.65. Cause: adds a recommendation no excerpt makes ('choose fine-tuning when you need to change behavior more fundamentally / modify internal weights'), confirmed by the user.
- **u5** "structured output aur output parser mein kya farq hai?": faithfulness 1.00, relevancy 0.41, correctness 0.47. Cause: faithful but answers the wrong question: compares output parsers with StructuredOutputParser instead of with_structured_output vs output parsers (user review); the focus check catches it.

### Known retrieval issues (left as is, not tuned further)

- **p12** (TypedDict vs Pydantic, Roman Urdu): retrieval misses the 1:02:58 moment where the teacher says when to use which, so the answer falls back on general Pydantic knowledge (faithfulness drops).
- **u5** (structured output vs output parser, Roman Urdu): 'structured output' retrieves StructuredOutputParser material instead of with_structured_output, so the answer compares the wrong pair (relevancy drops).
Both are Roman Urdu questions, the known weak spot. Fixing them means retrieval changes, which would need a new round of golden-set tuning and a fresh held-out set.
