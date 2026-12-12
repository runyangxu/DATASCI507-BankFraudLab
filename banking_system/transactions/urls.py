from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.urls import path

from . import views

page = (lambda view: view) if settings.PUBLIC_DEMO else login_required

urlpatterns = [
    path("", page(views.transaction_page), name="transaction"),
    path("transactions/<int:pk>/", page(views.transaction_detail), name="transaction_detail"),
    path("customers/", page(views.customer_page), name="customers"),
    path("customers/<int:pk>/", page(views.customer_page), name="customer_detail"),
    path("performance/", page(views.performance_page), name="performance"),
]

if not settings.PUBLIC_DEMO:
    urlpatterns += [
        path("api/transactions/", views.TransactionList.as_view(), name="api_transactions"),
        path("api/customers/<int:pk>/", views.CustomerHistory.as_view(), name="api_customer"),
    ]
