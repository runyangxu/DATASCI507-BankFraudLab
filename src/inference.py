"""Score one transaction using the exact features and encoders of a model bundle."""

from dataclasses import dataclass
from datetime import datetime
import json
from typing import Iterable

import joblib
import numpy as np
import pyarrow as pa

from .data.dataset import TransactionStore
from .decision import decide
from .registry import ModelRegistry


@dataclass(frozen=True)
class TransactionEvent:
    user: int
    card: int
    timestamp: datetime
    amount: float
    payment_method: str
    mcc: int
    merchant_id: int
    merchant_city: str = ""
    merchant_state: str = ""
    declined: bool = False


PAYMENT_NAMES = {"online": "Online Transaction", "chip": "Chip Transaction", "swipe": "Swipe Transaction"}
EVENT_SCHEMA = pa.schema([
    ("row_id", pa.int64()), ("user", pa.int32()), ("card", pa.int32()),
    ("timestamp", pa.timestamp("ms")), ("amount", pa.float64()), ("use_chip", pa.string()),
    ("mcc", pa.int32()), ("merchant_id", pa.int64()), ("merchant_city", pa.string()),
    ("merchant_state", pa.string()), ("errors", pa.string()),
    ("split_id", pa.uint8()), ("target", pa.int8()),
])


class FraudPredictor:
    def __init__(self, registry: ModelRegistry, bundle_id=None):
        metadata = registry.best() if not bundle_id else None
        self.root, self.bundle = registry.get(bundle_id or metadata["id"])
        self.config = self.bundle["experiment"]
        self.encoders = json.loads((self.root / "encoders.json").read_text())
        self.vocabularies = {name: {value: index + 2 for index, value in enumerate(values)}
                             for name, values in self.encoders["categories"].items()}
        self.kind = self.config["model"]
        if self.kind == "logistic":
            self.model = joblib.load(self.root / "model.joblib")
        elif self.kind == "xgboost":
            from xgboost import Booster

            self.model = Booster()
            self.model.load_model(self.root / "model.ubj")
            self.model.set_param({"device": "cpu", "nthread": 1})
        else:
            self.model = self._load_neural()

    def _load_neural(self):
        import torch

        from .architectures.neural import model_factory

        weight = torch.load(self.root / "model.pt", map_location="cpu", weights_only=True)
        pretraining = None
        if weight["pretraining_config"] is not None:
            state = {key.removeprefix("encoder."): values for key, values in weight["state"].items()
                     if key.startswith("encoder.")}
            pretraining = {"config": weight["pretraining_config"], "encoder": state}
        model = model_factory(self.kind, self.bundle["numeric_width"], self.bundle["cardinalities"],
                              self.config["parameters"], pretraining)
        model.load_state_dict(weight["state"])
        return model.eval()

    def predict(self, transaction: TransactionEvent, history: Iterable[TransactionEvent]):
        events = [event for event in history if event.timestamp < transaction.timestamp
                  and event.user == transaction.user]
        events.append(transaction)
        rows = [
            {"row_id": index, "user": event.user, "card": event.card, "timestamp": event.timestamp,
             "amount": event.amount, "use_chip": PAYMENT_NAMES[event.payment_method],
             "mcc": event.mcc, "merchant_id": event.merchant_id, "merchant_city": event.merchant_city,
             "merchant_state": event.merchant_state, "errors": "observed decline" if event.declined else None,
             "split_id": 0, "target": None}
            for index, event in enumerate(events)
        ]
        store = TransactionStore.from_events(pa.Table.from_pylist(rows, schema=EVENT_SCHEMA),
                                             self.encoders, self.vocabularies)
        position = len(rows) - 1
        scope, length = self.config["scope"], self.config["length"]
        full = self.config["feature_set"] == "full"
        if self.kind in ("logistic", "xgboost"):
            numeric, categories = store.tabular(position, scope, limit=length, full=full)
            values = np.concatenate((numeric, categories)).astype(np.float32)[None, :]
            score = (self.model.predict_proba(values)[0, 1] if self.kind == "logistic"
                     else self.model.inplace_predict(values)[0])
        else:
            from .architectures.data import Examples
            from .architectures.neural import probabilities
            import torch

            sample = Examples(store, [position], self.bundle["representation"], scope, length, full)
            values, _ = sample[0]
            with torch.inference_mode():
                output = self.model(*(torch.from_numpy(value)[None, ...] for value in values))
                score = probabilities(output).item()
        thresholds = self.bundle["thresholds"]
        return {"score": float(score), "model_id": self.bundle["id"],
                "decision": decide(score, thresholds["review"], thresholds["hold"])}
