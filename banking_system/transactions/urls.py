from django.urls import path

from . import views

urlpatterns = [
    path("", views.transaction_page, name="transaction"),
    path("transactions/<int:pk>/", views.transaction_detail, name="transaction_detail"),
    path("customers/", views.customer_page, name="customers"),
    path("customers/<int:pk>/", views.customer_page, name="customer_detail"),
    path("performance/", views.performance_page, name="performance"),
    path("api/transactions/", views.TransactionList.as_view(), name="api_transactions"),
    path("api/customers/<int:pk>/", views.CustomerHistory.as_view(), name="api_customer"),
]
