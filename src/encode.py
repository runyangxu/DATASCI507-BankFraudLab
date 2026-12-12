"""Assemble tabular inputs and deterministic nested training budgets."""

import numpy as np


def training_subset(store, positions, fraction, seed):
    if not 0 < fraction <= 1:
        raise ValueError("Training fraction must be in (0, 1]")
    if fraction == 1:
        return positions
    # Stratified permutations keep budgets nested and stabilize fraud counts.
    random = np.random.default_rng(seed)
    labels = store.target[positions]
    parts = []
    for label in (0, 1):
        order = random.permutation(positions[labels == label])
        size = max(1, int(len(order) * fraction))
        parts.append(order[:size])
    return np.sort(np.concatenate(parts))


def tabular_matrix(store, positions, scope, length, full):
    category_count = len(store.category_fields(full))
    fields = store.feature_names(scope, full=full)
    matrix = np.empty((len(positions), len(fields)), dtype=np.float32)
    numeric_columns = len(fields) - category_count
    if scope == "current":
        matrix[:, :numeric_columns] = store.numeric[positions]
        matrix[:, numeric_columns:] = store.categories[positions, :category_count]
    else:
        for row, position in enumerate(positions):
            values, categories = store.tabular(position, scope, limit=length, full=full)
            matrix[row, :numeric_columns] = values
            matrix[row, numeric_columns:] = categories
            if row and row % 250_000 == 0:
                print(f"{scope}: encoded {row:,}/{len(positions):,} examples", flush=True)
    return matrix, numeric_columns, category_count
