import os

BASE = os.path.dirname(os.path.abspath(__file__))
JUDGEMENTS = os.path.join(BASE, "results", "judgements.txt")

SETUPS = ["semantics", "negation"]

QUERY_IDS = ["S1-a", "S1-b", "S1-c",
             "S2-a", "S2-b", "S2-c",
             "S3-a", "S3-b", "S3-c"]


def sync_qrels(qrels_path):
    """Fill qrels.txt from judgements; add any missing retrieved docs as N."""
    grades = {}
    if os.path.exists(JUDGEMENTS):
        with open(JUDGEMENTS) as f:
            for line in f:
                qid, _, docid, rel = line.split()
                grades[(qid, docid)] = rel

    with open(qrels_path) as f:
        entries = [line.split() for line in f if line.strip()]

    with open(JUDGEMENTS, "a") as f:
        for qid, _, docid, _ in entries:
            if (qid, docid) not in grades:
                f.write(f"{qid} 0 {docid} N\n")
                grades[(qid, docid)] = "N"

    with open(qrels_path, "w") as f:
        for qid, _, docid, _ in entries:
            f.write(f"{qid} 0 {docid} {grades.get((qid, docid), 'N')}\n")


# TODO: add graded metrics (nDCG@10, P@10) here.

if __name__ == "__main__":
    for setup in SETUPS:
        d = os.path.join(BASE, "results", setup)
        qrels_path = os.path.join(d, "qrels.txt")
        sync_qrels(qrels_path)
        print(f"Synced {qrels_path}")
