import csv
from datetime import datetime

from django import forms
from django.conf import settings
from django.db import IntegrityError
from django.shortcuts import get_object_or_404, redirect, render
from rest_framework import generics, status
from rest_framework.response import Response

from .models import Customer, Transaction
from .serializers import CustomerSerializer, TransactionSerializer
from .services import assess_transaction, registry, score_transaction


MODEL_ERROR = "An active model bundle is required. Ask the administrator to check Risk Administration."


class TransactionForm(forms.ModelForm):
    class Meta:
        model = Transaction
        fields = ("reference", "card", "timestamp", "amount", "payment_method", "mcc", "merchant_id",
                  "merchant_city", "merchant_state")
        widgets = {"timestamp": forms.DateTimeInput(attrs={"type": "datetime-local"},
                                                   format="%Y-%m-%dT%H:%M")}


def transaction_page(request):
    demo = settings.PUBLIC_DEMO
    initial = {
        "reference": "DEMO-1001", "card": 1, "timestamp": datetime(2019, 6, 10, 10, 15),
        "amount": "41.00", "payment_method": "chip", "mcc": 5411, "merchant_id": 12345,
        "merchant_city": "Gainesville", "merchant_state": "FL",
    } if demo else None
    form = TransactionForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            if demo:
                row = form.save(commit=False)
                risk = assess_transaction(row)
                return render(request, "transactions/detail.html", {"transaction": row, "risk": risk})
            row = score_transaction(**form.cleaned_data)
        except (LookupError, FileNotFoundError):
            form.add_error(None, MODEL_ERROR)
        except IntegrityError:
            form.add_error("reference", "This transaction reference already exists.")
        else:
            return redirect("transaction_detail", pk=row.pk)
    return render(request, "transactions/transaction.html", {"form": form})


def transaction_detail(request, pk):
    row = get_object_or_404(Transaction.objects.select_related("card", "risk"), pk=pk)
    return render(request, "transactions/detail.html", {"transaction": row, "risk": getattr(row, "risk", None)})


def customer_page(request, pk=None):
    customers = Customer.objects.order_by("name")
    customer = get_object_or_404(customers.prefetch_related("cards"), pk=pk) if pk is not None else None
    rows = (Transaction.objects.filter(card__customer=customer).select_related("card", "risk")
            .order_by("-timestamp")[:500]) if customer else ()
    return render(request, "transactions/customers.html",
                  {"customers": customers, "customer": customer, "transactions": rows})


def performance_page(request):
    models = registry()
    rows = []
    results = models.root.parent / "results" / "tables" / "benchmark" / "all_tasks.csv"
    if results.is_file():
        with results.open(newline="") as file:
            rows = list(csv.DictReader(file))
    return render(request, "transactions/performance.html", {"rows": rows, "bundles": models.entries()})


class TransactionList(generics.ListCreateAPIView):
    serializer_class = TransactionSerializer
    queryset = Transaction.objects.select_related("card", "risk").order_by("-timestamp")[:500]

    def create(self, request, *args, **kwargs):
        try:
            return super().create(request, *args, **kwargs)
        except (LookupError, FileNotFoundError):
            return Response({"detail": MODEL_ERROR}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except IntegrityError:
            return Response({"detail": "This transaction reference already exists."}, status=status.HTTP_409_CONFLICT)


class CustomerHistory(generics.RetrieveAPIView):
    serializer_class = CustomerSerializer
    queryset = Customer.objects.prefetch_related("cards__transactions__risk")
