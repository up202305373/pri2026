import math
import os
import tempfile
from collections import defaultdict

import matplotlib.pyplot as plt

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
JUDGEMENTS = os.path.join(BASE, "results", "judgements.txt")
M2_JUDGEMENTS = os.path.join(ROOT, "milestone2", "results", "judgements.txt")

M2_SETUPS = ["basic", "improved"]
M3_SETUPS = [
    "semantics-sum", "negation-sum", "direction-sum", "everything-sum",
    "semantics-max", "negation-max", "direction-max", "everything-max",
]
SETUPS = M2_SETUPS + M3_SETUPS

QUERY_IDS = ["S1-a", "S1-b", "S1-c",
             "S2-a", "S2-b", "S2-c",
             "S3-a", "S3-b", "S3-c"]

IMAGES = os.path.join(BASE, "images")
PER_QUERY = os.path.join(IMAGES, "per_query")
K = 30

def setup_dir(setup):
    milestone = "milestone2" if setup in M2_SETUPS else "milestone3"
    return os.path.join(ROOT, milestone, "results", setup)

def judgements_for(setup):
    return M2_JUDGEMENTS if setup in M2_SETUPS else JUDGEMENTS

def sync_qrels(qrels_path, judgements_path=JUDGEMENTS):
    """Fill qrels.txt from judgements; add any missing retrieved docs as N."""
    grades = {}
    if os.path.exists(judgements_path):
        with open(judgements_path) as f:
            for line in f:
                qid, _, docid, rel = line.split()
                grades[(qid, docid)] = rel

    with open(qrels_path) as f:
        entries = [line.split() for line in f if line.strip()]

    with open(judgements_path, "a") as f:
        for qid, _, docid, _ in entries:
            if (qid, docid) not in grades:
                f.write(f"{qid} 0 {docid} N\n")
                grades[(qid, docid)] = "N"

    with open(qrels_path, "w") as f:
        for qid, _, docid, _ in entries:
            f.write(f"{qid} 0 {docid} {grades.get((qid, docid), 'N')}\n")


def load_trec_format(qrels_path, results_path):
    qrels = defaultdict(dict)
    with open(qrels_path) as f:
        for line in f:
            qid, _, docid, rel = line.strip().split()
            if rel == "N":
                continue
            qrels[qid][docid] = int(rel)

    results = defaultdict(list)
    with open(results_path) as f:
        for line in f:
            parts = line.strip().split()
            if len(parts) < 6:
                continue
            qid, _, docid, rank, score, _ = parts[:6]
            results[qid].append((docid, float(score)))

    for qid in results:
        results[qid].sort(key=lambda x: x[1], reverse=True)
    return qrels, results


def load_judgements(judgements_path=JUDGEMENTS):
    grades = {}
    with open(judgements_path) as f:
        for line in f:
            qid, _, docid, rel = line.strip().split()
            grades[(qid, docid)] = None if rel == "N" else int(rel)
    return grades


def calculate_more_metrics(qid, docs, grades):
    def precision_at(k, relevant):
        ranked_grades = [grades.get((qid, docid)) for docid, _ in docs[:k]]
        if any(grade is None for grade in ranked_grades):
            return None
        return sum(relevant(grade) for grade in ranked_grades) / k

    p10 = precision_at(10, lambda grade: grade > 0)
    p10_grade2 = precision_at(10, lambda grade: grade == 2)
    p30_grade2 = precision_at(30, lambda grade: grade == 2)

    top10_grades = [grades.get((qid, docid)) for docid, _ in docs[:10]]
    if any(grade is None for grade in top10_grades):
        ndcg10 = None
    else:
        ideal_grades = sorted(
            (
                grade for (judged_qid, _), grade in grades.items()
                if judged_qid == qid and grade is not None
            ),
            reverse=True,
        )[:10]

        def dcg(relevance_grades):
            return sum(
                (2 ** grade - 1) / math.log2(rank + 2)
                for rank, grade in enumerate(relevance_grades)
            )

        ideal_dcg = dcg(ideal_grades)
        ndcg10 = dcg(top10_grades) / ideal_dcg if ideal_dcg else 0.0

    return p10, p10_grade2, p30_grade2, ndcg10


def calculate_metrics(qrels, results, k=K):
    average_precisions = []
    precisions_at_k = []
    recall_levels = [x / 10.0 for x in range(11)]
    interpolated_precisions = {lvl: [] for lvl in recall_levels}

    for qid, docs in results.items():
        if qid not in qrels:
            continue
        # MAP and PR metrics treat grades 1 and 2 as equally relevant.
        relevant_docs = {docid for docid, rel in qrels[qid].items() if rel > 0}
        total_rel = len(relevant_docs)
        if total_rel == 0:
            continue

        hits = 0
        ap_sum = 0.0
        precisions = []
        recalls = []

        for i, (docid, _) in enumerate(docs):
            if docid in relevant_docs:
                hits += 1
                ap_sum += hits / (i + 1)
            precisions.append(hits / (i + 1))
            recalls.append(hits / total_rel)
            if i + 1 == k:
                precisions_at_k.append(hits / k)

        if len(docs) < k and len(docs) > 0:
            precisions_at_k.append(hits / len(docs))
        average_precisions.append(ap_sum / total_rel)

        for lvl in recall_levels:
            valid_precs = [p for p, r in zip(precisions, recalls) if r >= lvl]
            interpolated_precisions[lvl].append(
                max(valid_precs) if valid_precs else 0.0
            )

    map_score = (
        sum(average_precisions) / len(average_precisions)
        if average_precisions else 0.0
    )
    p_at_k = (
        sum(precisions_at_k) / len(precisions_at_k)
        if precisions_at_k else 0.0
    )
    avg_precisions = [
        sum(interpolated_precisions[lvl]) / len(interpolated_precisions[lvl])
        if interpolated_precisions[lvl] else 0.0
        for lvl in recall_levels
    ]
    return map_score, p_at_k, recall_levels, avg_precisions


def lines_for(path, qid):
    with open(path) as f:
        return [line for line in f if line.split() and line.split()[0] == qid]


def collect_ids(path):
    ids = set()
    with open(path) as f:
        for line in f:
            if line.strip():
                ids.add(line.split()[0])
    return ids


def query_ids(paths):
    ids = set()
    for qrels_path, results_path in paths:
        ids.update(collect_ids(qrels_path))
        ids.update(collect_ids(results_path))
    return [qid for qid in QUERY_IDS if qid in ids] + sorted(ids - set(QUERY_IDS))


def plot_pr_curve(recall_levels, curves, output_dir):
    plt.figure(figsize=(8, 6))
    for setup, precisions in curves.items():
        plt.plot(recall_levels, precisions, label=setup, marker="o")
    plt.title("11-Point Interpolated Precision-Recall Curve")
    plt.xlabel("Recall")
    plt.ylabel("Interpolated Precision")
    plt.legend()
    plt.grid(True)
    plt.ylim([0.0, 1.05])
    plt.xlim([0.0, 1.0])
    plt.savefig(os.path.join(output_dir, "pr_curve.png"))
    plt.close()


def plot_query_pr(qid, curves, output_dir):
    plt.figure(figsize=(8, 6))
    for setup, (recalls, precisions) in curves.items():
        plt.plot(recalls, precisions, label=setup, marker="o")
    plt.title(f"11-Point Interpolated PR Curve: {qid}")
    plt.xlabel("Recall")
    plt.ylabel("Interpolated Precision")
    plt.legend()
    plt.grid(True)
    plt.ylim([0.0, 1.05])
    plt.xlim([0.0, 1.0])
    plt.savefig(os.path.join(output_dir, f"pr_curve_{qid}.png"))
    plt.close()


if __name__ == "__main__":
    os.makedirs(PER_QUERY, exist_ok=True)

    paths = {}
    for setup in SETUPS:
        d = setup_dir(setup)
        qrels_path = os.path.join(d, "qrels.txt")
        results_path = os.path.join(d, "results.txt")
        sync_qrels(qrels_path, judgements_for(setup))
        paths[setup] = (qrels_path, results_path)

    qids = query_ids(paths.values())
    grades_by_setup = {
        setup: load_judgements(judgements_for(setup)) for setup in SETUPS
    }
    additional_metrics = {}
    for setup, (qrels_path, results_path) in paths.items():
        _, ranked_results = load_trec_format(qrels_path, results_path)
        additional_metrics[setup] = {
            qid: calculate_more_metrics(
                qid, ranked_results.get(qid, []), grades_by_setup[setup]
            )
            for qid in qids
        }

    def format_metric(value):
        return "N/A" if value is None else f"{value:.4f}"

    curves = {}

    for setup in SETUPS:
        qrels_path, results_path = paths[setup]
        curves[setup] = {}
        for qid in qids:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_qrels = os.path.join(tmp, "qrels.txt")
                tmp_results = os.path.join(tmp, "results.txt")
                with open(tmp_qrels, "w") as f:
                    f.writelines(lines_for(qrels_path, qid))
                with open(tmp_results, "w") as f:
                    f.writelines(lines_for(results_path, qid))
                qrels, res = load_trec_format(tmp_qrels, tmp_results)
                m, p30, recs, precs = calculate_metrics(qrels, res, k=K)
            curves[setup][qid] = (recs, precs)
            print(f"{setup:<14} {qid:<6} AP={m:.4f}  P@{K}={p30:.4f}")
            p10, p10_grade2, p30_grade2, ndcg10 = additional_metrics[setup][qid]
            print(
                f"{'':<14} {qid:<6} P@10={format_metric(p10)}  "
                f"P@10 (grade 2)={format_metric(p10_grade2)}  "
                f"P@30 (grade 2)={format_metric(p30_grade2)}  "
                f"nDCG@10={format_metric(ndcg10)}"
            )

    overall = {}
    for setup in SETUPS:
        qrels_path, results_path = paths[setup]
        qrels, res = load_trec_format(qrels_path, results_path)
        m, p30, recs, precs = calculate_metrics(qrels, res, k=K)
        overall[setup] = precs
        print(f"\n=== {setup} ===")
        print(f"MAP: {m:.4f}")
        print(f"P@{K}: {p30:.4f}")
        for index, name in enumerate(
            ["P@10", "P@10 (grade 2)", "P@30 (grade 2)", "nDCG@10"]
        ):
            values = [
                metrics[index] for metrics in additional_metrics[setup].values()
            ]
            score = (
                sum(values) / len(values)
                if values and all(value is not None for value in values)
                else None
            )
            print(f"{name}: {format_metric(score)}")

    plot_pr_curve(recs, overall, IMAGES)
    for qid in qids:
        plot_query_pr(
            qid,
            {setup: curves[setup][qid] for setup in SETUPS},
            PER_QUERY,
        )
