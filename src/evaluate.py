"""Consistent transaction metrics and validation-only thresholds."""

import numpy as np
from sklearn.metrics import (auc, average_precision_score, f1_score, precision_recall_curve,
                             roc_auc_score)


REVIEW_BUDGETS = (0.001, 0.005, 0.01, 0.02, 0.05)


def validation_thresholds(labels, scores):
    precision, recall, thresholds = precision_recall_curve(labels, scores)
    f1 = np.divide(2 * precision[:-1] * recall[:-1], precision[:-1] + recall[:-1],
                   out=np.zeros_like(thresholds), where=(precision[:-1] + recall[:-1]) > 0)
    return {"f1": float(thresholds[np.argmax(f1)]),
            "review": float(np.quantile(scores, 0.99, method="higher")),
            "hold": float(np.quantile(scores, 0.999, method="higher"))}


def evaluate(labels, scores, row_ids, thresholds):
    precision, recall, _ = precision_recall_curve(labels, scores)
    order = np.lexsort((row_ids, -scores))
    total_fraud = int(labels.sum())
    alerts = []
    for budget in REVIEW_BUDGETS:
        count = max(1, int(len(labels) * budget))
        caught = int(labels[order[:count]].sum())
        alerts.append({"fraction": budget, "reviews": count, "frauds_caught": caught,
                       "precision": caught / count, "recall": caught / total_fraud})
    at_one_percent = next(item for item in alerts if item["fraction"] == 0.01)
    return {"rows": len(labels), "frauds": total_fraud,
            "ap": average_precision_score(labels, scores), "auprc": auc(recall, precision),
            "auroc": roc_auc_score(labels, scores),
            "f1": f1_score(labels, scores >= thresholds["f1"], zero_division=0),
            "precision_at_1pct": at_one_percent["precision"], "recall_at_1pct": at_one_percent["recall"],
            "frauds_at_1pct": at_one_percent["frauds_caught"],
            "fixed_review_rate": float(np.mean(scores >= thresholds["review"])),
            "fixed_hold_rate": float(np.mean(scores >= thresholds["hold"])), "review_budget": alerts}
