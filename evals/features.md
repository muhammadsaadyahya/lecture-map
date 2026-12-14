# Feature evals (Phase 7)

Run 2026-12-14 14:16. Judge: qwen/qwen3.8-27b on Groq, temperature 0, every verdict cached. Lessons are built by openai/gpt-oss-120b and summaries by openai/gpt-oss-20b, so the judge is a different model family from both. Scores: yes = 1, partly = 0.5, no = 0.

## Lesson builder (10 topics)

| Topic | Clips | Minutes | Fixed by verifier | Overlaps | On topic | Order basics to advanced |
|---|---|---|---|---|---|---|
| retrievers | 4 | 21.3 | 0 fixed, 0 dropped, 0 added | 0 | 1.0 | yes |
| text splitters | 4 | 10.6 | 1 fixed, 0 dropped, 0 added | 0 | 1.0 | yes |
| output parsers | 4 | 18.2 | 2 fixed, 0 dropped, 0 added | 0 | 0.875 | yes |
| how RAG works | 4 | 10.9 | 0 fixed, 0 dropped, 0 added | 0 | 0.875 | partly |
| vector stores | 5 | 13.2 | 1 fixed, 0 dropped, 0 added | 0 | 0.9 | partly |
| prompt templates | 4 | 19.5 | 1 fixed, 0 dropped, 0 added | 0 | 0.75 | yes |
| runnables | 5 | 31.6 | 0 fixed, 0 dropped, 0 added | 0 | 0.9 | yes |
| tool calling | 4 | 12.3 | 1 fixed, 0 dropped, 0 added | 0 | 0.875 | yes |
| structured output | 5 | 27.9 | 4 fixed, 0 dropped, 0 added | 0 | 1.0 | partly |
| chat history | 5 | 18.6 | 1 fixed, 0 dropped, 0 added | 0 | 0.9 | yes |

- Lessons with 4-6 clips: 10/10; overlapping clips: 0.
- Clips on topic (judge, mean): 0.91.
- Order judged basics to advanced: 7/10 yes, 3 partly, 0 no.
- Clip times proposed by the model that the verifier had to replace: 11 of 44.

Clips not fully on topic:

- output parsers, clip 4 "Custom Parser Demo" (Video 8 1:04:47): partly, Focuses on Runnable chains, only briefly mentions custom parsers
- how RAG works, clip 2 "RAG Conceptual Overview" (Video 14 0:51): partly, Introductory overview and motivation for RAG, but lacks specific technical details in this segment.
- vector stores, clip 3 "Saving Vectors with Metadata" (Video 14 46:42): partly, Focuses on embedding generation rather than the store itself
- prompt templates, clip 3 "Sequential Chain Usage" (Video 7 13:12): partly, Focuses on chains and parsers, using templates as a component but not teaching template syntax.
- prompt templates, clip 4 "Structured Output Parser" (Video 6 10:38): partly, Mentions using prompt templates for dynamic prompts but focuses on structured output flow.
- runnables, clip 5 "RunnablePassthrough Primitive" (Video 9 20:50): partly, Focuses on parallel execution rather than the specific passthrough primitive
- tool calling, clip 4 "API Tool Calling Details" (Bonus 1:32:46): partly, Focuses on defining tool schemas rather than the calling mechanism
- chat history, clip 1 "LLM Memory Limits" (Video 3 11:32): partly, Defines chat models and their input/output structure, providing necessary context but not directly teaching history management.

**Known issue: lesson order** (noted, not fixed yet). Where the judge said the order is only partly basics to advanced:

- **how RAG works:** Clips 1 and 2 are both introductions to RAG, and the architecture overview (Video 14, 55:00) comes last, although it's the big picture that the component breakdown in clip 3 builds on.
- **vector stores:** Clip 3 (Video 14, 46:42, saving vectors with metadata) is an implementation detail placed between 'why store vectors' and 'creating a retriever'; it belongs after the retriever clip.
- **structured output:** The last clip (Video 6, 1:11) is the recap at the start of the next video, which reintroduces structured output from scratch; as intro-level material it belongs near the start, not after the StructuredOutputParser clip.

## Per-video summaries (5 videos)

| Video | Points | Timestamps valid | Chapters touched | Supported by transcript |
|---|---|---|---|---|
| Video 2 LangChain Components | 7 | 7/7 | 7/9 | 0.857 |
| Video 6 Output Parsers in LangChain | 7 | 7/7 | 5/7 | 0.857 |
| Video 8 What are Runnables in LangChain | 7 | 7/7 | 4/8 | 0.643 |
| Video 13 Retrievers in LangChain | 8 | 8/8 | 6/10 | 0.938 |
| Video 15 YouTube Chatbot using LangChain | 8 | 8/8 | 3/6 | 0.688 |

## Topic summaries (3 topics)

| Topic | Points | Bullets dropped (no verified time) | Supported by transcript |
|---|---|---|---|
| retrievers | 5 | 0 | 0.4 |
| output parsers | 6 | 0 | 0.583 |
| tool calling | 6 | 0 | 0.667 |

Known issue (noted, not fixed yet): topic summaries are the least faithful feature. A first run scored 0.25-0.6 partly because of a bug: each source was labelled with its whole topic-map span (often several minutes) while the model only saw an excerpt from the span's strongest minute, so citations could land minutes away from their content. Sources now carry the excerpt's own time range, and the judge's reasons now refer to the right moments. The remaining gap is the model adding claims the excerpts don't make, mostly generalisations and glue between points ('improves retrieval quality', 'validates against a Pydantic model' cited to a recap). A likely fix is one bullet per excerpt with stricter wording.

Points not fully supported:

- Video 2, point 6: partly, Transcript introduces Memory and mentions 'most frequently used' type but does not explicitly name 'Conversation Buffer Memory' or detail its mechanism in this snippet.
- Video 2, point 7: partly, Transcript introduces Agents and mentions LLM capabilities (NLU/generation) but does not explicitly state they combine reasoning with tool access to perform actions beyond chat in this specific snippet.
- Video 6, point 2: no, Transcript at 4:55 repeats the definition from point 1 and does not list the four specific parsers.
- Video 8, point 1: no, Transcript discusses history and demand for LLM apps, not runnables as building blocks for chains.
- Video 8, point 3: partly, Transcript lists components but does not explicitly state they connect via 'runnables' to assemble apps.
- Video 8, point 5: no, Transcript mentions RetrievalQA chain but does not cite specific line counts (36 to 32).
- Video 13, point 8: partly, Transcript mentions using a 'multi' (query) search and building a vector store, but does not explicitly show the `MultiQueryRewriter` or `from_llm` code syntax.
- Video 15, point 2: partly, Transcript mentions chatting and understanding content, but does not explicitly list 'summarize' or 'clarify doubts' as specific features.
- Video 15, point 4: no, Transcript only mentions fetching the transcript and that it can be done in many ways; it does not mention YouTube API or LangChain bugs.
- Video 15, point 6: partly, Transcript mentions converting chunks to vectors and storing in vector store, but does not specify 'OpenAI embeddings' or 'generating an ID for each vector'.
- Video 15, point 7: partly, Transcript mentions creating a retriever and searching for closest vectors, but does not specify the number 'four'.
- retrievers, point 1: partly, Transcript confirms retrievers are Runnables but does not explicitly state they can be used independently or provide flexibility in building RAG systems.
- retrievers, point 2: no, Transcript only mentions using a multi-query retriever for comparison; it does not explain the mechanism of generating variants or the improvement in quality.
- retrievers, point 3: no, Transcript lists other retrievers and directs to a link, but does not state they address specific challenges like poor performance or enhance relevance.
- retrievers, point 4: partly, Transcript covers indexing, creating retriever, and sending query, but does not explicitly describe merging into a prompt or generating the final response.
- output parsers, point 2: partly, Transcript shows parsing to JSON/dict but does not explicitly state it lacks schema enforcement (that is implied by the next point's contrast).
- output parsers, point 3: partly, Transcript summarizes parsers but cuts off before explicitly stating the structured parser lacks validation; it only mentions the JSON parser's problem.
- output parsers, point 4: no, Transcript is a general summary of the first two parsers and does not mention Pydantic validation or schema enforcement.
- output parsers, point 5: partly, Transcript shows a chain with a parser, but does not explicitly list sequential/parallel/conditional types or the specific purpose of controlling format for downstream components.
- tool calling, point 2: partly, Transcript confirms name, description, and arguments, but does not mention 'types' or the system's role in execution.
- tool calling, point 3: partly, Transcript covers custom tools and toolkit creation, but does not mention built-in tools (Google/Wikipedia) or iteration/access details.
- tool calling, point 4: partly, Transcript explains JSON mode vs function calling, but does not explicitly state OpenAI's recommendation or that some models support neither.
- tool calling, point 6: partly, Transcript implies chat method is used for tools, but the specific claim that 'generate method does not support tool calling' is not explicitly stated in the snippet.
