import os
import sys
import json
import urllib.parse
import urllib.request
from sentence_transformers import SentenceTransformer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from prepare_solr import CHUNKS_PER_REVIEW

MODEL = SentenceTransformer("all-MiniLM-L6-v2")

SETUPS = {
    "semantics": {"core": "games_semantics", "params": {}},
}


RESULTS = 30
POOL_MULTIPLIER = 10
TOP_K = CHUNKS_PER_REVIEW * RESULTS * POOL_MULTIPLIER
RERANK_DOCS = TOP_K
RERANK_WEIGHT = 0.1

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

def embed(text):
    """Unit-normalised query vector, in the [f1,f2,...] form Solr expects."""
    vec = MODEL.encode(text, normalize_embeddings=True)
    return "[" + ",".join(f"{x:.8f}" for x in vec) + "]"

def phrase_query(text):
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'review:"{escaped}"'

def run(query, setup):
    cfg = SETUPS[setup]
    vector = embed(query["q"])
    params = {
        "q": f"{{!knn f=review_vector topK={TOP_K}}}{vector}",
        "fq": "doc_type:review",
        "rows": TOP_K,
        "fl": "id,review_id,name,App_ID,source,review,score",
        "rq": f"{{!rerank reRankQuery=$rerankQuery reRankDocs={RERANK_DOCS} reRankWeight={RERANK_WEIGHT}}}",
        "rerankQuery": phrase_query(query["q"]),
        "wt": "json",
        **cfg["params"],
    }
    url = f"http://localhost:8983/solr/{cfg['core']}/select?{urllib.parse.urlencode(params, doseq=True)}"
    try:
        with urllib.request.urlopen(url) as r:
            return json.load(r)["response"]
    except urllib.error.HTTPError as e:
        sys.exit(f"Solr said: {e.read().decode()}")


def search(q, setup="semantics", results=RESULTS):
    resp = run({"q": q}, setup)
    best = {}
    for doc in resp["docs"]:
        docid = doc.get("review_id", doc["id"])
        if docid not in best or doc["score"] > best[docid]["score"]:
            best[docid] = doc
    return sorted(best.values(), key=lambda d: d["score"], reverse=True)[:results]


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

    for query in QUERIES:
        resp = run(query, setup)
        best = {}
        for doc in resp["docs"]:
            docid = doc.get("review_id", doc["id"])
            if docid not in best or doc["score"] > best[docid]["score"]:
                best[docid] = doc
        ranked = sorted(best.values(), key=lambda d: d["score"], reverse=True)[:RESULTS]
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
