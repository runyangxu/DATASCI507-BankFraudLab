from functools import lru_cache

from django.conf import settings
from django.db import transaction

from src.decision import decide
from src.inference import FraudPredictor, TransactionEvent
from src.registry import ModelRegistry

from .models import Customer, RiskPolicy, RiskRecord, Transaction


def registry():
    return ModelRegistry(settings.WORK_DIR / "models")


@lru_cache(maxsize=4)
def predictor_for(root, bundle_id):
    return FraudPredictor(ModelRegistry(root), bundle_id)


def event(row, customer_id, as_of):
    observed_decline = (row.declined and row.decline_observed_at is not None
                        and row.decline_observed_at < as_of)
    return TransactionEvent(customer_id, row.card_id, row.timestamp, float(row.amount),
                            row.payment_method, row.mcc, row.merchant_id,
                            row.merchant_city, row.merchant_state, observed_decline)


@transaction.atomic
def score_transaction(**values):
    row = Transaction(**values)
    Customer.objects.select_for_update().get(pk=row.card.customer_id)
    risk = assess_transaction(row)
    row.save()
    risk.transaction = row
    risk.save()
    return row


def assess_transaction(row):
    customer_id = row.card.customer_id
    policy = RiskPolicy.current()
    models = registry()
    bundle_id = policy.model_id or models.best()["id"]
    predictor = predictor_for(models.root, bundle_id)
    scope = predictor.config["scope"]
    history = Transaction.objects.filter(card__customer_id=customer_id, timestamp__lt=row.timestamp)
    if scope == "same_card":
        history = history.filter(card_id=row.card_id)
    elif scope == "other_card":
        history = history.exclude(card_id=row.card_id)
    elif scope == "current":
        history = history.none()
    history = list(history.order_by("-timestamp", "-pk")[:predictor.config["length"]])
    history.reverse()
    result = predictor.predict(event(row, customer_id, row.timestamp),
                               (event(old, customer_id, row.timestamp) for old in history))
    thresholds = predictor.bundle["thresholds"]
    review = policy.review_threshold if policy.review_threshold is not None else thresholds["review"]
    hold = policy.hold_threshold if policy.hold_threshold is not None else thresholds["hold"]
    return RiskRecord(model_id=result["model_id"], score=result["score"],
                      decision=decide(result["score"], review, hold),
                      review_threshold=review, hold_threshold=hold)
