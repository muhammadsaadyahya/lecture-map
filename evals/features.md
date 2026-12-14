# Feature evals (Phase 7)

Run 2026-12-14 14:30. Judge: qwen/qwen3.8-27b on Groq, temperature 0, every verdict cached. Lessons are built by openai/gpt-oss-120b and summaries by openai/gpt-oss-20b, so the judge is a different model family from both. Scores: yes = 1, partly = 0.5, no = 0.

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

## Per-video summaries (21 videos)

| Video | Points | Timestamps valid | Chapters touched | Supported by transcript |
|---|---|---|---|---|
| Intro 1 GenAI Roadmap for Beginners | 8 | 8/8 | 6/12 | 0.688 |
| Intro 2 Generative AI using LangChain | 5 | 5/5 | 4/6 | 0.6 |
| Video 1 Introduction to LangChain | 8 | 8/8 | 3/7 | 0.875 |
| Video 2 LangChain Components | 7 | 7/7 | 7/9 | 0.857 |
| Video 3 LangChain Models | 8 | 8/8 | 5/9 | 0.938 |
| Video 4 Prompts in LangChain | 7 | 7/7 | 5/9 | 0.429 |
| Video 5 Structured Output in LangChain | 8 | 8/8 | 6/12 | 1.0 |
| Video 6 Output Parsers in LangChain | 7 | 7/7 | 5/7 | 0.857 |
| Video 7 Chains in LangChain | 8 | 8/8 | 3/6 | 0.75 |
| Video 8 What are Runnables in LangChain | 7 | 7/7 | 4/8 | 0.643 |
| Video 9 Langchain Runnables - Part 2 | 8 | 8/8 | 6/9 | 0.812 |
| Video 10 Document Loaders in LangChain | 7 | 7/7 | 6/15 | 0.929 |
| Video 11 Text Splitters in LangChain | 8 | 8/8 | 4/6 | 0.75 |
| Video 12 Vector Stores in LangChain | 8 | 8/8 | 3/6 | 0.625 |
| Video 13 Retrievers in LangChain | 8 | 8/8 | 6/10 | 0.938 |
| Video 14 Retrieval Augmented Generation | 8 | 8/8 | 0/0 | 0.688 |
| Video 15 YouTube Chatbot using LangChain | 8 | 8/8 | 3/6 | 0.688 |
| Video 16 Tools in LangChain | 8 | 8/8 | 3/7 | 0.875 |
| Video 17 Tool Calling in LangChain | 8 | 8/8 | 4/7 | 0.812 |
| Video 18 Building end-to-end AI Agent in LangChain | 8 | 8/8 | 4/12 | 0.875 |
| Bonus Ollama Masterclass 2026: Run Powerful Local LLMs with Ollama (3-Hour Full Course) | 8 | 8/8 | 8/28 | 0.75 |

Mean supported: 0.78 over 21 videos.

All 21 video summaries are scored. Mean 0.78; the first 5 (the original test set) scored 0.80. Weakest: Video 4 (0.43), Intro 2 (0.60), Video 12 (0.63) and Video 8 (0.64). The judge sees 160 words from the cited time, so a point whose content comes a little later is marked partly or no; in Video 4 three points are simply not said at their time (dynamic prompts, automatic validation, the three message types). Known issue, not fixed.

## Topic summaries (3 topics)

Built only by restating cited moments: the verified per-video summary points inside each topic-map span, plus the span's transcript excerpt. Each sentence cites one moment. Code drops a sentence whose citation isn't one of the sources, or when fewer than half of its content words are found at the cited moment.

| Topic | Sentences kept | Dropped by code | Supported by transcript | Before (free-written) |
|---|---|---|---|---|
| retrievers | 6 | 0 of 6 | 0.917 | 0.4 |
| output parsers | 6 | 0 of 6 | 0.75 | 0.583 |
| tool calling | 6 | 0 of 6 | 1.0 | 0.667 |

Mean supported: 0.89 now, 0.55 before.

Before: the model wrote each topic summary freely from excerpts (run features_2026-12-14_1416, mean 0.55); the judge's reasons showed generalisations and glue the excerpts don't make. After: sentences may only restate one cited moment, and code checks each one against that moment. Mean 0.89, above the 0.8 bar, so the feature stays. No sentence was dropped by code in this run, so the gain comes from the sources and the prompt, and the check is a safety net. The two weaker verdicts on output parsers are the same moment the video 6 summary is marked down for (the list of four parsers comes just after the judge's 160-word window), and Pydantic 'validates' is said in the recap rather than at the cited time.

Points not fully supported:

- Intro 1, point 2: partly, Transcript mentions solving the problem and reducing cost, but does not explicitly state 'shrinking to just a few agents'.
- Intro 1, point 3: no, Transcript discusses content creation (blogs, video), not education or personal tutoring.
- Intro 1, point 4: partly, Transcript discusses internet solving real-world problems vs crypto, but does not explicitly mention generative AI or personalized education in this specific segment.
- Intro 1, point 7: partly, Transcript says 'BIRD' (likely a transcription error for BERT), but the point repeats this error; however, the core instruction to know architectures is supported. Wait, 'BIRD' is not a standard transformer. The transcript says 'BIRD'. The point says 'BIRD'. It is supported by the transcript text provided, even if the transcript is wrong. Let's look closer. 'You should know the architecture of BIRD'. Yes, it is in the transcript.
- Intro 2, point 3: partly, Transcript mentions prompt engineering, RAG (transcribed as R&D), agents, and LLM Ops, but 'holistic view' is an interpretation not explicitly stated.
- Intro 2, point 4: no, Transcript at 11:56 discusses version currency (LangChain 0.3) and up-to-date info, not conceptual clarity or behind-the-scenes workings.
- Intro 2, point 5: partly, Transcript confirms 17 videos and 2 per week, but does not mention covering '80% of the most useful features'.
- Video 1, point 4: partly, Transcript explains semantic search by meaning but does not mention embedding vectors in this segment.
- Video 1, point 6: partly, Transcript mentions document storage and implies other components but does not list all five specific components here.
- Video 2, point 6: partly, Transcript introduces Memory and mentions 'most frequently used' type but does not explicitly name 'Conversation Buffer Memory' or detail its mechanism in this snippet.
- Video 2, point 7: partly, Transcript introduces Agents and mentions LLM capabilities (NLU/generation) but does not explicitly state they combine reasoning with tool access to perform actions beyond chat in this specific snippet.
- Video 3, point 8: partly, Transcript describes generating embeddings for documents and questions to find related documents, but does not explicitly mention 'cosine similarity' or 'selecting the highest score' in this specific segment.
- Video 4, point 1: partly, Transcript confirms 0 is deterministic but cuts off before confirming high values (e.g., 1.5) are creative.
- Video 4, point 3: no, Transcript discusses static prompts and their risks but does not mention dynamic prompts, templates, or dropdowns.
- Video 4, point 4: no, Transcript questions why not use f-strings and implies they work, but does not claim templates provide automatic validation to prevent errors.
- Video 4, point 5: partly, Transcript introduces chains and reusability but does not explicitly state combining template and model to invoke once instead of twice.
- Video 4, point 7: no, Transcript mentions LangChain has classes for messages but does not list the specific types (System, Human, AI).
- Video 6, point 2: no, Transcript at 4:55 repeats the definition from point 1 and does not list the four specific parsers.
- Video 7, point 4: partly, Pipe operator is confirmed, but 'LCL' acronym is cut off/not fully stated in snippet.
- Video 7, point 5: no, Transcript discusses output and simplicity, not get_graph().print_ascii().
- Video 7, point 8: partly, Mentions conditional chains and an app, but 'sentiment' is not in the snippet.
- Video 8, point 1: no, Transcript discusses history and demand for LLM apps, not runnables as building blocks for chains.
- Video 8, point 3: partly, Transcript lists components but does not explicitly state they connect via 'runnables' to assemble apps.
- Video 8, point 5: no, Transcript mentions RetrievalQA chain but does not cite specific line counts (36 to 32).
- Video 9, point 1: partly, Transcript defines primitives as connectors for task-specific runnables but does not explicitly list sequential, parallel, or conditional modes in this segment.
- Video 9, point 5: partly, Transcript describes parallel execution with same input but does not explicitly mention the output being a dictionary in this segment.
- Video 9, point 8: partly, Transcript introduces LCEL and notes RunnableSequence is ubiquitous, but does not explicitly describe the 'pipe syntax' or 'replacing explicit instantiation' in this snippet.
- Video 10, point 3: partly, Transcript confirms loading from any source but does not explicitly mention a 'common interface'.
- Video 11, point 4: no, Transcript discusses search quality and summarization drift, not memory usage or parallelization.
- Video 11, point 5: partly, Transcript mentions the parameter exists but does not explain its function (preserving context) in this segment.
- Video 11, point 8: partly, Transcript identifies the problem (topic shift) and implies the need for semantic splitting, but does not explicitly describe the mechanism (using embeddings to detect shifts) in this segment.
- Video 12, point 2: no, Transcript at 2:39 discusses data sources and system architecture (DB, backend, frontend), not the recommender system or specific movie examples like Iron Man/Spiderman.
- Video 12, point 3: partly, Transcript introduces keyword matching as a simple solution but does not explicitly state the flaw (that similar keywords don't imply true similarity) in this segment.
- Video 12, point 4: no, Transcript at 10:10 discusses the challenge of comparing text plots and the need for a similarity score, but does not define embeddings or explain the neural network mechanism.
- Video 12, point 7: partly, Transcript mentions indexing as a feature and compares it to RDBMS, but does not explicitly detail 'clusters or centroids' or the specific reduction from millions to thousands in this segment.
- Video 13, point 8: partly, Transcript mentions using a 'multi' (query) search and building a vector store, but does not explicitly show the `MultiQueryRewriter` or `from_llm` code syntax.
- Video 14, point 2: partly, Transcript mentions four components but does not list them or map to specific functions.
- Video 14, point 4: no, Transcript discusses hallucination but does not state fine-tuning solves these issues.
- Video 14, point 6: partly, Transcript mentions RAG as enhanced in-context learning but does not list the four specific steps.
- Video 14, point 7: partly, Transcript mentions generating embeddings for chunks but does not explicitly define them as dense vectors for semantic search.
- Video 15, point 2: partly, Transcript mentions chatting and understanding content, but does not explicitly list 'summarize' or 'clarify doubts' as specific features.
- Video 15, point 4: no, Transcript only mentions fetching the transcript and that it can be done in many ways; it does not mention YouTube API or LangChain bugs.
- Video 15, point 6: partly, Transcript mentions converting chunks to vectors and storing in vector store, but does not specify 'OpenAI embeddings' or 'generating an ID for each vector'.
- Video 15, point 7: partly, Transcript mentions creating a retriever and searching for closest vectors, but does not specify the number 'four'.
- Video 16, point 6: partly, Transcript only mentions DuckDuckGo Search; other specific tools (Wikipedia Summarizer, Python REPL, etc.) are not in this snippet.
- Video 16, point 8: partly, Transcript mentions importing the tool decorator but does not detail the steps of defining functions, docstrings, or type hints in this snippet.
- Video 17, point 2: no, Transcript only introduces the intent to create a tool; it does not mention decorators, specific parameters, or output types.
- Video 17, point 4: partly, Transcript shows LLM suggesting tool/args, but does not explicitly state that LangChain/programmer handles execution in this segment.
- Video 18, point 3: partly, Transcript mentions using a single tool for internet search but does not explicitly name 'DuckDuckGo Search'.
- Video 18, point 8: partly, Transcript mentions WeatherStack API and custom tool, but does not explicitly mention the '@Tool' decorator syntax.
- Bonus, point 1: no, Transcript discusses video scope and open source landscape, not specific interaction methods like CLI/REST/LangChain.
- Bonus, point 3: partly, Transcript confirms local use and no payment, but does not mention 'one-click' installation.
- Bonus, point 6: partly, Transcript covers installing/importing the library but cuts off before detailing the 'generate' method or passing prompts.
- retrievers, point 5: partly, Transcript mentions categorization by search strategy exists but does not name MMR or Multi Query in this segment.
- output parsers, point 2: no, Transcript at 4:55 repeats the definition from point 1 and does not list the four specific parsers.
- output parsers, point 6: partly, Transcript summarizes the parsers but does not explicitly state Pydantic validates the JSON in this specific segment; it only mentions using it for structured output.
