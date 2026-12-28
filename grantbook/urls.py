"""grantbook 路由表（TASK.md §4 契约）。"""
from django.urls import path

from ledger import views

handler400 = "ledger.views.json_bad_request"
handler404 = "ledger.views.json_not_found"
handler500 = "ledger.views.json_server_error"

urlpatterns = [
    path("api/health", views.health),
    path("api/funds", views.funds_list),
    path("api/funds/<str:fund_code>", views.fund_detail),
    path("api/donations", views.donations_collection),
    path("api/donations/<int:donation_id>/refund", views.donation_refund),
    path("api/grants/<str:grant_code>/disbursements", views.grant_disbursements),
    path("api/periods/<str:period>/close", views.period_close),
    path("api/reports/ledger.csv", views.ledger_csv),
]
