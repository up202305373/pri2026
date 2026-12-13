import os
import sys
import json
import re
import urllib.parse
import urllib.request
from sentence_transformers import SentenceTransformer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from prepare_solr import CHUNKS_PER_REVIEW

MODEL = SentenceTransformer("all-MiniLM-L6-v2")

SETUPS = {
    "semantics": {"core": "games_semantics", "params": {}},
    "negation": {"core": "games_semantics", "params": {}},
    "direction": {"core": "games_semantics", "params": {}},
    "everything": {"core": "games_semantics", "params": {}},
}

RESULTS = 30
POOL_MULTIPLIER = 10
TOP_K = CHUNKS_PER_REVIEW * RESULTS * POOL_MULTIPLIER
RERANK_DOCS = TOP_K
RERANK_WEIGHT = 0.1

NEGATION_WINDOW = 3
NEGATION_PENALTY = 0.25
NEGATIONS = {
    "not", "no", "never", "none", "nothing", "neither", "nor", "without",
    "cannot", "cant", "wont", "doesnt", "dont", "didnt", "isnt", "arent",
    "wasnt", "werent", "couldnt", "wouldnt", "shouldnt", "hasnt", "havent",
    "hardly", "barely",
}
_TOKEN = re.compile(r"[A-Za-z0-9']+|[.!?;:\n]")
_TAG = re.compile(r"(<em>|</em>)")

# ---------------------------------------------------------------------------
# Direction-of-comparison ranking
#
# Dense embeddings put "the original is better" and "the sequel is better"
# close together, so S3-style queries retrieve comparisons with the wrong
# polarity. This extracts which side of an original/sequel comparison a text
# favours ("old" or "new") and re-weights scores. The rule is identical for
# every query and review, triggers on query content rather than query ids,
# and leaves queries without an old/new polarity pair untouched.
# ---------------------------------------------------------------------------

DIRECTION_WINDOW = 5 # max token distance between polarity and entity
DIRECTION_NEGATION_LOOKBACK = 3
DIRECTION_BONUS = 0.20
DIRECTION_PENALTY = 0.20

OLD = "old"
NEW = "new"
OPPOSITE = {OLD: NEW, NEW: OLD}

OLD_TERMS = {"original", "originals", "predecessor", "previous", "older", "prior"}
NEW_TERMS = {"sequel", "sequels", "successor", "newer", "latest", "followup"}
FIRST_NOUNS = {"game", "one", "entry", "part", "installment", "title", "version"}

POSITIVE = {"better", "best", "superior", "improved", "improvement", "prefer",
            "preferred", "stronger", "greater", "beats", "outperforms"}
NEGATIVE = {"worse", "worst", "inferior", "weaker", "disappointing",
            "disappointed", "ruined", "lackluster"}
RELATIONAL_NEGATIVE = {"downgrade", "downgraded", "regression", "regressed"}

OBJECT_MARKERS = {"than", "as", "from", "to", "over"}
DIRECTION_NEGATIONS = {
    "not", "no", "never", "without", "cannot", "cant", "wont", "doesnt", "dont",
    "didnt", "isnt", "arent", "wasnt", "werent", "couldnt", "wouldnt",
    "shouldnt", "hasnt", "havent", "hardly", "barely",
}
_DIRECTION_TOKEN = re.compile(r"[A-Za-z0-9']+|[.!?;\n]")

def _direction_sentences(text):
    """Yield lists of normalised tokens, one list per sentence/clause."""
    sentence = []
    for raw in _DIRECTION_TOKEN.findall(text or ""):
        if not raw[0].isalnum():
            if sentence:
                yield sentence
            sentence = []
            continue
        sentence.append(raw.lower().replace("'", ""))
    if sentence:
        yield sentence

def _direction_entities(tokens):
    """Return {token_index: OLD|NEW} for every entity mention."""
    found = {}
    for i, tok in enumerate(tokens):
        if tok in OLD_TERMS:
            found[i] = OLD
        elif tok in NEW_TERMS:
            found[i] = NEW
        elif tok == "first" and i + 1 < len(tokens) and tokens[i + 1] in FIRST_NOUNS:
            found[i] = OLD
    return found

def _direction_polarities(tokens):
    """Return [(index, sign, relational)] for every polarity word."""
    found = []
    for i, tok in enumerate(tokens):
        if tok in POSITIVE:
            sign, relational = 1, False
        elif tok in NEGATIVE:
            sign, relational = -1, False
        elif tok in RELATIONAL_NEGATIVE:
            sign, relational = -1, True
        else:
            continue
        window = tokens[max(0, i - DIRECTION_NEGATION_LOOKBACK):i]
        if any(t in DIRECTION_NEGATIONS for t in window):
            sign = -sign
        found.append((i, sign, relational))
    return found

def direction_stance_counts(text):
    """Count how often `text` favours the old and the new game."""
    counts = {OLD: 0, NEW: 0}
    for tokens in _direction_sentences(text):
        entities = _direction_entities(tokens)
        if not entities:
            continue
        polarities = _direction_polarities(tokens)
        polarity_positions = [p[0] for p in polarities]
        for p_idx, sign, relational in polarities:
            for e_idx, entity in entities.items():
                if abs(e_idx - p_idx) > DIRECTION_WINDOW:
                    continue
                lo, hi = sorted((p_idx, e_idx))
                if any(lo < q < hi for q in polarity_positions):
                    continue  # a nearer polarity word owns this entity
                if p_idx < e_idx:
                    between = tokens[p_idx + 1:e_idx]
                else:
                    between = tokens[max(0, e_idx - 2):e_idx]
                object_mode = relational or any(
                    t in OBJECT_MARKERS for t in between
                )
                if object_mode:
                    favoured = OPPOSITE[entity] if sign > 0 else entity
                else:
                    favoured = entity if sign > 0 else OPPOSITE[entity]
                counts[favoured] += 1
    return counts

def direction_stance(text):
    """Return OLD, NEW or None (no evidence, or evidence for both sides)."""
    counts = direction_stance_counts(text)
    if counts[OLD] > counts[NEW]:
        return OLD
    if counts[NEW] > counts[OLD]:
        return NEW
    return None

def direction_score(score, review_text, query_stance):
    """Boost reviews whose stance matches the query, penalise opposite ones."""
    if query_stance is None:
        return score
    review_stance = direction_stance(review_text)
    if review_stance is None:
        return score
    if review_stance == query_stance:
        return score * (1 + DIRECTION_BONUS)
    return score * (1 - DIRECTION_PENALTY)

# ---------------------------------------------------------------------------
# Negation-aware ranking
#
# Solr's BM25 and kNN ranking treat "won't start" and "will start" as equally relevant,
# so this applies a fixed penalty to reviews whose highlighted matches are all negated. 
# The rule is identical for every query and review, triggers on query content rather 
# than query ids, and leaves queries without negation cues untouched.
# ---------------------------------------------------------------------------

def embed(text):
    """Unit-normalised query vector, in the [f1,f2,...] form Solr expects."""
    vec = MODEL.encode(text, normalize_embeddings=True)
    return "[" + ",".join(f"{x:.8f}" for x in vec) + "]"

def phrase_query(text):
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'review:"{escaped}"'

def highlight_query(text):
    """Query used only for highlighting: every query word, stemmed by Solr."""
    words = [t for t in _TOKEN.findall(text) if t[0].isalnum()]
    return "review:(" + " OR ".join(words) + ")"

def negation_score(score, highlighted, query):
    """Apply the fixed negation rule using Solr's highlighted (stemmed) matches.

    Solr decides which original words match the query via the text_en analyzer,
    and returns those words wrapped in <em> tags. This function only looks at
    the original tokens around each highlighted match, so no local stemming is
    needed. Cues that are part of the query itself ("won't" in "won't start")
    are ignored, and a review is penalised only when every match is negated.
    """
    query_cues = set()
    for t in _TOKEN.findall(query):
        if t[0].isalnum():
            word = t.lower().replace("'", "")
            if word in NEGATIONS:
                query_cues.add(word)

    negated = False
    plain = False
    window = []
    in_match = False
    for part in _TAG.split(highlighted or ""):
        if part == "<em>":
            in_match = True
            continue
        if part == "</em>":
            in_match = False
            continue
        for raw in _TOKEN.findall(part):
            if not raw[0].isalnum():  # sentence/clause boundary
                window = []
                continue
            word = raw.lower().replace("'", "")
            if in_match and word not in query_cues:
                if any(w in NEGATIONS and w not in query_cues for w in window):
                    negated = True
                else:
                    plain = True
            window.append(word)
            if len(window) > NEGATION_WINDOW:
                window.pop(0)

    if negated and not plain:
        return score * (1 - NEGATION_PENALTY)
    return score

QUERIES = [
    # ========== SEARCH SCENARIO 1 ==========
    {
        "id": "S1-a",
        "scenario": "technical issues",
        "q": "won't start"
    },
    {
        "id": "S1-b",
        "scenario": "technical issues",
        "q": "crashes boot"
    },
    {
        "id": "S1-c",
        "scenario": "technical issues",
        "q": "stuck loading"
    },

    # ========== SEARCH SCENARIO 2 ==========
    {
    "id": "S2-a",
        "scenario": "aspect-based opinions",
        "q": "great soundtrack"
    },
    {
    "id": "S2-b",
        "scenario": "aspect-based opinions",
        "q": "amazing music"
    },
    {
    "id": "S2-c",
        "scenario": "aspect-based opinions",
        "q": "best sound"
    },

    # ========== SEARCH SCENARIO 3 ==========
    {
        "id": "S3-a",
        "scenario": "game comparison",
        "q": "original better"
    },
    {
        "id": "S3-b",
        "scenario": "game comparison",
        "q": "sequel worse"
    },
    {
        "id": "S3-c",
        "scenario": "game comparison",
        "q": "downgrade original"
    },
]

def run(query, setup):
    cfg = SETUPS[setup]
    vector = embed(query["q"])
    params = {
        "q": f"{{!knn f=review_vector topK={TOP_K}}}{vector}",
        "fq": "doc_type:review",
        "rows": TOP_K,
        "fl": "id,review_id,name,App_ID,source,user,post_date,playtime,review,score",
        "rq": f"{{!rerank reRankQuery=$rerankQuery reRankDocs={RERANK_DOCS} reRankWeight={RERANK_WEIGHT}}}",
        "rerankQuery": phrase_query(query["q"]),
        "wt": "json",
        **cfg["params"],
    }
    if setup == "negation" or setup == "everything":
        params.update({
            "hl": "true",
            "hl.fl": "review",
            "hl.q": highlight_query(query["q"]),
            "hl.fragsize": "0",
            "hl.simple.pre": "<em>",
            "hl.simple.post": "</em>",
        })
    url = f"http://localhost:8983/solr/{cfg['core']}/select?{urllib.parse.urlencode(params, doseq=True)}"
    try:
        with urllib.request.urlopen(url) as r:
            full = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"Solr said: {e.read().decode()}")

    response = full["response"]
    if setup == "negation" or setup == "everything":
        highlighting = full.get("highlighting", {})
        for doc in response["docs"]:
            snippets = highlighting.get(doc["id"], {}).get("review", [])
            highlighted = snippets[0] if snippets else doc.get("review", "")
            doc["score"] = negation_score(doc["score"], highlighted, query["q"])
    if setup == "direction" or setup == "everything":
        # Same rule for every query: it only acts when the query itself states
        # an old/new comparison direction (see the constants above).
        query_stance = direction_stance(query["q"])
        for doc in response["docs"]:
            doc["score"] = direction_score(
                doc["score"], doc.get("review", ""), query_stance
            )
    return response

def group_chunks(docs, mode="max"):
    """One doc per review_id: max keeps the best chunk, sum keeps it as the representative but uses the summed chunk score."""
    grouped = {}
    totals = {}
    for doc in docs:
        docid = doc.get("review_id", doc["id"])
        score = doc["score"]
        if docid not in grouped or score > grouped[docid]["score"]:
            grouped[docid] = dict(doc)
            totals[docid] = score
        else:
            totals[docid] += score

    if mode == "sum":
        for docid, doc in grouped.items():
            doc["score"] = totals[docid]
    elif mode != "max":
        raise ValueError(f"Unknown group_chunks mode {mode!r}")
    return list(grouped.values())

def search(q, setup="semantics", results=RESULTS, chunk_grouping="sum"):
    resp = run({"q": q}, setup)
    ranked = group_chunks(resp["docs"], mode=chunk_grouping)
    return sorted(ranked, key=lambda d: d["score"], reverse=True)[:results]

if __name__ == "__main__":
    setup = sys.argv[1] if len(sys.argv) > 1 else None
    if setup not in SETUPS:
        sys.exit(f"usage: queries.py {{{', '.join(SETUPS)}}}")
    out_dir = f"milestone3/results/{setup}"

    os.makedirs(out_dir, exist_ok=True)
    dump = open(os.path.join(out_dir, "dump.txt"), "w", encoding="utf-8")
    qrels = open(os.path.join(out_dir, "qrels.txt"), "w", encoding="utf-8")
    results = open(os.path.join(out_dir, "results.txt"), "w", encoding="utf-8")
    dump.write(f"# model=all-MiniLM-L6-v2 score=cosine_similarity top_k={TOP_K} group=review_id(max) rerank_weight={RERANK_WEIGHT}\n")
    if setup == "negation" or setup == "everything":
        dump.write(f"# negation_window={NEGATION_WINDOW} negation_penalty={NEGATION_PENALTY}\n")
    if setup == "direction" or setup == "everything":
        dump.write(f"# direction_window={DIRECTION_WINDOW} bonus={DIRECTION_BONUS} penalty={DIRECTION_PENALTY}\n")

    for query in QUERIES:
        resp = run(query, setup)
        ranked = sorted(group_chunks(resp["docs"]),key=lambda d: d["score"],reverse=True,)[:RESULTS]
        header = (f"\n== {query['id']} [{query['scenario']}] q={query['q']!r} "
                  f"found={resp['numFound']} chunks, {len(ranked)} reviews")
        dump.write(header + "\n")
        print(header)
        for rank, doc in enumerate(ranked, start=1):
            label = doc.get("review") or doc.get("name", "")
            docid = doc.get("review_id", doc["id"])
            results.write(f"{query['id']} Q0 {docid} {rank} {doc.get('score', 0):.6f} {setup}\n")
            qrels.write(f"{query['id']} 0 {docid} N\n")
            dump.write(f"{rank}\t{doc.get('score', 0):.6f}\t{docid}\t{doc.get('source', '')}\t{doc.get('name', '')}\t{str(label).replace(chr(10), ' ')}\n")
            print(f"{rank:>3}  {doc.get('score', 0):.4f}  {docid:<16} {str(label).replace(chr(10), ' ')[:100]}")

    dump.close()
    qrels.close()
    results.close()
