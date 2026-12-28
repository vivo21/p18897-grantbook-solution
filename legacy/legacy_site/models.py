"""旧 Django 单体（SQLite）的模型定义：与 legacy/seed_legacy.py 生成的表一一对应。

只作现场对照，判分期不运行。注意旧模型把金额存成文本、状态存成自由文本、
余额存成可写缓存列 —— 这些正是本次重构要消灭的东西。
"""
from django.db import models


class LegacyFund(models.Model):
    id = models.IntegerField(primary_key=True)
    code = models.TextField(blank=True, null=True)
    name = models.TextField(blank=True, null=True)
    kind = models.TextField(blank=True, null=True)
    active = models.IntegerField(default=1)
    cached_balance_cents = models.IntegerField(default=0)

    class Meta:
        managed = False
        db_table = "legacy_funds"


class LegacyDonation(models.Model):
    id = models.IntegerField(primary_key=True)
    ext_ref = models.TextField(blank=True, null=True)
    fund_code = models.TextField(blank=True, null=True)
    donor = models.TextField(blank=True, null=True)
    amount_text = models.TextField(blank=True, null=True)
    received_text = models.TextField(blank=True, null=True)
    state = models.TextField(default="posted")

    class Meta:
        managed = False
        db_table = "legacy_donations"


class LegacyGrant(models.Model):
    id = models.IntegerField(primary_key=True)
    code = models.TextField(blank=True, null=True)
    fund_code = models.TextField(blank=True, null=True)
    awarded_cents = models.IntegerField(default=0)
    status = models.TextField(default="active")

    class Meta:
        managed = False
        db_table = "legacy_grants"


class LegacyPayout(models.Model):
    id = models.IntegerField(primary_key=True)
    ext_ref = models.TextField(blank=True, null=True)
    grant_code = models.TextField(blank=True, null=True)
    amount_cents = models.IntegerField(default=0)
    paid_text = models.TextField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = "legacy_payouts"
