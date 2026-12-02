# Semantic retrieval experiment

10 synthetic Python modules with paraphrased questions.

A small demo fixture, not a held-out real-world benchmark or proof of general accuracy.

All strategies use the same bounded source chunks and labelled file targets. The two semantic strategies share the same OpenAI code vectors. Metrics are calculated over the first five distinct retrieved files. No chat model generates the answers or scores.

| Retrieval | Embedding | Hit@1 | Hit@3 | MRR@5 |
|---|---|---:|---:|---:|
| lexical | local-hash-v1 | 0.10 | 0.20 | 0.13 |
| semantic | openai:text-embedding-3-small:512:v1 | 0.80 | 0.90 | 0.85 |
| hybrid | openai:text-embedding-3-small:512:v1 | 0.70 | 0.90 | 0.80 |

Semantic-only is the default for trained embeddings based on this paraphrase fixture. Hybrid retrieval remains configurable for identifier-heavy queries; it needs broader real-repository evaluation. Similarity is a ranking signal, not a probability that a result is correct.

Reproduce: `python -m eval.run_retrieval_eval` with OPENAI_API_KEY configured. Detailed per-question results are stored in the ignored data/retrieval-eval directory.
