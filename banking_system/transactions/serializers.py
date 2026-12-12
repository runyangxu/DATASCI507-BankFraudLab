from rest_framework import serializers

from .models import Card, Customer, RiskRecord, Transaction
from .services import score_transaction


class RiskSerializer(serializers.ModelSerializer):
    class Meta:
        model = RiskRecord
        fields = ("model_id", "score", "decision", "review_threshold", "hold_threshold", "scored_at")


class TransactionSerializer(serializers.ModelSerializer):
    risk = RiskSerializer(read_only=True)

    class Meta:
        model = Transaction
        fields = ("id", "reference", "card", "timestamp", "amount", "payment_method", "mcc",
                  "merchant_id", "merchant_city", "merchant_state", "declined", "risk")
        read_only_fields = ("id", "declined", "risk")

    def create(self, validated_data):
        return score_transaction(**validated_data)


class CardSerializer(serializers.ModelSerializer):
    transactions = TransactionSerializer(many=True, read_only=True)

    class Meta:
        model = Card
        fields = ("id", "reference", "transactions")


class CustomerSerializer(serializers.ModelSerializer):
    cards = CardSerializer(many=True, read_only=True)

    class Meta:
        model = Customer
        fields = ("id", "name", "cards")
