URGENCY_WEIGHTS = {"low": 1, "medium": 3, "high": 5}


def compute_priority(urgency: str, report_count: int, days_open: float) -> float:
    return URGENCY_WEIGHTS.get(urgency, 3) + report_count * 2 + days_open
