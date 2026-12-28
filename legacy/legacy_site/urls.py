"""旧单体的路由（判分期不启动）。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/funds", views.legacy_fund_list),
    path("api/funds/<str:code>", views.legacy_fund_detail),
    path("api/donations", views.legacy_donation_create),
    path("api/payouts", views.legacy_payout_create),
]
