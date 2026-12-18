# ADR-0023: The ask box: retrieval over the catalogue, fused with taste, grounded answers

- **Status:** Accepted
- **Date:** 2026-12-18 (amended the same day: LSA in the browser, popularity for an empty sky)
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
   meet as "coop". A question is scored with BM25 (FR-14) and with cosine in an LSA space learnt
   from the same documents (FR-15). Search is exact here: at 13,000 documents it takes milliseconds,
   so HNSW stays with the 100,000-sentence review index. Only games at least 0.2 from the question
   count, and the two rankings are fused by RRF (k = 60).

   The LSA space is learnt offline, when the catalogue is exported (64 dimensions, terms in at least
   two documents), and shipped with it as `ask.json` and `ask.bin`. Each term's direction is stored
   as int8 with its own float32 scale, its idf as float32, and each game's unit vector as int8
   (÷127): 16,407 terms and 13,138 games come to 2.7 MB, fetched only on the first question. Both the
   API and the browser embed a question in this one space, the same way: tf-idf (1 + ln count)·idf,
   projected, normalised. On the catalogue, the shipped space's top ten share 6 to 9 games with the
   exact 128-dimension space for ten test questions.
2. **Augment.** With games in your sky, the retrieved games are re-ranked by a second RRF: the
   retrieval ranking against the model's ranking by score from your games. The words decide what is
   eligible, and taste decides the order. With an empty sky, the second ranking is popularity
   (plays in the training window), the order the model itself falls back on. Without it, a question
   like "build a city and manage traffic" put small games whose descriptions repeat those words
   above the games most players would know; with it, "open world racing" starts with Forza
   Horizon 5, and the words still decide what can be returned. Filters from the same sentence ("under $20", "after 2015")
   restrict what can be retrieved, and titles in it ("like Stardew Valley") join your sky.
3. **Generate.** Each pick gets one sentence built from its evidence: the words it matched and in
   which fields, the whole-percent share of its score each of your games gave (exact, FR-10), and
   whether it is newer than the play data. A model may reword the drafts. That path is opt-in, uses
   any OpenAI-compatible endpoint (`WHYFINDER_ASK_LLM_URL`, `_KEY` and `_MODEL`), and every reworded
   sentence is checked against the same facts. A sentence that runs past 60 words, does not name its
   game, names another catalogue game, states a percentage that is not one of its shares, or quotes
   a word it did not match is replaced by the draft.

Where it runs:

- **In the browser**, which is what the public demo uses: BM25 and LSA. The BM25 index is built on
  first use from `docs.json`, and the LSA space is read from `ask.json` and `ask.bin`; a first
  question takes under two seconds on a phone, later ones under one. The tokenizer, both scorers,
  the fusions and the template are checked against the Python twin on a shared fixture. If the
  catalogue has no LSA space (one exported before it was added), the browser retrieves by BM25 alone
  and says so.
- **On the API** (`POST /ask`): the same retrieval in the same space, and the model's wording when
  configured. It needs a host; see ADR-0008 for why the demo has none.

The site asks a hosted API first only when one is configured at build time (`VITE_WHYFINDER_API`).
If the API does not answer within 15 s, the browser answers instead. Each answer says where it was
computed and how it was retrieved.

## Consequences

- The ask box works on the static site with no server, with keyword and meaning-based retrieval;
  only a model's wording needs the API.
- The answers are retrieval, not judgement: a game is returned only if its document matches the
  words or is close to them in meaning, so a well-loved game described in other words can be
  missed. LSA narrows that gap, and a game it alone found says "close in meaning" rather than
  claiming words it did not match.
- int8 costs a little precision: the shipped space's ranking can differ slightly from the exact
  one. The browser and the API use the same shipped space, so they agree with each other.
- An empty sky leans towards well-known games. That suits a first question; your games take over as
  soon as you add one.
- The template's sentences are plain but always true. The model's are nicer, but each one costs a
  call, and a call that fails the checker costs a call for nothing.
- Retrieval quality on game documents is not yet measured against labels; the 150-query labelling
  set (`docs/labelling/`) is for review retrieval.
