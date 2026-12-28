"""grantbook 接口层（参考解）：薄视图，业务规则在 services。

统一错误体 {"detail": "<中文说明>"}；成功体为 JSON（CSV 除外）。
未预期异常也走 JSON：URLconf 注册了 handler400/404/500。
"""
import csv
import io
import json
import re
from datetime import date

from django.db import DataError, connection
from django.http import HttpResponse, JsonResponse

from . import services
from .errors import ApiError
from .util import CST, local_day_end_utc, local_day_start_utc

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_KIND_LABELS = {"donation": "捐赠", "refund": "退款", "disbursement": "拨款"}

# page 上界（10^12）与 page_size ≤ 100 保证 (page-1)*page_size 远小于 PostgreSQL OFFSET 的 int64 上限
_PAGE_MAX = 10 ** 12


def json_not_found(request, exception=None):
    return JsonResponse({"detail": "接口不存在"}, status=404)


def json_bad_request(request, exception=None):
    return JsonResponse({"detail": "请求无效"}, status=400)


def json_server_error(request):
    return JsonResponse({"detail": "服务器内部错误"}, status=500)


def _method_not_allowed():
    return JsonResponse({"detail": "方法不允许"}, status=405)


def _api(view):
    def wrapper(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except ApiError as exc:
            return JsonResponse({"detail": exc.detail}, status=exc.status)
        except DataError:
            # 数据库层拒绝的越界数据统一为 422 JSON（例如绕过上层校验的极端数值）
            return JsonResponse({"detail": "数据超出可表示范围"}, status=422)

    wrapper.__name__ = view.__name__
    wrapper.__doc__ = view.__doc__
    return wrapper


def _json_object(request):
    if not request.body:
        raise ApiError(400, "请求体不是有效的 JSON")
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise ApiError(400, "请求体不是有效的 JSON")
    if not isinstance(data, dict):
        raise ApiError(400, "请求体必须是 JSON 对象")
    return data


def _int_param(request, name, default, low, high, message):
    raw = request.GET.get(name)
    if raw is None or raw == "":
        return default
    if not re.fullmatch(r"-?\d+", raw):
        raise ApiError(422, message)
    value = int(raw)
    if value < low or (high is not None and value > high):
        raise ApiError(422, message)
    return value


@_api
def health(request):
    if request.method != "GET":
        return _method_not_allowed()
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
    except Exception:
        return JsonResponse({"status": "error", "database": "unavailable"}, status=503)
    return JsonResponse({"status": "ok", "database": "postgres"})


@_api
def funds_list(request):
    if request.method != "GET":
        return _method_not_allowed()
    active = None
    raw = request.GET.get("active")
    if raw is not None:
        if raw == "true":
            active = True
        elif raw == "false":
            active = False
        else:
            raise ApiError(422, "active 必须是 true 或 false")
    items = services.list_funds(active)
    return JsonResponse({"items": items, "total": len(items)})


@_api
def fund_detail(request, fund_code):
    if request.method != "GET":
        return _method_not_allowed()
    return JsonResponse(services.get_fund(fund_code))


@_api
def donations_collection(request):
    if request.method == "GET":
        page = _int_param(request, "page", 1, 1, _PAGE_MAX, "page 必须为正整数")
        page_size = _int_param(
            request, "page_size", 20, 1, 100, "page_size 必须在 1 到 100 之间"
        )
        fund_code = request.GET.get("fund_code")
        if fund_code == "":
            fund_code = None
        return JsonResponse(services.list_donations(fund_code, page, page_size))
    if request.method == "POST":
        body = _json_object(request)
        payload, status = services.create_donation(body)
        return JsonResponse(payload, status=status)
    return _method_not_allowed()


@_api
def donation_refund(request, donation_id):
    if request.method != "POST":
        return _method_not_allowed()
    body = _json_object(request)
    payload, status = services.create_refund(donation_id, body)
    return JsonResponse(payload, status=status)


@_api
def grant_disbursements(request, grant_code):
    if request.method != "POST":
        return _method_not_allowed()
    body = _json_object(request)
    payload, status = services.create_disbursement(grant_code, body)
    return JsonResponse(payload, status=status)


@_api
def period_close(request, period):
    if request.method != "POST":
        return _method_not_allowed()
    payload, status = services.close_period(period)
    return JsonResponse(payload, status=status)


def _date_param(request, name):
    raw = request.GET.get(name)
    if raw is None or raw == "":
        return None
    if not _DATE_RE.match(raw):
        raise ApiError(422, "%s 必须为 YYYY-MM-DD" % name)
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ApiError(422, "%s 必须为 YYYY-MM-DD" % name)


@_api
def ledger_csv(request):
    if request.method != "GET":
        return _method_not_allowed()
    fund_code = request.GET.get("fund_code")
    if fund_code == "":
        fund_code = None
    from_date = _date_param(request, "from")
    to_date = _date_param(request, "to")

    where = []
    params = []
    if fund_code is not None:
        where.append("f.code = %s")
        params.append(fund_code)
    if from_date is not None:
        # 本地日 0001-01-01 的 UTC 下界早于 Python datetime 可表示范围（年 0）→ 不设下界
        start = local_day_start_utc(from_date)
        if start is not None:
            where.append("e.occurred_at >= %s")
            params.append(start)
    if to_date is not None:
        # 闭区间上界 = 次日 00:00（UTC+8）= 当日 16:00Z；9999-12-31 也可表示
        where.append("e.occurred_at < %s")
        params.append(local_day_end_utc(to_date))
    sql = (
        "SELECT f.code, e.occurred_at, e.kind, e.amount_cents, e.ref "
        "FROM ledger_ledgerentry e JOIN ledger_fund f ON f.id = e.fund_id"
    )
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY e.occurred_at ASC, e.id ASC"

    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["基金编码", "发生日期", "类型", "金额(分)", "外部编号"])
    with connection.cursor() as cur:
        cur.execute(sql, params)
        for code, occurred_at, kind, amount_cents, ref in cur.fetchall():
            local_date = occurred_at.astimezone(CST).strftime("%Y-%m-%d")
            writer.writerow([code, local_date, _KIND_LABELS.get(kind, kind), amount_cents, ref])
    response = HttpResponse(buffer.getvalue().encode("utf-8"), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="ledger.csv"'
    return response
