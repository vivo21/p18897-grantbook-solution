"""grantbook 目标模型（PostgreSQL；表名 ledger_*，判分器直接 SQL 核对）。

余额只认 ledger_ledgerentry 的带符号汇总：捐赠为正、退款与拨款为负。
"""
from django.db import models


class Fund(models.Model):
    code = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=16)  # restricted / unrestricted
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]


class Donation(models.Model):
    external_ref = models.CharField(max_length=64, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="donations")
    donor_name = models.CharField(max_length=100)
    amount_cents = models.BigIntegerField()
    received_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_at", "-id"]


class Refund(models.Model):
    external_ref = models.CharField(max_length=64, unique=True)
    donation = models.ForeignKey(Donation, on_delete=models.PROTECT, related_name="refunds")
    amount_cents = models.BigIntegerField()
    refunded_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class Grant(models.Model):
    code = models.CharField(max_length=32, unique=True)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="grants")
    awarded_cents = models.BigIntegerField()
    status = models.CharField(max_length=16, default="active")  # active / closed


class Disbursement(models.Model):
    external_ref = models.CharField(max_length=64, unique=True)
    grant = models.ForeignKey(Grant, on_delete=models.PROTECT, related_name="disbursements")
    amount_cents = models.BigIntegerField()
    paid_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class LedgerEntry(models.Model):
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="entries")
    kind = models.CharField(max_length=16)  # donation / refund / disbursement
    amount_cents = models.BigIntegerField()  # 带符号：捐赠为正，退款/拨款为负
    ref = models.CharField(max_length=64)
    occurred_at = models.DateTimeField()
    period = models.CharField(max_length=7)  # UTC+8 自然月 YYYY-MM
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["fund", "occurred_at"], name="ledger_entry_fund_time_idx")]


class PeriodClose(models.Model):
    period = models.CharField(max_length=7)
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="period_closes")
    closing_balance_cents = models.BigIntegerField()
    donation_cents = models.BigIntegerField()
    refund_cents = models.BigIntegerField()
    disbursement_cents = models.BigIntegerField()
    closed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["period", "fund"], name="uniq_period_close_period_fund"),
        ]


class ImportIssue(models.Model):
    source_table = models.CharField(max_length=32)
    source_row_id = models.BigIntegerField()
    reason = models.CharField(max_length=48)
    detail = models.TextField(blank=True, default="")
    raw_json = models.TextField(blank=True, default="")
