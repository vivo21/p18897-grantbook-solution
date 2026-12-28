"""旧 Django 单体的胖视图（只读对照，判分期不启动）。

这里记录了重构前线上真实存在的五个毛病：
1. 基金余额读 cached_balance_cents 缓存列（与流水对不上）；
2. 捐赠金额用 float 解析，金额文本里带 $ / 逗号 / 括号就出错；
3. 没有幂等，重复提交会重复入账；
4. 支出只校验单笔 <= 授予额，不扣减已支出；
5. 列表页逐行查库（N+1），一页 20 条要几十条 SQL。

新系统的接口契约以仓库根目录 TASK.md 为准；本文件只用于解释旧行为从哪里来。
"""
import json

from django.db import connection
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt

from .models import LegacyDonation, LegacyFund, LegacyGrant, LegacyPayout


def legacy_fund_list(request):
    # 直接读脏缓存列，不做账实核对
    rows = [{"code": f.code, "balance_cents": f.cached_balance_cents} for f in LegacyFund.objects.all()]
    return HttpResponse(json.dumps(rows), content_type="application/json")


@csrf_exempt
def legacy_donation_create(request):
    payload = json.loads(request.body.decode("utf-8"))
    amount = int(float(payload["amount_text"].replace("$", "").replace(",", "")) * 100)
    fund_code = payload["fund_code"]
    # 重复 ext_ref 不检查，直接插入
    LegacyDonation.objects.create(
        ext_ref=payload.get("ext_ref"),
        fund_code=fund_code,
        donor=payload.get("donor"),
        amount_text=payload["amount_text"],
        received_text=payload.get("received_text"),
        state="posted",
    )
    return HttpResponse(json.dumps({"ok": True}), content_type="application/json")


@csrf_exempt
def legacy_payout_create(request):
    payload = json.loads(request.body.decode("utf-8"))
    grant = LegacyGrant.objects.filter(code=payload["grant_code"]).first()
    # 只和授予额比单笔，不扣已支出
    if grant is None or payload["amount_cents"] > grant.awarded_cents:
        return HttpResponse(status=400)
    LegacyPayout.objects.create(
        ext_ref=payload.get("ext_ref"),
        grant_code=grant.code,
        amount_cents=payload["amount_cents"],
        paid_text=payload.get("paid_text"),
    )
    return HttpResponse(json.dumps({"ok": True}), content_type="application/json")


def legacy_fund_detail(request, code):
    fund = LegacyFund.objects.filter(code=code).first()
    if fund is None:
        return HttpResponse(status=404)
    # 逐行查流水聚合：典型 N+1
    donations = LegacyDonation.objects.filter(fund_code=code, state="posted")
    total = 0
    for d in donations:
        try:
            total += int(float(d.amount_text.replace("$", "").replace(",", "")) * 100)
        except (TypeError, ValueError):
            pass
    conn = connection
    return HttpResponse(
        json.dumps({"code": fund.code, "balance_cents": fund.cached_balance_cents, "recomputed": total}),
        content_type="application/json",
    )
