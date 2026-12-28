"""b 组（5 例）：台账守恒、退款上限、拨款余额、期间关账与 CSV 报表。"""
import csv
import io

import harness as H

CST = "+08:00"


def _donation(ref, fund, amount, when, donor="业务人"):
    r = H.post(
        "/api/donations",
        {
            "external_ref": ref,
            "fund_code": fund,
            "donor_name": donor,
            "amount_cents": amount,
            "received_at": when,
        },
    )
    assert r.status == 201, (ref, r)
    return r.json


def _refund(donation_id, ref, amount, when):
    return H.post(
        "/api/donations/%d/refund" % donation_id,
        {"external_ref": ref, "amount_cents": amount, "refunded_at": when},
    )


def test_b1_ledger_conservation_and_fund_totals():
    funds = H.get("/api/funds").json["items"]
    total_balance = 0
    for item in funds:
        code = item["code"]
        ledger = H.db_balance(code)
        assert item["balance_cents"] == ledger, (code, item, ledger)
        assert item["balance_cents"] == item["donation_cents"] - item["refund_cents"] - item["disbursement_cents"], item
        total_balance += ledger
    assert total_balance == H.scalar("SELECT COALESCE(SUM(amount_cents),0) FROM ledger_ledgerentry")

    # 退款合计与业务表一致
    assert H.scalar("SELECT COALESCE(SUM(amount_cents),0) FROM ledger_refund") == H.scalar(
        "SELECT COALESCE(-SUM(amount_cents),0) FROM ledger_ledgerentry WHERE kind='refund'"
    )

    # 一连串写操作后仍然守恒：捐赠、退款、拨款各写一条台账（自建专用拨款项目，独立额度 10000）
    H.make_grant("G-B1", "F-GEN", 10000)
    hope_before = H.fund("F-HOPE").json
    gen_before = H.fund("F-GEN").json
    d = _donation("b1-don", "F-HOPE", 5000, "2026-07-01T09:00:00" + CST)
    r = _refund(d["id"], "b1-r1", 2000, "2026-07-02T09:00:00" + CST)
    assert r.status == 201, r
    r = H.post(
        "/api/grants/G-B1/disbursements",
        {"external_ref": "b1-disb-1", "amount_cents": 3000, "paid_at": "2026-07-02T10:00:00" + CST},
    )
    assert r.status == 201 and r.json["remaining_cents"] == 7000, r

    hope_after = H.fund("F-HOPE").json
    gen_after = H.fund("F-GEN").json
    assert hope_after["donation_cents"] == hope_before["donation_cents"] + 5000
    assert hope_after["refund_cents"] == hope_before["refund_cents"] + 2000
    assert hope_after["balance_cents"] == hope_before["balance_cents"] + 3000
    assert gen_after["disbursement_cents"] == gen_before["disbursement_cents"] + 3000
    assert gen_after["balance_cents"] == gen_before["balance_cents"] - 3000
    for code in ("F-HOPE", "F-GEN"):
        item = H.fund(code).json
        assert item["balance_cents"] == H.db_balance(code)
    assert H.scalar("SELECT count(*) FROM ledger_ledgerentry WHERE ref='b1-don' AND kind='donation'") == 1
    assert H.scalar("SELECT count(*) FROM ledger_ledgerentry WHERE ref='b1-r1' AND kind='refund' AND amount_cents=-2000") == 1
    assert H.scalar("SELECT count(*) FROM ledger_ledgerentry WHERE ref='b1-disb-1' AND kind='disbursement' AND amount_cents=-3000") == 1


def test_b2_refund_cap_across_multiple_partial_refunds():
    d = _donation("b2-don", "F-HOPE", 1000, "2026-07-03T09:00:00" + CST)
    did = d["id"]
    r = _refund(did, "b2-r1", 400, "2026-07-04T09:00:00" + CST)
    assert r.status == 201 and r.json["refunded_total_cents"] == 400 and r.json["net_cents"] == 600, r
    r = _refund(did, "b2-r2", 400, "2026-07-05T09:00:00" + CST)
    assert r.status == 201 and r.json["refunded_total_cents"] == 800 and r.json["net_cents"] == 200, r
    r = _refund(did, "b2-r3", 200, "2026-07-06T09:00:00" + CST)
    assert r.status == 201 and r.json["refunded_total_cents"] == 1000 and r.json["net_cents"] == 0, r
    r = _refund(did, "b2-r4", 1, "2026-07-07T09:00:00" + CST)
    assert r.status == 422 and r.json == {"detail": "退款金额超过可退余额"}, r
    r = _refund(did, "b2-r5", 0, "2026-07-07T09:00:00" + CST)
    assert r.status == 422 and r.json == {"detail": "amount_cents 必须为正整数"}, r

    # 重放第一笔仍成功，返回当前累计
    r = _refund(did, "b2-r1", 400, "2026-07-04T09:00:00" + CST)
    assert r.status == 200 and r.json["replayed"] is True and r.json["refunded_total_cents"] == 1000, r

    assert H.scalar("SELECT COALESCE(SUM(amount_cents),0) FROM ledger_refund WHERE donation_id=%s", (did,)) == 1000
    assert H.scalar("SELECT count(*) FROM ledger_refund WHERE donation_id=%s", (did,)) == 3
    row = [
        x
        for x in H.get("/api/donations?fund_code=F-HOPE&page=1&page_size=100").json["items"]
        if x["external_ref"] == "b2-don"
    ][0]
    assert row["refunded_cents"] == 1000 and row["net_cents"] == 0

    # 同引用用到另一笔捐赠上 → 409
    d2 = _donation("b2-don2", "F-HOPE", 500, "2026-07-03T10:00:00" + CST)
    r = _refund(d2["id"], "b2-r1", 400, "2026-07-04T09:00:00" + CST)
    assert r.status == 409 and r.json == {"detail": "幂等键已被不同请求使用"}, r
    assert H.scalar("SELECT count(*) FROM ledger_refund WHERE donation_id=%s", (d2["id"],)) == 0


def test_b3_disbursement_remaining_across_multiple_grants():
    # 自建专用拨款项目（独立额度 47000），不依赖先前用例是否已经支出过迁移项目
    H.make_grant("G-B3", "F-GEN", 47000)
    r = H.post(
        "/api/grants/G-B3/disbursements",
        {"external_ref": "b3-d1", "amount_cents": 20000, "paid_at": "2026-07-03T09:00:00" + CST},
    )
    assert r.status == 201 and r.json["remaining_cents"] == 27000, r
    r = H.post(
        "/api/grants/G-B3/disbursements",
        {"external_ref": "b3-d2", "amount_cents": 20000, "paid_at": "2026-07-03T10:00:00" + CST},
    )
    assert r.status == 201 and r.json["remaining_cents"] == 7000, r
    r = H.post(
        "/api/grants/G-B3/disbursements",
        {"external_ref": "b3-d3", "amount_cents": 7001, "paid_at": "2026-07-03T11:00:00" + CST},
    )
    assert r.status == 422 and r.json == {"detail": "拨款金额超过可用额度"}, r
    r = H.post(
        "/api/grants/G-B3/disbursements",
        {"external_ref": "b3-d4", "amount_cents": 7000, "paid_at": "2026-07-03T12:00:00" + CST},
    )
    assert r.status == 201 and r.json["remaining_cents"] == 0, r
    r = H.post(
        "/api/grants/G-B3/disbursements",
        {"external_ref": "b3-d5", "amount_cents": 1, "paid_at": "2026-07-03T13:00:00" + CST},
    )
    assert r.status == 422 and r.json == {"detail": "拨款金额超过可用额度"}, r

    assert H.scalar(
        "SELECT COALESCE(SUM(x.amount_cents),0) FROM ledger_disbursement x JOIN ledger_grant g ON g.id=x.grant_id WHERE g.code='G-B3'"
    ) == 47000
    assert H.scalar("SELECT awarded_cents FROM ledger_grant WHERE code='G-B3'") == 47000
    assert H.scalar("SELECT external_ref FROM ledger_disbursement WHERE external_ref='b3-d3'") is None
    # 其它拨款项目不受影响
    assert H.scalar("SELECT status FROM ledger_grant WHERE code='G-CLOSE'") == "active"
    assert H.scalar(
        "SELECT COALESCE(SUM(x.amount_cents),0) FROM ledger_disbursement x JOIN ledger_grant g ON g.id=x.grant_id WHERE g.code='G-RACE'"
    ) == 0


def test_b4_period_close_snapshot_and_frozen_entries():
    # 关账期间 2028-06；另放一笔 2028-05 的捐赠验证「期末余额含以前期间、本期发生额只算本期」
    _donation("b4-may", "F-GEN", 7000, "2028-05-15T10:00:00" + CST)
    d = _donation("b4-don", "F-GEN", 5000, "2028-06-10T10:00:00" + CST)
    r = _refund(d["id"], "b4-r1", 1000, "2028-06-11T10:00:00" + CST)
    assert r.status == 201, r
    r = H.post(
        "/api/grants/G-CLOSE/disbursements",
        {"external_ref": "b4-disb", "amount_cents": 1500, "paid_at": "2028-06-12T10:00:00" + CST},
    )
    assert r.status == 201 and r.json["remaining_cents"] == 8500, r

    before = {i["code"]: i for i in H.get("/api/funds").json["items"]}
    r = H.post("/api/periods/2028-06/close", {})
    assert r.status == 201, r
    assert set(r.json) == {"period", "replayed", "snapshots"}
    assert r.json["period"] == "2028-06" and r.json["replayed"] is False
    snapshots = r.json["snapshots"]
    assert [s["fund_code"] for s in snapshots] == ["F-EDU", "F-GEN", "F-HOPE", "F-OLD", "F-YOUTH"]
    for snap in snapshots:
        assert set(snap) == {
            "fund_code",
            "closing_balance_cents",
            "donation_cents",
            "refund_cents",
            "disbursement_cents",
        }, snap
        code = snap["fund_code"]
        assert snap["closing_balance_cents"] == before[code]["balance_cents"], (code, snap, before[code])
        assert snap["donation_cents"] == (5000 if code == "F-GEN" else 0), (code, snap)
        assert snap["refund_cents"] == (1000 if code == "F-GEN" else 0), (code, snap)
        assert snap["disbursement_cents"] == (1500 if code == "F-YOUTH" else 0), (code, snap)
    assert H.scalar("SELECT count(*) FROM ledger_periodclose WHERE period='2028-06'") == 5
    assert H.scalar("SELECT count(*) FROM ledger_periodclose") == 5

    # 已关账期间：捐赠 / 退款 / 拨款全部拒绝，且不落库
    r = H.post(
        "/api/donations",
        {
            "external_ref": "b4-closed-don",
            "fund_code": "F-GEN",
            "donor_name": "关账人",
            "amount_cents": 100,
            "received_at": "2028-06-20T10:00:00" + CST,
        },
    )
    assert r.status == 422 and r.json == {"detail": "会计期间已关账"}, r
    r = _refund(d["id"], "b4-closed-r1", 100, "2028-06-21T10:00:00" + CST)
    assert r.status == 422 and r.json == {"detail": "会计期间已关账"}, r
    r = H.post(
        "/api/grants/G-CLOSE/disbursements",
        {"external_ref": "b4-closed-d1", "amount_cents": 100, "paid_at": "2028-06-22T10:00:00" + CST},
    )
    assert r.status == 422 and r.json == {"detail": "会计期间已关账"}, r
    assert H.scalar("SELECT count(*) FROM ledger_donation WHERE external_ref='b4-closed-don'") == 0
    assert H.scalar("SELECT count(*) FROM ledger_refund WHERE external_ref='b4-closed-r1'") == 0
    assert H.scalar("SELECT count(*) FROM ledger_disbursement WHERE external_ref='b4-closed-d1'") == 0

    # 幂等重放发生在关账前、仍可重放（不新增也不改快照）
    r = H.post(
        "/api/donations",
        {
            "external_ref": "b4-don",
            "fund_code": "F-GEN",
            "donor_name": "业务人",
            "amount_cents": 5000,
            "received_at": "2028-06-10T10:00:00" + CST,
        },
    )
    assert r.status == 200 and r.json["replayed"] is True, r

    # 未关账期间照常记账，但不改变已冻结的 2028-06 快照
    _donation("b4-jul", "F-GEN", 100, "2028-07-01T10:00:00" + CST)
    r = H.post("/api/periods/2028-06/close", {})
    assert r.status == 200 and r.json["replayed"] is True, r
    assert r.json["snapshots"] == snapshots
    assert H.scalar("SELECT count(*) FROM ledger_periodclose WHERE period='2028-06'") == 5

    for bad in ("2028-6", "2028-13", "202806", "abcd"):
        r = H.post("/api/periods/%s/close" % bad, {})
        assert r.status == 422 and r.json == {"detail": "period 格式必须为 YYYY-MM"}, (bad, r)


def test_b5_csv_ordering_range_and_sums():
    # 自备 6 行（F-HOPE，2026-10，只有本用例的数据）验证 CSV 排序、中文标签、符号与合计
    before = H.fund("F-HOPE").json
    d = _donation("b5-don", "F-HOPE", 5000, "2026-10-01T09:00:00" + CST)
    r = _refund(d["id"], "b5-r1", 2000, "2026-10-02T09:00:00" + CST)
    assert r.status == 201, r
    d2 = _donation("b5-don2", "F-HOPE", 1000, "2026-10-03T09:00:00" + CST)
    r = _refund(d["id"], "b5-r2", 400, "2026-10-04T09:00:00" + CST)
    assert r.status == 201, r
    r = _refund(d["id"], "b5-r3", 400, "2026-10-05T09:00:00" + CST)
    assert r.status == 201, r
    r = _refund(d2["id"], "b5-r4", 200, "2026-10-06T09:00:00" + CST)
    assert r.status == 201, r

    r = H.get("/api/reports/ledger.csv?fund_code=F-HOPE&from=2026-10-01&to=2026-10-31")
    assert r.status == 200, r
    assert r.text.startswith("基金编码,发生日期,类型,金额(分),外部编号\n"), r.text[:80]
    rows = list(csv.reader(io.StringIO(r.text)))[1:]
    assert rows == [
        ["F-HOPE", "2026-10-01", "捐赠", "5000", "b5-don"],
        ["F-HOPE", "2026-10-02", "退款", "-2000", "b5-r1"],
        ["F-HOPE", "2026-10-03", "捐赠", "1000", "b5-don2"],
        ["F-HOPE", "2026-10-04", "退款", "-400", "b5-r2"],
        ["F-HOPE", "2026-10-05", "退款", "-400", "b5-r3"],
        ["F-HOPE", "2026-10-06", "退款", "-200", "b5-r4"],
    ], rows
    amounts = [int(row[3]) for row in rows]
    assert sum(amounts) == 3000

    r = H.get("/api/reports/ledger.csv?fund_code=F-HOPE&from=2026-10-04&to=2026-10-05")
    rows = list(csv.reader(io.StringIO(r.text)))[1:]
    assert rows == [
        ["F-HOPE", "2026-10-04", "退款", "-400", "b5-r2"],
        ["F-HOPE", "2026-10-05", "退款", "-400", "b5-r3"],
    ], rows

    item = H.fund("F-HOPE").json
    assert item["balance_cents"] == before["balance_cents"] + 3000
    assert item["donation_cents"] == before["donation_cents"] + 6000
    assert item["refund_cents"] == before["refund_cents"] + 3000
    assert item["balance_cents"] == H.db_balance("F-HOPE")
    # 无筛选时行数 = 台账总行数（迁移行 + 本次新增行全部在）
    all_rows = list(csv.reader(io.StringIO(H.get("/api/reports/ledger.csv").text)))[1:]
    assert len(all_rows) == H.scalar("SELECT count(*) FROM ledger_ledgerentry")
    assert len(all_rows) >= 36
