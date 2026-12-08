import os
import sys
from collections import defaultdict
import matplotlib.pyplot as plt
from scipy import stats
import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
JUDGEMENTS = os.path.join(BASE, "results", "judgements.txt")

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


def load_trec_format(qrels_path, results_path):
    qrels = defaultdict(dict)
    with open(qrels_path, 'r') as f:
        for line in f:
            qid, _, docid, rel = line.strip().split()
            if rel == 'N':
                continue
            qrels[qid][docid] = int(rel)
            
    results = defaultdict(list)
    with open(results_path, 'r') as f:
        for line in f:
            qid, _, docid, rank, score, _ = line.strip().split()
            results[qid].append((docid, float(score)))
            
    # Sort results by score descending
    for qid in results:
        results[qid].sort(key=lambda x: x[1], reverse=True)
        
    return qrels, results

def load_judgements(judgements_path=JUDGEMENTS):
    grades = {}
    with open(judgements_path, 'r') as f:
        for line in f:
            qid, _, docid, rel = line.strip().split()
            grades[(qid, docid)] = None if rel == 'N' else int(rel)
    return grades

def calculate_more_metrics(qid, docs, grades):
    def precision_at(k, relevant):
        ranked = docs[:k]
        ranked_grades = [grades.get((qid, docid)) for docid, _ in ranked]
        if any(grade is None for grade in ranked_grades):
            return None
        return sum(relevant(grade) for grade in ranked_grades) / k

    p10 = precision_at(10, lambda grade: grade > 0)
    p10_grade2 = precision_at(10, lambda grade: grade == 2)
    p30_grade2 = precision_at(30, lambda grade: grade == 2)

    top10 = docs[:10]
    top10_grades = [grades.get((qid, docid)) for docid, _ in top10]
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
                (2 ** grade - 1) / np.log2(rank + 2)
                for rank, grade in enumerate(relevance_grades)
            )

        ideal_dcg = dcg(ideal_grades)
        ndcg10 = dcg(top10_grades) / ideal_dcg if ideal_dcg else 0.0

    return p10, p10_grade2, p30_grade2, ndcg10

def calculate_metrics(qrels, results, k=10):
    average_precisions = []
    precisions_at_k = []
    
    # For 11-point Precision-Recall curve
    recall_levels = [x / 10.0 for x in range(11)]
    interpolated_precisions = {lvl: [] for lvl in recall_levels}

    for qid, docs in results.items():
        if qid not in qrels:
            continue
            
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

        # Calculate 11-point interpolated precision for this query
        for lvl in recall_levels:
            # Find max precision for any recall >= lvl
            valid_precs = [p for p, r in zip(precisions, recalls) if r >= lvl]
            max_p = max(valid_precs) if valid_precs else 0.0
            interpolated_precisions[lvl].append(max_p)

    map_score = sum(average_precisions) / len(average_precisions) if average_precisions else 0
    p_at_k_score = sum(precisions_at_k) / len(precisions_at_k) if precisions_at_k else 0
    
    avg_interpolated_precisions = [
        sum(interpolated_precisions[lvl]) / len(interpolated_precisions[lvl]) 
        if len(interpolated_precisions[lvl]) > 0 else 0.0
        for lvl in recall_levels
    ]

    return map_score, p_at_k_score, recall_levels, avg_interpolated_precisions

def plot_pr_curve(recall_levels, basic_precs, improved_precs, output_dir):
    plt.figure(figsize=(8, 6))
    plt.plot(recall_levels, basic_precs, label='Basic Setup', marker='o')
    plt.plot(recall_levels, improved_precs, label='Improved Setup', marker='s')
    
    plt.title('11-Point Interpolated Precision-Recall Curve')
    plt.xlabel('Recall')
    plt.ylabel('Interpolated Precision')
    plt.legend()
    plt.grid(True)
    plt.ylim([0.0, 1.05])
    plt.xlim([0.0, 1.0])
    
    plt.savefig(os.path.join(output_dir, 'pr_curve.png'))
    print(f"Saved PR curve to {output_dir}/pr_curve.png")

def plot_query_pr(qid, b_recs, b_precs, i_precs, output_dir):
    plt.figure(figsize=(8, 6))
    plt.plot(b_recs, b_precs, label='Basic Setup', marker='o')
    plt.plot(b_recs, i_precs, label='Improved Setup', marker='s')
    plt.title(f'11-Point Interpolated PR Curve: {qid}')
    plt.xlabel('Recall')
    plt.ylabel('Interpolated Precision')
    plt.legend()
    plt.grid(True)
    plt.ylim([0.0, 1.05])
    plt.xlim([0.0, 1.0])
    plt.savefig(os.path.join(output_dir, f'pr_curve_{qid}.png'))
    plt.close()

def lines_for(path, qid):
    with open(path) as f:
        return [line for line in f if line.split()[0] == qid]

if __name__ == "__main__":
    IMAGES = os.path.join(BASE, "images")
    PER_QUERY = os.path.join(IMAGES, "per_query")
    os.makedirs(PER_QUERY, exist_ok=True)

    basic_aps = []
    improved_aps = []
    basic_p30s = []
    improved_p30s = []

    curves = {}
    for setup in ["basic", "improved"]:
        d = os.path.join(BASE, "results", setup)
        qrels_path = os.path.join(d, "qrels.txt")
        sync_qrels(qrels_path)
        curves[setup] = {}
        for qid in QUERY_IDS:
            with open("tmp_qrels.txt", "w") as f:
                f.writelines(lines_for(qrels_path, qid))
            with open("tmp_results.txt", "w") as f:
                f.writelines(lines_for(os.path.join(d, "results.txt"), qid))
            qrels, res = load_trec_format("tmp_qrels.txt", "tmp_results.txt")
            m, p30, recs, precs = calculate_metrics(qrels, res, k=30)
            curves[setup][qid] = (recs, precs)
            if setup == "basic":
                basic_aps.append(m)
                basic_p30s.append(p30)
            elif setup == "improved":
                improved_aps.append(m)
                improved_p30s.append(p30)
            print(f"{setup:<9} {qid:<6} AP={m:.4f}  P@30={p30:.4f}")
    os.remove("tmp_qrels.txt")
    os.remove("tmp_results.txt")

    grades = load_judgements()
    ranked_results = {}
    additional_metrics = {}
    for setup in ["basic", "improved"]:
        d = os.path.join(BASE, "results", setup)
        _, ranked_results[setup] = load_trec_format(
            os.path.join(d, "qrels.txt"),
            os.path.join(d, "results.txt"),
        )
        additional_metrics[setup] = {
            qid: calculate_more_metrics(
                qid, ranked_results[setup].get(qid, []), grades
            )
            for qid in QUERY_IDS
        }

    def format_metric(value):
        return "N/A" if value is None else f"{value:.4f}"

    for qid in QUERY_IDS:
        for setup in ["basic", "improved"]:
            p10, p10_grade2, p30_grade2, ndcg10 = additional_metrics[setup][qid]
            print(
                f"{setup:<9} {qid:<6} P@10={format_metric(p10)}  "
                f"P@10 (grade 2)={format_metric(p10_grade2)}  "
                f"P@30 (grade 2)={format_metric(p30_grade2)}  "
                f"nDCG@10={format_metric(ndcg10)}"
            )

    for qid in QUERY_IDS:
        b_recs, b_precs = curves["basic"][qid]
        _, i_precs = curves["improved"][qid]
        plot_query_pr(qid, b_recs, b_precs, i_precs, PER_QUERY)

    basic_qrels, basic_res = load_trec_format(
        os.path.join(BASE, "results", "basic", "qrels.txt"),
        os.path.join(BASE, "results", "basic", "results.txt"))
    imp_qrels, imp_res = load_trec_format(
        os.path.join(BASE, "results", "improved", "qrels.txt"),
        os.path.join(BASE, "results", "improved", "results.txt"))

    b_map, b_p30, b_recs, b_precs = calculate_metrics(basic_qrels, basic_res, k=30)
    i_map, i_p30, i_recs, i_precs = calculate_metrics(imp_qrels, imp_res, k=30)

    print(f"=== Basic Setup ===")
    print(f"MAP: {b_map:.4f}")
    print(f"P@30: {b_p30:.4f}")
    for index, name in enumerate(
        ["P@10", "P@10 (grade 2)", "P@30 (grade 2)", "nDCG@10"]
    ):
        values = [metrics[index] for metrics in additional_metrics["basic"].values()]
        score = (
            sum(values) / len(values)
            if values and all(value is not None for value in values)
            else None
        )
        print(f"{name}: {format_metric(score)}")
    
    print(f"\n=== Improved Setup ===")
    print(f"MAP: {i_map:.4f}")
    print(f"P@30: {i_p30:.4f}")
    for index, name in enumerate(
        ["P@10", "P@10 (grade 2)", "P@30 (grade 2)", "nDCG@10"]
    ):
        values = [metrics[index] for metrics in additional_metrics["improved"].values()]
        score = (
            sum(values) / len(values)
            if values and all(value is not None for value in values)
            else None
        )
        print(f"{name}: {format_metric(score)}")

    plot_pr_curve(b_recs, b_precs, i_precs, IMAGES)

    # statistical significance tests
    def statistic(x, y):
        return np.mean(x) - np.mean(y)
    
    # Test for MAP (Average Precision)
    res_map = stats.permutation_test(
        (improved_aps, basic_aps), 
        statistic, 
        permutation_type='samples', 
        alternative='two-sided',
        n_resamples=9999
    )

    # Test for P@30
    res_p30 = stats.permutation_test(
        (improved_p30s, basic_p30s), 
        statistic, 
        permutation_type='samples', 
        alternative='two-sided',
        n_resamples=9999
    )

    print(f"MAP Permutation test p-value: {res_map.pvalue:.4f}")
    print(f"P@30 Permutation test p-value: {res_p30.pvalue:.4f}")

    print(f"Basic 11-point precisions: {[round(p, 4) for p in b_precs]}")
    print(f"Improved 11-point precisions: {[round(p, 4) for p in i_precs]}")