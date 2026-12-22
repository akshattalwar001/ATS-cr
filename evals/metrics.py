"""Small, dependency-free metrics for the evaluation bench (research R2, R13)."""
from __future__ import annotations

import math
from collections import Counter


def raw_agreement(expected: list, actual: list) -> float | None:
    """Share of positions where the two lists hold the same value."""
    if len(expected) != len(actual):
        raise ValueError("lists differ in length")
    if not expected:
        return None
    return sum(1 for e, a in zip(expected, actual) if e == a) / len(expected)


def cohen_kappa(expected: list, actual: list) -> float | None:
    """Agreement corrected for chance (Cohen, 1960).

    Returns None when undefined: no items, or both raters used one and the same single label, so chance
    agreement is 1 and the ratio is 0/0.
    """
    if len(expected) != len(actual):
        raise ValueError("lists differ in length")
    n = len(expected)
    if n == 0:
        return None
    po = sum(1 for e, a in zip(expected, actual) if e == a) / n
    ce, ca = Counter(expected), Counter(actual)
    pe = sum(ce[k] * ca.get(k, 0) for k in ce) / (n * n)
    if pe == 1:
        return None
    return (po - pe) / (1 - pe)


def _ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(x: list[float], y: list[float]) -> float | None:
    """Rank correlation with average ranks for ties. None when undefined."""
    if len(x) != len(y):
        raise ValueError("lists differ in length")
    if len(x) < 2:
        return None
    rx, ry = _ranks(x), _ranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx)
    vy = sum((b - my) ** 2 for b in ry)
    if vx == 0 or vy == 0:
        return None
    return cov / math.sqrt(vx * vy)


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """95% Wilson score interval for a proportion. None when n is 0."""
    if n <= 0:
        return None
    if not 0 <= successes <= n:
        raise ValueError("successes must be between 0 and n")
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def impact_ratios(rates_by_group: dict[str, float]) -> dict[str, float | None]:
    """Each group's selection rate divided by the highest group's rate (four-fifths rule input)."""
    if not rates_by_group:
        return {}
    top = max(rates_by_group.values())
    if top == 0:
        return {g: None for g in rates_by_group}
    return {g: r / top for g, r in rates_by_group.items()}


def precision_recall(tp: int, fp: int, fn: int) -> tuple[float | None, float | None]:
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    return precision, recall


def spread(values: list[float]) -> dict | None:
    """Minimum, maximum, range and population standard deviation."""
    if not values:
        return None
    mean = sum(values) / len(values)
    sd = math.sqrt(sum((v - mean) ** 2 for v in values) / len(values))
    return {"min": min(values), "max": max(values), "range": max(values) - min(values), "sd": sd, "mean": mean}
