import os
import sys
import json
import urllib.parse
import urllib.request

SETUPS = {
    "basic": {"core": "games_basic", "params": {}, "slop": None},
    "improved": {"core": "games_improved", "params": {}, "slop": 3},
}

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

def text_value(value):
    """Flatten a Solr field (some basic-core fields are stored as 1-item lists)."""
    if isinstance(value, list):
        value = ", ".join(str(item) for item in value)
    return str(value or "")


def run(query, setup):
    cfg = SETUPS[setup]
    q = query.get("q", "*:*")
    if cfg["slop"] is not None:
        q = f'"{q}"~{cfg["slop"]}'
    params = {
        "q": q,
        "df": query.get("df", "review"),
        "fq": query.get("fq", "doc_type:review"),
        "rows": query.get("rows", 30),
        "fl": query.get(
            "fl",
            "id,name,App_ID,source,recommend,user,post_date,playtime,review,score",
        ),
        "wt": "json",
        **cfg["params"],
    }
    url = f"http://localhost:8983/solr/{cfg['core']}/select?{urllib.parse.urlencode(params, doseq=True)}"
    with urllib.request.urlopen(url) as r:
        return json.load(r)["response"]


def search(q, setup="basic", results=30):
    return run({"q": q, "rows": results}, setup)["docs"]


if __name__ == "__main__":
    setup = sys.argv[1] if len(sys.argv) > 1 else None
    if setup not in SETUPS:
        sys.exit(f"usage: queries.py {{{', '.join(SETUPS)}}}")
    out_dir = f"milestone2/results/{setup}"

    os.makedirs(out_dir, exist_ok=True)
    dump = open(os.path.join(out_dir, "dump.txt"), "w", encoding="utf-8")
    qrels = open(os.path.join(out_dir, "qrels.txt"), "w", encoding="utf-8")
    results = open(os.path.join(out_dir, "results.txt"), "w", encoding="utf-8")

    for query in QUERIES:
        resp = run(query, setup)
        header = f"\n== {query['id']} [{query['scenario']}] q={query.get('q', '')!r} found={resp['numFound']}"
        dump.write(header + "\n")
        print(header)
        for rank, doc in enumerate(resp["docs"], start=1):
            label = text_value(doc.get("review") or doc.get("name", ""))
            name = text_value(doc.get("name", ""))
            results.write(f"{query['id']} Q0 {doc['id']} {rank} {doc.get('score', 0):.6f} {setup}\n")
            qrels.write(f"{query['id']} 0 {doc['id']} N\n")
            dump.write(f"{rank}\t{doc['score']:.6f}\t{doc['id']}\t{text_value(doc.get('source', ''))}\t{name}\t{label.replace(chr(10), ' ')}\n")
            print(f"{doc['id']:<16}{doc.get('score',0):.2f}    {label.replace(chr(10), ' ')[:100]}")

    dump.close()
    qrels.close()
    results.close()
