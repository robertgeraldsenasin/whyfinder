# ADR-0023: The ask box: retrieval over the catalogue, fused with taste, grounded answers

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** Robert Gerald Senasin

## Context

Retrieval-augmented generation in Whyfinder so far explains a pick that the model already chose
(06_RAG, ADR-0009, ADR-0010). Reviews are retrieved to back the reasons, and a model only voices
facts under a checker. A visitor cannot use it to *ask* for something: "cozy farming with friends"
or "a short horror game under $10". The describe box resolves titles, tags, prices and years, and
then gives up on the rest. With 13,138 games in the served catalogue (ADR-0022), many with
descriptions, the words a person types are worth retrieving on (#114).

## Decision

An ask box with the three steps of RAG, each kept checkable.

1. **Retrieve.** Every game is a document: its title and tags, each counted twice, then its genres,
   its studios and its short store description. Hyphens are joined first, so "co-op" and "Co-op"
   meet as "coop". The API scores a question with BM25 (FR-14) and with cosine in an LSA space learnt
   from the same documents (FR-15). Search is exact here: at 13,000 documents it takes milliseconds,
   so HNSW stays with the 100,000-sentence review index. Only games at least 0.2 from the question
   count, and the two rankings are fused by RRF (k = 60).
2. **Augment.** With games in your sky, the retrieved games are re-ranked by a second RRF: the
   retrieval ranking against the model's ranking by score from your games. The words decide what is
   eligible, and taste decides the order. Filters from the same sentence ("under $20", "after 2015")
   restrict what can be retrieved, and titles in it ("like Stardew Valley") join your sky.
3. **Generate.** Each pick gets one sentence built from its evidence: the words it matched and in
   which fields, the whole-percent share of its score each of your games gave (exact, FR-10), and
   whether it is newer than the play data. A model may reword the drafts. That path is opt-in, uses
   any OpenAI-compatible endpoint (`WHYFINDER_ASK_LLM_URL`, `_KEY` and `_MODEL`), and every reworded
   sentence is checked against the same facts. A sentence that runs past 60 words, does not name its
   game, names another catalogue game, states a percentage that is not one of its shares, or quotes
   a word it did not match is replaced by the draft.

Where it runs:

- **On the API** (`POST /ask`): BM25 and LSA, and the model's wording when configured.
- **In the browser**: BM25 only. The index is built on first use from `docs.json`, in under two
  seconds on a phone, with the same tokenizer, fusion and template, checked against the Python twin
  on a shared fixture.

The site asks the hosted API first when one is configured at build time (`VITE_WHYFINDER_API`). If
the API does not answer within 15 s, for example because a free host is asleep, the browser answers
instead. Each answer says where it was computed.

## Consequences

- The ask box works on the static site with no server, and gets better (dense retrieval, natural
  wording) when the API is up.
- The answers are retrieval, not judgement: a game is returned only if its document matches the
  words, so a well-loved game described in other words can be missed. LSA narrows that gap on the
  API.
- The template's sentences are plain but always true. The model's are nicer, but each one costs a
  call, and a call that fails the checker costs a call for nothing.
- Retrieval quality on game documents is not yet measured against labels; the 150-query labelling
  set (`docs/labelling/`) is for review retrieval.
