# 06 · Retrieval-augmented explanations

The LLM only **voices** reasons the model already computed; it never decides why. Its output is a
list of claims, each tied to evidence, and a deterministic checker rejects any claim it can't verify.

## Corpus and index

The plan below was for an API serving the full model. Since ADR-0019 the API serves the demo slice
and the corpus is its review export (see "What runs today"); ADR-0010 records why the full-corpus
stage was dropped and how the graph was measured at scale instead.

1. **Sample:** per game, up to R = 20 English reviews from the train period (so evaluation never
   quotes the future), preferring longer reviews; record the sampling seed.
2. **Chunk:** one short review = one chunk; longer ones are split into ~100-word windows with 20 words
   of overlap. Each chunk keeps `chunk_id`, `review_id`, `game_id`, `hours`, `date`.
3. **BM25** (04_ALGORITHMS §A8) over chunks.
4. **Dense:** a small open sentence-embedding model (choice in ADR-0010), L2-normalised vectors in the
   hand-written **HNSW** index (§A9). Embedding runs once offline; vectors are versioned with DVC.

## What runs today

`src/whyfinder/rag/` holds the whole path, hand-written: the tokenizer and chunker (`text.py`), BM25
with the Lucene IDF (`bm25.py`), LSA vectors from a randomized SVD (`lsa.py`, ADR-0010), the HNSW graph
(`hnsw.py`), RRF (`fuse.py`), the review index (`reviews.py`), claims, their schema and the checker
(`claims.py`), generation with its cache, retry and fallback (`generate.py`) and the faithfulness
report (`evaluate.py`). `serve/grounding.py` gathers the facts for one pick.

The corpus is the demo's review export: 6,000 quotes of at most 25 words from the train period
(`whyfinder export reviews`), indexed when the API starts. Aspects are the tags a pick shares with
its top-attributed game, then the review words both games' players use; each is searched within the
pick's reviews, and a quote counts only if BM25 matches it.

Generation runs when a model is configured (`WHYFINDER_LLM_MODEL` for `whyfinder serve run`, the
llm workflow for the evaluation); otherwise the template sentences are served, through the same
checker. The model writes one or two sentences, each using one numbered fact; the per-prompt schema
pins each sentence to its fact (the title, trademark signs optional, the listed percentage or none,
the quote verbatim, a closing full stop) and Ollama enforces it while decoding; code attaches the
evidence. A judge model labels every served sentence for entailment, with the template sentences
as its control (`rag/judge.py`). Measured on 60 picks with five models (ADR-0009,
`results/validation/rag-eval-*.json`), every model keeps at least 93% of its claims on the first
try and copying is nearly gone, but the judge finds 8% to 20% of model sentences contradicted
against 4% of the template's. The default, llama3.1:8b, is as often entailed as the template when
it speaks and falls back on 30% of picks for length, so generation stays opt-in. Still to come:
grades for the 150 retrieval queries (the sheet and guide are in `docs/labelling/`).

## The ask box (ADR-0023, FR-24)

Retrieval for a question, not for a pick. Every game of the served catalogue is a document (title
and tags twice, genres, studios, short description; hyphens joined, so "co-op" is "coop"). The API
fuses BM25 and LSA rankings by RRF, and so does the browser twin: the LSA space (64 dimensions) is
learnt when the catalogue is exported and shipped with it, quantised to int8 (`ask.json`, `ask.bin`),
so both embed a question in the same space. With games in your sky, the retrieved games are
re-ranked by RRF against the model's ranking by score; with an empty sky, against popularity. Each pick gets one
sentence from its evidence: the words it matched and where, and the whole-percent share of its
score each of your games gave. An OpenAI-compatible model may reword the drafts
(`WHYFINDER_ASK_LLM_URL`, `_KEY`, `_MODEL`); a reworded sentence stands only if it names its game,
names no other catalogue game than those behind it, states only its own percentages, quotes only
matched words and stays within 60 words. Code: `rag/games.py`, `rag/answer.py`,
`web/src/engine/ask.ts`.

## One explanation, step by step

1. **Inputs:** the pick, its top-5 attributions (E1), the counterfactual set (E2), up to 2 graph paths
   (E3), the variety flag (E4).
2. **Aspects:** tags shared by the pick and its top-attributed games, plus key phrases mined from those
   games' reviews (noun phrases with high PMI against the corpus).
3. **Retrieval:** one query per aspect against the pick's chunks only (metadata filter); BM25 and dense
   rankings fused by RRF (k = 60); keep the top 5 chunks overall.
4. **Generation:** temperature 0, JSON output validated against `claim.schema.json`, at most 3 claims
   and 60 words (a model writes at most 2). Default model: llama3.1:8b through **Ollama** (ADR-0009).
   The model name and digest go in every run's metadata.
5. **Checker** (FR-17), deterministic:
   - attribution claims cite a game in the top 5, and any percentage matches its share within 1 point;
   - quotes are verbatim spans (≤ 25 words) of a retrieved chunk;
   - no game is named outside {pick, history, retrieved chunks};
   - counterfactual claims match E2 exactly.
6. **On failure:** regenerate once with the checker's message, then fall back to a template sentence built
   straight from E1–E4 (faithful by construction). Every failure is logged with its reason.

## Claim schema (abridged)

```json
{
  "claims": [
    {"text": "Dead Cells is the biggest driver of this pick (42%).",
     "evidence": [{"type": "attribution", "game_id": "588650", "share": 0.42}]},
    {"text": "Players single out its tight, fast combat.",
     "evidence": [{"type": "review", "chunk_id": "c_8812_0", "quote": "tight, fast combat"}]}
  ]
}
```

## Natural-language queries (FR-18)

"like Hades but co-op, under $20" → anchors (titles matched with BM25 over the catalogue plus a fuzzy
title match; top hit must clear a score threshold) + filters (tag lexicon: `co-op`, price, year). Anchors
become the history x_u with weight 1 each; unresolved words are returned to the user. Rule-based by
default; the LLM is optional and its output goes through the same validation.

## Evaluation

| Measure | How | Pass mark (proposed) |
| --- | --- | --- |
| Claim support | Checker over the CI sample | ≥ 95% before fallback |
| Entailment | A local instruct model (`rag/judge.py`) labels each served sentence against all the facts; the template sentences are labelled too, as the judge's error rate. An NLI cross-encoder was tried first and could not read these facts (ADR-0009) | Reported next to the template control |
| Attribution agreement | Kendall τ between the order games are named and attribution order | τ ≥ 0.7 |
| Retrieval | 150 hand-labelled (pick, aspect) queries, every review of the pick graded 0-2 (docs/labelling/retrieval.md): Recall@5, nDCG@5; Cohen's κ on 30 double-labelled queries | Gated non-inferior |
| Research ablation | Same prompt without attributions: share of claims that match the model's real top-5 | Reported in the paper |

**Cost and determinism:** generations are cached under hash(prompt, model digest). CI replays the cache
and fails with a clear message on a miss, so CI costs $0 and gives the same result every run.
