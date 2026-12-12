"""Build one memory-mappable transaction store and load each representation."""

import json
from pathlib import Path
import tempfile

import duckdb
import numpy as np

from .download import REVISION
from .features import CURRENT_NUMERIC, FULL_CATEGORIES, STRICT_CATEGORIES, register_features
from .history import GEO_HISTORY_NAMES, HISTORY_NAMES, HistoryIndex, build_indexes

METADATA = {
    "row_id": "row_id", "user": "user_key", "card": "card_key", "time_ms": "time_ms",
    "merchant": "merchant_key", "city": "city_key", "state": "state_key",
    "split": "split_id", "target": "target", "decline": "prior_decline_observation",
}
NUMERIC_EDGES = (0.0625, 0.125, 0.1875, 0.25, 0.3125, 0.375, 0.4375, 0.5,
                 0.5625, 0.625, 0.6875, 0.75, 0.8125, 0.875, 0.9375)
FORMAT_VERSION = 1


def _fit_encoders(db):
    dictionaries = {}
    joins = []
    category_columns = []
    for field in FULL_CATEGORIES:
        db.execute(f"""
            CREATE TEMP TABLE vocab_{field} AS
            SELECT value, row_number() OVER (ORDER BY value)::INTEGER + 1 AS token
            FROM (SELECT DISTINCT "{field}" AS value FROM feature_rows
                  WHERE split_id = 1 AND target >= 0 AND "{field}" IS NOT NULL)
        """)
        dictionaries[field] = [value for (value,) in db.execute(
            f"SELECT value FROM vocab_{field} ORDER BY token"
        ).fetchall()]
        joins.append(f'LEFT JOIN vocab_{field} ON feature_rows."{field}" = vocab_{field}.value')
        category_columns.append(f"coalesce(vocab_{field}.token, 1) AS {field}")

    estimates = []
    for field in CURRENT_NUMERIC:
        estimates.extend((f'avg("{field}")', f'stddev_pop("{field}")',
                          f'approx_quantile("{field}", {list(NUMERIC_EDGES)})'))
    result = db.execute(f"""
        SELECT {", ".join(estimates)} FROM feature_rows
        WHERE split_id = 1 AND target >= 0 AND hash(row_id) % 16 = 0
    """).fetchone()
    numeric = {}
    for index, field in enumerate(CURRENT_NUMERIC):
        mean, std, edges = result[index * 3:index * 3 + 3]
        if edges is None:
            raise ValueError("Training encoder sample is empty")
        numeric[field] = {"mean": float(mean), "scale": float(std or 1),
                          "edges": [float(edge) for edge in np.unique(edges)]}
    encoder = {
        "fitted_on": "eligible train rows only; numeric estimates use hash(row_id) % 16 = 0",
        "pad": 0,
        "unknown_or_missing": 1,
        "numeric": numeric,
        "categories": dictionaries,
    }
    return encoder, ", ".join(category_columns), " ".join(joins)


def build_dataset(db, output):
    if output.exists():
        manifest = json.loads((output / "manifest.json").read_text())
        if manifest["format"] != FORMAT_VERSION or manifest["revision"] != REVISION:
            raise ValueError(f"Existing dataset has a different schema or revision at {output}")
        print(f"Reusing existing dataset at {output}", flush=True)
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    register_features(db)
    print("Fitting encoders on the 2012–2016 training cohort", flush=True)
    encoder, selected_categories, joins = _fit_encoders(db)
    row_count = db.execute("SELECT count(*) FROM feature_rows").fetchone()[0]

    with tempfile.TemporaryDirectory(prefix=".cardhistory-", dir=output.parent) as stage:
        root = Path(stage) / "dataset"
        root.mkdir()
        meta = db.execute(f"""
            SELECT {", ".join(METADATA.values())} FROM feature_rows ORDER BY row_id
        """).fetchnumpy()
        for name, sql_name in METADATA.items():
            array = meta[sql_name]
            if np.ma.isMaskedArray(array) and array.mask.any():
                raise ValueError(f"Missing required lookup column {name}")
            np.save(root / f"{name}.npy", np.asarray(array))
        print(f"Building card and user indexes for {row_count:,} events", flush=True)
        build_indexes(root, meta["user_key"], meta["card_key"], meta["time_ms"])
        del meta

        print("Writing numeric features and encoded categories", flush=True)
        casts = ", ".join(f'"{field}"::FLOAT AS "{field}"' for field in CURRENT_NUMERIC)
        numeric = db.execute(f"SELECT {casts} FROM feature_rows ORDER BY row_id").fetch_record_batch(131_072)
        _save_matrix(root / "numeric.npy", row_count, numeric, len(CURRENT_NUMERIC), np.float32)
        print("Numeric features written; encoding categorical features", flush=True)
        categories = db.execute(f"""
            SELECT {selected_categories}
            FROM feature_rows {joins}
            ORDER BY row_id
        """).fetch_record_batch(131_072)
        _save_matrix(root / "categories.npy", row_count, categories, len(FULL_CATEGORIES), np.int32)
        manifest = {"format": FORMAT_VERSION, "revision": REVISION, "observed_rows": row_count,
                    "numeric_columns": list(CURRENT_NUMERIC), "category_columns": list(FULL_CATEGORIES),
                    "source_columns_unavailable": ["merchant_zip"]}
        (root / "encoders.json").write_text(json.dumps(encoder, indent=2) + "\n")
        (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        root.rename(output)


def _save_matrix(path, row_count, batches, width, dtype):
    # Write sequentially so a filesystem write error is surfaced by Python and
    # an entire wide column cannot fault while writing a shared-file mapping.
    written = 0
    with path.open("wb") as output:
        np.lib.format.write_array_header_2_0(output, {
            "descr": np.dtype(dtype).str, "fortran_order": False, "shape": (row_count, width),
        })
        for batch in batches:
            matrix = np.column_stack([column.to_numpy(zero_copy_only=False) for column in batch.columns])
            np.asarray(matrix, dtype=dtype, order="C").tofile(output)
            written += len(matrix)
    if written != row_count:
        raise ValueError(f"Expected {row_count} rows in {path.name}; got {written}")


class TransactionStore:
    """Shared feature data, metadata, and indexes for all benchmark tasks."""

    def __init__(self, root):
        self.root = Path(root)
        self.manifest = json.loads((self.root / "manifest.json").read_text())
        if self.manifest["format"] != FORMAT_VERSION:
            raise ValueError("Unsupported transaction-store format")
        self.encoders = json.loads((self.root / "encoders.json").read_text())
        for field in (*METADATA, "numeric", "categories"):
            setattr(self, field, np.load(self.root / f"{field}.npy", mmap_mode="r"))
        self.history = HistoryIndex(self.root, self.user, self.card, self.time_ms)
        self._configure_encoders()

    @classmethod
    def from_events(cls, events, encoders, vocabularies):
        """Build the same feature representation from a small online event batch."""
        result = cls.__new__(cls)
        result.encoders = encoders
        result._configure_encoders()
        with duckdb.connect(config={"threads": 1}) as db:
            db.register("event_stream", events)
            register_features(db)
            columns = db.execute("SELECT * FROM feature_rows ORDER BY row_id").fetchnumpy()
        for name, alias in METADATA.items():
            setattr(result, name, np.asarray(columns[alias]))
        result.numeric = np.column_stack([
            np.ma.asarray(columns[name], dtype=np.float32).filled(np.nan) for name in CURRENT_NUMERIC
        ])
        result.categories = np.column_stack([
            [vocabularies[name].get(value, 1) for value in columns[name].tolist()]
            for name in FULL_CATEGORIES
        ]).astype(np.int32)
        result.history = HistoryIndex(None, result.user, result.card, result.time_ms)
        return result

    def _configure_encoders(self):
        settings = self.encoders["numeric"]
        self._means = np.asarray([settings[name]["mean"] for name in CURRENT_NUMERIC], dtype=np.float32)
        self._scales = np.asarray([settings[name]["scale"] for name in CURRENT_NUMERIC], dtype=np.float32)
        self._edges = [np.asarray(settings[name]["edges"], dtype=np.float32) for name in CURRENT_NUMERIC]

    def positions(self, split_id, *, supervised=True):
        mask = self.split == split_id
        if supervised:
            mask &= self.target >= 0
        return np.flatnonzero(mask)

    @staticmethod
    def category_fields(full=False):
        return FULL_CATEGORIES if full else STRICT_CATEGORIES

    def feature_names(self, scope, *, full=False):
        fields = CURRENT_NUMERIC
        if scope != "current":
            fields += HISTORY_NAMES
            if full:
                fields += GEO_HISTORY_NAMES
        return fields + self.category_fields(full)

    def tabular(self, position, scope, *, limit=None, full=False, scale=False):
        from .history import context_stats

        numeric = self.numeric[position]
        if scale:
            numeric = (numeric - self._means) / self._scales
        if scope != "current":
            history = self.history.prior(position, scope, limit)
            numeric = np.concatenate((numeric, context_stats(self, position, history, full)))
        category_count = len(self.category_fields(full))
        return numeric, self.categories[position, :category_count]

    def sequence(self, position, scope, length, *, full=False, scale=True):
        positions, mask = self._sequence_positions(position, scope, length)
        category_count = len(self.category_fields(full))
        numeric = np.zeros((length + 1, self.numeric.shape[1]), dtype=np.float32)
        categories = np.zeros((length + 1, category_count), dtype=np.int32)
        values = self.numeric[positions]
        if scale:
            values = (values - self._means) / self._scales
        numeric[mask] = values
        categories[mask] = self.categories[positions, :category_count]
        return numeric, categories, mask

    def tokenized(self, position, scope, length, *, full=False, min_history_split=None):
        positions, mask = self._sequence_positions(position, scope, length, min_history_split)
        category_count = len(self.category_fields(full))
        tokens = np.zeros((length + 1, len(CURRENT_NUMERIC) + category_count), dtype=np.int32)
        numeric = self.numeric[positions]
        for index, edges in enumerate(self._edges):
            values = numeric[:, index]
            tokens[mask, index] = np.where(np.isfinite(values), edges.searchsorted(values, side="right") + 2, 1)
        tokens[mask, len(CURRENT_NUMERIC):] = self.categories[positions, :category_count]
        return tokens, mask

    def token_cardinalities(self, full=False):
        return ([len(edges) + 3 for edges in self._edges]
                + [len(self.encoders["categories"][name]) + 2 for name in self.category_fields(full)])

    def _sequence_positions(self, position, scope, length, min_history_split=None):
        if length <= 0:
            raise ValueError("History length must be positive")
        prior = self.history.prior(position, scope, length)
        if min_history_split is not None:
            prior = prior[self.split[prior] >= min_history_split]
        positions = np.append(prior, position)
        mask = np.arange(length + 1) >= length + 1 - len(positions)
        return positions, mask
