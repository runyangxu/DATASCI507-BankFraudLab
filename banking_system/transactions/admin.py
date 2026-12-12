from django import forms
from django.contrib import admin
from django.utils import timezone

from .models import Card, Customer, RiskPolicy, RiskRecord, Transaction
from .services import registry


class RiskPolicyForm(forms.ModelForm):
    model_id = forms.ChoiceField(required=False)

    class Meta:
        model = RiskPolicy
        fields = ("model_id", "review_threshold", "hold_threshold")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["model_id"].choices = [
            ("", "Use the best 2017 validation AP"),
            *((entry["id"], f"{entry['id']} ({entry['validation_ap']:.5f} AP)")
              for entry in registry().entries() if not entry["experiment"].get("validation_only")),
        ]


@admin.register(RiskPolicy)
class RiskPolicyAdmin(admin.ModelAdmin):
    form = RiskPolicyForm

    def has_add_permission(self, request):
        return not RiskPolicy.objects.exists() and super().has_add_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        obj.pk = 1
        super().save_model(request, obj, form, change)


@admin.register(RiskRecord)
class RiskRecordAdmin(admin.ModelAdmin):
    list_display = ("transaction", "model_id", "score", "decision", "scored_at")
    list_filter = ("decision", "model_id")
    readonly_fields = ("transaction", "model_id", "score", "decision", "review_threshold",
                       "hold_threshold", "scored_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ("reference", "card", "timestamp", "amount", "declined")
    search_fields = ("reference", "card__reference", "merchant_city")
    readonly_fields = ("reference", "card", "timestamp", "amount", "payment_method", "mcc",
                       "merchant_id", "merchant_city", "merchant_state", "decline_observed_at")

    def has_add_permission(self, request):
        return False

    def save_model(self, request, obj, form, change):
        if "declined" in form.changed_data:
            obj.decline_observed_at = timezone.now() if obj.declined else None
        super().save_model(request, obj, form, change)


admin.site.register(Customer)
admin.site.register(Card)
