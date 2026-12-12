"""PyTorch data adapter backed by the shared transaction store."""

import numpy as np
from torch.utils.data import Dataset

from ..data.features import CURRENT_NUMERIC


class Examples(Dataset):
    def __init__(self, store, positions, representation, scope, length, full):
        self.store = store
        self.positions = positions
        self.representation = representation
        self.scope = scope
        self.length = length
        self.full = full

    def __len__(self):
        return len(self.positions)

    def __getitem__(self, index):
        position = self.positions[index]
        if self.representation == "tabular":
            numeric, categories = self.store.tabular(
                position, self.scope, limit=self.length, full=self.full, scale=True
            )
            numeric = np.nan_to_num(numeric, nan=0.0, posinf=0.0, neginf=0.0)
            history = numeric[len(CURRENT_NUMERIC):]
            history[:] = np.sign(history) * np.log1p(np.abs(history))
            values = (numeric, categories.astype(np.int64))
        elif self.representation == "sequential":
            numeric, categories, valid = self.store.sequence(position, self.scope, self.length, full=self.full)
            values = (np.nan_to_num(numeric, nan=0.0), categories.astype(np.int64), valid)
        else:
            tokens, valid = self.store.tokenized(position, self.scope, self.length, full=self.full)
            values = (tokens.astype(np.int64), valid)
        return values, np.float32(self.store.target[position])
