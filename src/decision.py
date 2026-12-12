"""Apply validation-selected or administrator-set thresholds."""


def decide(score, review, hold):
    if not 0 <= review <= hold <= 1:
        raise ValueError("Thresholds must satisfy 0 <= review <= hold <= 1")
    return "HOLD" if score >= hold else "REVIEW" if score >= review else "APPROVE"
