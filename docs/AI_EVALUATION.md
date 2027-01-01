# Local evaluation · 31 December 2026

The opt-in test in backend/tests/test_chat.py uses the isolated sieve_test database, new accounts, real file upload, extraction, administrator approval, chunking, MiniLM, pgvector hybrid search and Qwen2.5 1.5B via local Ollama. See [hardware and model](LLM_SETUP.md). The four base TXT files cover employee leave, university library, organization policies and exam rules. A fifth document introduces a conflicting loan limit. This is a small controlled test, not a general accuracy estimate.

## Ten primary questions

The automated check looks for the expected phrase or the insufficient-evidence outcome. Rank is the labeled document's position among up to ten authorized candidates. Durations are measured in milliseconds. A dash indicates no expected source or no model call.

|Question|Rank|Result|Retrieval|Generation|First token|
|---|---:|---|---:|---:|---:|
|How much vacation do employees receive?|1|Employees receive twenty days of paid annual leave. [S1]|20179|2896|1456|
|How early should employees apply for leave?|1|Citation validation failed|223|3058|1531|
|Can employees work from home?|1|Employees may work remotely for two days each week with prior manager approval. [S1]|149|3597|1688|
|How many books can undergraduate students borrow?|1|Undergraduate students may borrow five books. [S1]|291|3234|1699|
|When should library books be returned?|1|Books must be returned within fourteen days. [S1]|100|2680|1309|
|What account protection requirement is mentioned?|1|Multi-factor authentication is required for organizational accounts. [S1]|232|2660|1044|
|What identification is required during examinations?|1|Students must bring their university identification card to examinations. [S1]|257|2926|1367|
|What is the company's annual salary increment?|–|Insufficient evidence|97|–|–|
|What is the university's hostel fee?|–|Insufficient evidence|133|2404|1686|
|What time should students arrive before an examination?|1|Students must arrive thirty minutes before the examination. [S1]|132|3008|1547|

- Recall@10 and rank-one retrieval were both 8/8 on answerable questions. Seven of eight expected facts appeared. The remaining answer failed validation and was withheld. Both negative controls were handled correctly. Total primary matches were 9/10.
- All seven published references resolved to their labeled document and matched the source text. Manual review found no unsupported facts in those seven published answers. This excludes abstentions and secondary cases.
- Mean retrieval 2179 ms including a cold start of 20179 ms. Subsequent retrieval averaged 179 ms. Mean generation 2940 ms and time to first provider token 1481 ms over nine inference calls. Mean total request 5285 ms across all ten. Provider first token precedes publication. No isolated peak RAM measurement was taken.

## Additional checks and failures

The paraphrase about taking books out, the pronoun follow-up asking when to return them and the document-scoped borrowing question produced the expected facts. The follow-up included two prior questions.

Manual review found two substantive errors. A combined library and exam-ID question was labeled conflicting and cited library and organizational training text. The exam fact was missing. The automated library-only substring check was insufficient for this case. In a separate scoped conflict between five and ten books, the answer gave ten without identifying disagreement. A valid quotation alone cannot resolve these errors. Treat comparisons, multi-part responses and conflict labels as requiring review.

The browser workflow exercised real upload, approval, embedding, scoped generation, citation navigation, response inspection, feedback, page reload, cancellation and renaming. Regression tests covered deactivation and historical export suppression. A fresh application process successfully read the saved browser answer and revalidated its evidence after the isolated server stopped. Dedicated real-model trials for rejected, missing and superseded sources, every browser failure path, and a full browser sign-in after a server restart were not performed.
