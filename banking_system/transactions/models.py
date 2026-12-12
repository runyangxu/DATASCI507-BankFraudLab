from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Customer(models.Model):
    name = models.CharField(max_length=160)

    def __str__(self):
        return self.name


class Card(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="cards")
    reference = models.CharField(max_length=60, unique=True)

    def __str__(self):
        return self.reference


class Transaction(models.Model):
    class Payment(models.TextChoices):
        ONLINE = "online", "Online"
        CHIP = "chip", "Chip"
        SWIPE = "swipe", "Swipe"

    card = models.ForeignKey(Card, on_delete=models.PROTECT, related_name="transactions")
    reference = models.CharField(max_length=80, unique=True)
    timestamp = models.DateTimeField()
    amount = models.DecimalField(max_digits=13, decimal_places=2)
    payment_method = models.CharField(max_length=6, choices=Payment.choices)
    mcc = models.PositiveSmallIntegerField(validators=[MaxValueValidator(9999)])
    merchant_id = models.BigIntegerField()
    merchant_city = models.CharField(max_length=100, blank=True)
    merchant_state = models.CharField(max_length=100, blank=True)
    declined = models.BooleanField(default=False)
    decline_observed_at = models.DateTimeField(null=True, blank=True,
                                              help_text="When the decline became available to scoring.")

    class Meta:
        indexes = [models.Index(fields=["card", "timestamp"])]


class RiskPolicy(models.Model):
    model_id = models.CharField(max_length=96, blank=True)
    review_threshold = models.FloatField(null=True, blank=True,
                                         validators=[MinValueValidator(0.0), MaxValueValidator(1.0)])
    hold_threshold = models.FloatField(null=True, blank=True,
                                       validators=[MinValueValidator(0.0), MaxValueValidator(1.0)])
    updated = models.DateTimeField(auto_now=True)

    def clean(self):
        if (self.review_threshold is None) != (self.hold_threshold is None):
            raise ValidationError("Set both thresholds or leave both blank to use the selected model's defaults.")
        if (self.review_threshold is not None and self.hold_threshold is not None
                and self.review_threshold > self.hold_threshold):
            raise ValidationError("Review threshold must not exceed the hold threshold.")

    @classmethod
    def current(cls):
        return cls.objects.filter(pk=1).first() or cls(pk=1)


class RiskRecord(models.Model):
    transaction = models.OneToOneField(Transaction, on_delete=models.PROTECT, related_name="risk")
    model_id = models.CharField(max_length=96)
    score = models.FloatField()
    decision = models.CharField(max_length=7, choices=[(value, value) for value in ("APPROVE", "REVIEW", "HOLD")])
    review_threshold = models.FloatField()
    hold_threshold = models.FloatField()
    scored_at = models.DateTimeField(auto_now_add=True)
