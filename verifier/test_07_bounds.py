"""e 组（4 例）：合法极值输入不产生 HTML 500 —— CSV 日期极值、金额/页号整数上界、bigint 上限与累计溢出、API 时间戳极值。"""
import csv
import io
import re

import harness as H

MAX_INT64 = 9223372036854775807


def test_e1_csv_date_bounds_extremes_are_safe():
    total = H.scalar("SELECT count(*) FROM ledger_ledgerentry")
    for query in (
        "",
        "?from=0001-01-01",
        "?to=9999-12-31",
        "?from=0001-01-01&to=9999-12-31",
        "?from=0001-01-02",
        "?to=9999-12-30",
    ):
        r = H.get("/api/reports/ledger.csv" + query)
        assert r.status == 200, (query, r)
        assert r.header("Content-Type").startswith("text/csv"), (query, r.header("Content-Type"))
        rows = list(csv.reader(io.StringIO(r.text)))
        assert rows[0] == ["基金编码", "发生日期", "类型", "金额(分)", "外部编号"], (query, rows[:1])
        assert len(rows) - 1 == total, (query, len(rows) - 1, total)

    # 可控空结果：只有表头，仍是 200 CSV
    for query in ("?from=9999-12-31", "?to=0001-01-01", "?from=2035-01-01&to=2035-01-31"):
        r = H.get("/api/reports/ledger.csv" + query)
        assert r.status == 200, (query, r)
        assert len(list(csv.reader(io.StringIO(r.text)))) == 1, (query, r.text[:120])

    # 非法格式 / 不存在的日期仍是 422 JSON（不是 HTML）
    for query, detail in (
        ("from=2026-02-30", "from 必须为 YYYY-MM-DD"),
        ("to=2026-13-01", "to 必须为 YYYY-MM-DD"),
        ("from=0000-12-31", "from 必须为 YYYY-MM-DD"),
        ("to=0000-12-31", "to 必须为 YYYY-MM-DD"),
        ("from=2026-6-1", "from 必须为 YYYY-MM-DD"),
    ):
        r = H.get("/api/reports/ledger.csv?" + query)
        assert r.status == 422 and r.json == {"detail": detail}, (query, r)


def test_e2_amount_and_page_upper_bounds_are_json_422():
    base = {"fund_code": "F-HOPE", "donor_name": "越界人", "received_at": "2029-02-01T10:00:00+08:00"}
    for i, amount in enumerate((10 ** 20, 2 ** 63, 2 ** 63 + 5), start=1):
        body = dict(base)
        body["external_ref"] = "e2-ref-%d" % i
        body["amount_cents"] = amount
        r = H.post("/api/donations", body)
        assert r.status == 422 and r.json == {"detail": "amount_cents 必须为正整数"}, (amount, r)
        assert H.scalar(
            "SELECT count(*) FROM ledger_donation WHERE external_ref=%s", ("e2-ref-%d" % i,)
        ) == 0

    # 退款与拨款的越界金额同样 422、不落库
    r = H.post(
        "/api/donations",
        {
            "external_ref": "e2-don",
            "fund_code": "F-HOPE",
            "donor_name": "越界人",
            "amount_cents": 100,
            "received_at": "2029-02-01T10:00:00+08:00",
        },
    )
    assert r.status == 201, r
    did = r.json["id"]
    r = H.post(
        "/api/donations/%d/refund" % did,
        {"external_ref": "e2-r", "amount_cents": 10 ** 20, "refunded_at": "2029-02-02T10:00:00+08:00"},
    )
    assert r.status == 422 and r.json == {"detail": "amount_cents 必须为正整数"}, r
    r = H.post(
        "/api/grants/G-OPEN/disbursements",
        {"external_ref": "e2-d", "amount_cents": 10 ** 20, "paid_at": "2029-02-02T10:00:00+08:00"},
    )
    assert r.status == 422 and r.json == {"detail": "amount_cents 必须为正整数"}, r
    assert H.scalar("SELECT count(*) FROM ledger_refund WHERE external_ref='e2-r'") == 0
    assert H.scalar("SELECT count(*) FROM ledger_disbursement WHERE external_ref='e2-d'") == 0

    # page / page_size 上界：超出 422 JSON；page=10^11、10^12 仍是 200 JSON 空页
    for query, detail in (
        ("page=99999999999999999999", "page 必须为正整数"),
        ("page=1000000000001", "page 必须为正整数"),
        ("page=9223372036854775808", "page 必须为正整数"),
        ("page_size=100000000000000000000", "page_size 必须在 1 到 100 之间"),
        ("page_size=101", "page_size 必须在 1 到 100 之间"),
        ("page=1000000000000&page_size=1000", "page_size 必须在 1 到 100 之间"),
    ):
        r = H.get("/api/donations?" + query)
        assert r.status == 422 and r.json == {"detail": detail}, (query, r)
    total = H.scalar("SELECT count(*) FROM ledger_donation")
    for query in ("page=99999999999", "page=1000000000000", "page=1000000000000&page_size=100"):
        r = H.get("/api/donations?" + query)
        assert r.status == 200 and r.json is not None, (query, r)
        assert r.json["items"] == [] and r.json["total"] == total, (query, r.json)


def test_e3_bigint_max_and_cumulative_overflow_are_consistent():
    before = H.fund("F-HOPE").json["balance_cents"]
    r = H.post(
        "/api/donations",
        {
            "external_ref": "e3-max-1",
            "fund_code": "F-HOPE",
            "donor_name": "大额人",
            "amount_cents": MAX_INT64,
            "received_at": "2029-03-01T10:00:00+08:00",
        },
    )
    assert r.status == 201 and r.json["amount_cents"] == MAX_INT64, r
    # 单笔 bigint 上限入账后：基金列表与详情都正常返回 JSON，数值准确
    r = H.get("/api/funds")
    assert r.status == 200, r
    by_code = {i["code"]: i for i in r.json["items"]}
    assert by_code["F-HOPE"]["balance_cents"] == before + MAX_INT64
    r = H.fund("F-HOPE")
    assert r.status == 200 and r.json["balance_cents"] == before + MAX_INT64, r

    # 第二笔上限金额：累计超过 int64（2*MAX），读取仍正常（聚合走 numeric）
    r = H.post(
        "/api/donations",
        {
            "external_ref": "e3-max-2",
            "fund_code": "F-HOPE",
            "donor_name": "大额人",
            "amount_cents": MAX_INT64,
            "received_at": "2029-03-02T10:00:00+08:00",
        },
    )
    assert r.status == 201, r
    expected = before + 2 * MAX_INT64
    r = H.get("/api/funds")
    assert r.status == 200, r
    by_code = {i["code"]: i for i in r.json["items"]}
    assert by_code["F-HOPE"]["balance_cents"] == expected, by_code["F-HOPE"]
    assert by_code["F-HOPE"]["donation_cents"] == H.scalar(
        "SELECT COALESCE(SUM(d.amount_cents),0) FROM ledger_donation d JOIN ledger_fund f ON f.id=d.fund_id WHERE f.code='F-HOPE'"
    )
    r = H.fund("F-HOPE")
    assert r.status == 200 and r.json["balance_cents"] == expected, r

    # 期间关账：快照列 numeric(40,0)，能容纳超过 int64 的期末余额与本期发生额
    r = H.post("/api/periods/2029-03/close", {})
    assert r.status == 201, r
    snaps = {s["fund_code"]: s for s in r.json["snapshots"]}
    hope = snaps["F-HOPE"]
    assert hope["closing_balance_cents"] == expected, hope
    assert hope["donation_cents"] == 2 * MAX_INT64, hope
    assert hope["refund_cents"] == 0 and hope["disbursement_cents"] == 0, hope
    closed = H.fetchone(
        "SELECT pc.closing_balance_cents, pc.donation_cents FROM ledger_periodclose pc "
        "JOIN ledger_fund f ON f.id=pc.fund_id WHERE pc.period='2029-03' AND f.code='F-HOPE'"
    )
    assert int(closed[0]) == expected and int(closed[1]) == 2 * MAX_INT64, closed

    # 重放关账返回同一份大数快照；读取仍正常
    r = H.post("/api/periods/2029-03/close", {})
    assert r.status == 200 and r.json["replayed"] is True, r
    assert {s["fund_code"]: s for s in r.json["snapshots"]}["F-HOPE"] == hope
    r = H.get("/api/funds")
    assert r.status == 200 and {i["code"]: i for i in r.json["items"]}["F-HOPE"]["balance_cents"] == expected


API_TIME_ERROR = "必须是包含时区的 ISO8601 时间"


def test_e4_api_extreme_timestamps_are_422_json_not_500():
    """格式合法、但换算成 UTC 或 UTC+8 会计期间后落到年 0 / 10000 的 API 时间戳：
    必须 422 JSON（字段错误文案）、不落库、不 500；可表示的边界时间必须 201 且期间/输出正确。"""
    rejected = [
        "0001-01-01T00:00:00+08:00",  # UTC 落到年 0
        "0001-01-01T00:00:00+05:00",  # UTC 落到年 0
        "9999-12-31T23:59:59-08:00",  # UTC 落到年 10000
        "9999-12-31T23:59:59Z",       # UTC+8 会计期间落到年 10000
        "9999-12-31T16:00:00Z",       # UTC+8 次日 00:00 → 年 10000
    ]
    for i, ts in enumerate(rejected, start=1):
        ref = "e4-bad-%d" % i
        r = H.post(
            "/api/donations",
            {
                "external_ref": ref,
                "fund_code": "F-HOPE",
                "donor_name": "极值时间人",
                "amount_cents": 100,
                "received_at": ts,
            },
        )
        assert r.status == 422, (ts, r)
        assert r.json == {"detail": "received_at " + API_TIME_ERROR}, (ts, r)
        assert H.scalar("SELECT count(*) FROM ledger_donation WHERE external_ref=%s", (ref,)) == 0, ts
        assert H.scalar("SELECT count(*) FROM ledger_ledgerentry WHERE ref=%s", (ref,)) == 0, ts

    accepted = [
        ("e4-min-z", "0001-01-01T00:00:00Z", "0001-01-01T00:00:00Z", "0001-01"),
        ("e4-min-local", "0001-01-01T07:59:59Z", "0001-01-01T07:59:59Z", "0001-01"),
        ("e4-max-z", "9999-12-31T15:59:59Z", "9999-12-31T15:59:59Z", "9999-12"),
        ("e4-max-local", "9999-12-31T10:00:00+08:00", "9999-12-31T02:00:00Z", "9999-12"),
    ]
    for ref, ts, want_utc, want_period in accepted:
        r = H.post(
            "/api/donations",
            {
                "external_ref": ref,
                "fund_code": "F-HOPE",
                "donor_name": "极值时间人",
                "amount_cents": 100,
                "received_at": ts,
            },
        )
        assert r.status == 201, (ts, r)
        assert r.json["received_at"] == want_utc, (ts, r.json)
        assert H.scalar("SELECT period FROM ledger_ledgerentry WHERE ref=%s AND kind='donation'", (ref,)) == want_period, ts

    # 读取（列表 / 基金）不因年 1 或年 9999 的记录崩溃，JSON 时间格式规范
    r = H.get("/api/donations?fund_code=F-HOPE&page=1&page_size=5")
    assert r.status == 200, r
    top = [(x["external_ref"], x["received_at"]) for x in r.json["items"]]
    assert top[0] == ("e4-max-z", "9999-12-31T15:59:59Z"), top
    assert ("e4-max-local", "9999-12-31T02:00:00Z") in top, top
    r = H.get("/api/funds/F-HOPE")
    assert r.status == 200 and r.json["balance_cents"] == H.db_balance("F-HOPE"), r

    # 退款与拨款的极值时间同样 422 JSON、不落库；可表示的边界 201
    r = H.post(
        "/api/donations",
        {
            "external_ref": "e4-don",
            "fund_code": "F-HOPE",
            "donor_name": "极值时间人",
            "amount_cents": 1000,
            "received_at": "2029-05-01T10:00:00+08:00",
        },
    )
    assert r.status == 201, r
    did = r.json["id"]
    for i, ts in enumerate(["0001-01-01T00:00:00+08:00", "9999-12-31T23:59:59Z"], start=1):
        ref = "e4-bad-r%d" % i
        r = H.post(
            "/api/donations/%d/refund" % did,
            {"external_ref": ref, "amount_cents": 10, "refunded_at": ts},
        )
        assert r.status == 422 and r.json == {"detail": "refunded_at " + API_TIME_ERROR}, (ts, r)
        assert H.scalar("SELECT count(*) FROM ledger_refund WHERE external_ref=%s", (ref,)) == 0, ts
    r = H.post(
        "/api/donations/%d/refund" % did,
        {"external_ref": "e4-r-min", "amount_cents": 10, "refunded_at": "0001-01-01T00:00:00Z"},
    )
    assert r.status == 201 and r.json["refunded_at"] == "0001-01-01T00:00:00Z", r
    assert H.scalar("SELECT period FROM ledger_ledgerentry WHERE ref='e4-r-min' AND kind='refund'") == "0001-01"

    for i, ts in enumerate(["0001-01-01T00:00:00+08:00", "9999-12-31T23:59:59Z"], start=1):
        ref = "e4-bad-d%d" % i
        r = H.post(
            "/api/grants/G-OPEN/disbursements",
            {"external_ref": ref, "amount_cents": 1, "paid_at": ts},
        )
        assert r.status == 422 and r.json == {"detail": "paid_at " + API_TIME_ERROR}, (ts, r)
        assert H.scalar("SELECT count(*) FROM ledger_disbursement WHERE external_ref=%s", (ref,)) == 0, ts
    r = H.post(
        "/api/grants/G-OPEN/disbursements",
        {"external_ref": "e4-d-max", "amount_cents": 1, "paid_at": "9999-12-31T10:00:00+08:00"},
    )
    assert r.status == 201 and r.json["paid_at"] == "9999-12-31T02:00:00Z", r
    assert H.scalar("SELECT period FROM ledger_ledgerentry WHERE ref='e4-d-max' AND kind='disbursement'") == "9999-12"

    # CSV「发生日期」同样固定四位年份（Linux/glibc 的 strftime("%Y") 会把 0001 年写成 1-01-01）
    r = H.get("/api/reports/ledger.csv?from=0001-01-01&to=0001-01-02")
    assert r.status == 200, r
    rows = list(csv.reader(io.StringIO(r.text)))
    dates = [row[1] for row in rows[1:]]
    assert "0001-01-01" in dates, dates
    assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) for d in dates), dates
