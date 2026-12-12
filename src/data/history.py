"""Index transactions by card and user and expose only earlier transactions."""

from pathlib import Path

import numpy as np


HISTORY_SCOPES = ("current", "same_card", "other_card", "all_user")
WINDOWS = {"1h": 3_600_000, "24h": 86_400_000, "7d": 604_800_000, "30d": 2_592_000_000}
BASE_STATS = (
    "count", "sum", "mean", "std", "amount_zscore", "gap_seconds",
    "merchant_first", "merchant_visits", "merchant_gap_seconds", "declines",
)
HISTORY_NAMES = BASE_STATS + tuple(
    f"{measure}_{window}" for window in WINDOWS for measure in ("count", "sum", "mean", "declines")
)
GEO_HISTORY_NAMES = (
    "same_state_as_previous", "same_city_as_previous", "state_visits", "city_visits",
    "state_gap_seconds", "city_gap_seconds",
)


def build_indexes(root, user, card, time_ms):
    """Each grouped index stores row positions, sorted times and group boundaries."""
    for name, keys in (("user", user), ("card", card)):
        order, times, groups = group_index(keys, time_ms)
        np.save(root / f"{name}_order.npy", order)
        np.save(root / f"{name}_times.npy", times)
        np.save(root / f"{name}_groups.npy", groups)


def group_index(keys, time_ms):
    order = np.lexsort((time_ms, keys)).astype(np.int32)
    values, starts = np.unique(keys[order], return_index=True)
    groups = np.column_stack((values, starts, np.r_[starts[1:], len(order)]))
    return order, time_ms[order], groups


class HistoryIndex:
    def __init__(self, root, user, card, time_ms):
        self.keys = {"user": user, "card": card}
        self.time_ms = time_ms
        self.indexes = {}
        for key in self.keys:
            if root is None:
                order, times, groups = group_index(self.keys[key], time_ms)
            else:
                order = np.load(Path(root) / f"{key}_order.npy", mmap_mode="r")
                times = np.load(Path(root) / f"{key}_times.npy", mmap_mode="r")
                groups = np.load(Path(root) / f"{key}_groups.npy", mmap_mode="r")
            self.indexes[key] = (order, times, {int(value): (int(start), int(stop))
                                              for value, start, stop in groups})

    def prior(self, position, scope, limit=None):
        if scope not in HISTORY_SCOPES:
            raise ValueError(f"Unknown history scope {scope!r}")
        if limit is not None and limit <= 0:
            raise ValueError("History length must be positive")
        if scope == "current":
            return np.empty(0, dtype=np.int32)
        key = "card" if scope == "same_card" else "user"
        order, times, groups = self.indexes[key]
        start, stop = groups[int(self.keys[key][position])]
        end = start + int(times[start:stop].searchsorted(self.time_ms[position], side="left"))
        if scope != "other_card":
            return order[start if limit is None else max(start, end - limit):end]
        if limit is not None:
            width = limit
            card = self.keys["card"]
            while True:
                begin = max(start, end - width)
                candidates = order[begin:end]
                other = candidates[card[candidates] != card[position]]
                if len(other) >= limit or begin == start:
                    return other[-limit:]
                width *= 2
        candidates = order[start:end]
        card = self.keys["card"]
        return candidates[card[candidates] != card[position]]


def context_stats(dataset, position, prior, full):
    now = dataset.time_ms[position]
    times = dataset.time_ms[prior]
    amounts = np.abs(dataset.numeric[prior, 0])
    declines = dataset.decline[prior]
    count = len(prior)
    mean = float(amounts.mean()) if count else np.nan
    std = float(amounts.std()) if count else np.nan
    gap = (now - times[-1]) / 1000 if count else np.nan

    def visits(values):
        value = values[position]
        if not value:
            return np.nan, np.nan
        matches = times[values[prior] == value]
        return len(matches), (now - matches[-1]) / 1000 if len(matches) else np.nan

    # The raw merchant key is only used for equality with a prior merchant.
    same_merchant = times[dataset.merchant[prior] == dataset.merchant[position]]
    result = [count, amounts.sum(), mean, std,
              (abs(dataset.numeric[position, 0]) - mean) / std if std > 0 else np.nan,
              gap, int(not len(same_merchant)), len(same_merchant),
              (now - same_merchant[-1]) / 1000 if len(same_merchant) else np.nan, declines.sum()]
    for milliseconds in WINDOWS.values():
        first = times.searchsorted(now - milliseconds, side="left")
        recent = amounts[first:]
        result.extend((len(recent), recent.sum(), recent.mean() if len(recent) else np.nan,
                       declines[first:].sum()))
    if full:
        state_count, state_gap = visits(dataset.state)
        city_count, city_gap = visits(dataset.city)
        prior_state = dataset.state[prior[-1]] if count else 0
        prior_city = dataset.city[prior[-1]] if count else 0
        result.extend((int(dataset.state[position] == prior_state) if prior_state and dataset.state[position] else np.nan,
                       int(dataset.city[position] == prior_city) if prior_city and dataset.city[position] else np.nan,
                       state_count, city_count, state_gap, city_gap))
    return np.asarray(result, dtype=np.float32)
