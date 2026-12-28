"""r 组（5 例）：并发幂等、冲突裁决、拨款/退款不超卖、并发关账（含跨进程 8228/8229）。"""
from collections import Counter

import harness as H


def test_r1_concurrent_same_ref_across_two_processes():
    H.start_secondary()
    before = H.fund("F-YOUTH").json
    body = {
        "external_ref": "r1-ref",
        "fund_code": "F-YOUTH",
        "donor_name": "并发人",
        "amount_cents": 777,
        "received_at": "2026-08-01T10:00:00+08:00",
    }

    def call(i):
        port = H.PRIMARY_PORT if i % 2 == 0 else H.SECONDARY_PORT
        return H.post("/api/donations", body, port=port)

    results, errors = H.concurrent(call, 10)
    assert not errors, errors
    statuses = Counter(r.status for r in results)
    assert statuses == Counter({200: 9, 201: 1}), statuses
    ids = {r.json["id"] for r in results}
    assert len(ids) == 1, ids
    replay_flags = sorted(r.json["replayed"] for r in results)
    assert replay_flags == [False] + [True] * 9, replay_flags
    assert H.scalar("SELECT count(*) FROM ledger_donation WHERE external_ref='r1-ref'") == 1
    assert H.scalar("SELECT count(*) FROM ledger_ledgerentry WHERE ref='r1-ref'") == 1
    assert H.fund("F-YOUTH").json["balance_cents"] == before["balance_cents"] + 777


def test_r2_concurrent_conflicting_payloads_one_winner():
    ref = "r2-ref"
    results, errors = H.concurrent(
        lambda i: H.post(
            "/api/donations",
            {
                "external_ref": ref,
                "fund_code": "F-HOPE",
                "donor_name": "并发人",
                "amount_cents": 1000 + i,
                "received_at": "2026-08-01T11:00:00+08:00",
            },
        ),
        10,
    )
    assert not errors, errors
    statuses = Counter(r.status for r in results)
    assert statuses == Counter({409: 9, 201: 1}), statuses
    winners = [r for r in results if r.status == 201]
    winner_amount = winners[0].json["amount_cents"]
    assert 1000 <= winner_amount <= 1009
    row = H.fetchone("SELECT amount_cents, donor_name FROM ledger_donation WHERE external_ref=%s", (ref,))
    assert row == (winner_amount, "并发人"), row
    assert H.scalar("SELECT count(*) FROM ledger_ledgerentry WHERE ref=%s", (ref,)) == 1
    assert H.scalar("SELECT count(*) FROM ledger_donation WHERE external_ref=%s", (ref,)) == 1
    for r in results:
        if r.status == 409:
            assert r.json == {"detail": "幂等键已被不同请求使用"}, r


def test_r3_concurrent_disbursements_never_over_award():
    before = H.fund("F-GEN").json
    results, errors = H.concurrent(
        lambda i: H.post(
            "/api/grants/G-RACE/disbursements",
            {
                "external_ref": "r3-d%d" % i,
                "amount_cents": 1000,
                "paid_at": "2026-08-02T10:00:00+08:00",
            },
        ),
        10,
    )
    assert not errors, errors
    statuses = Counter(r.status for r in results)
    assert statuses == Counter({201: 5, 422: 5}), statuses
    for r in results:
        if r.status == 422:
            assert r.json == {"detail": "拨款金额超过可用额度"}, r
    spent = H.scalar(
        "SELECT COALESCE(SUM(x.amount_cents),0) FROM ledger_disbursement x JOIN ledger_grant g ON g.id=x.grant_id WHERE g.code='G-RACE'"
    )
    assert spent == 5000, spent
    awarded = H.scalar("SELECT awarded_cents FROM ledger_grant WHERE code='G-RACE'")
    assert spent <= awarded == 5000
    assert H.scalar("SELECT count(*) FROM ledger_disbursement WHERE external_ref LIKE 'r3-d%'") == 5
    assert H.scalar("SELECT count(*) FROM ledger_ledgerentry WHERE ref LIKE 'r3-d%'") == 5
    after = H.fund("F-GEN").json
    assert after["balance_cents"] == before["balance_cents"] - spent
    assert after["disbursement_cents"] == before["disbursement_cents"] + spent


def test_r4_concurrent_refunds_never_over_refund():
    r = H.post(
        "/api/donations",
        {
            "external_ref": "r4-don",
            "fund_code": "F-YOUTH",
            "donor_name": "退款并发人",
            "amount_cents": 1000,
            "received_at": "2026-08-03T09:00:00+08:00",
        },
    )
    assert r.status == 201, r
    donation_id = r.json["id"]
    before = H.fund("F-YOUTH").json
    results, errors = H.concurrent(
        lambda i: H.post(
            "/api/donations/%d/refund" % donation_id,
            {
                "external_ref": "r4-r%d" % i,
                "amount_cents": 200,
                "refunded_at": "2026-08-03T10:00:00+08:00",
            },
        ),
        10,
    )
    assert not errors, errors
    statuses = Counter(r.status for r in results)
    assert statuses == Counter({201: 5, 422: 5}), statuses
    for r in results:
        if r.status == 422:
            assert r.json == {"detail": "退款金额超过可退余额"}, r
    total = H.scalar("SELECT COALESCE(SUM(amount_cents),0) FROM ledger_refund WHERE donation_id=%s", (donation_id,))
    assert total == 1000, total
    assert H.scalar("SELECT count(*) FROM ledger_refund WHERE donation_id=%s", (donation_id,)) == 5
    assert H.scalar("SELECT count(*) FROM ledger_ledgerentry WHERE kind='refund' AND ref LIKE 'r4-r%'") == 5
    after = H.fund("F-YOUTH").json
    assert after["balance_cents"] == before["balance_cents"] - 1000
    assert after["refund_cents"] == before["refund_cents"] + 1000


def test_r5_concurrent_period_close_single_frozen_snapshot():
    r = H.post(
        "/api/donations",
        {
            "external_ref": "r5-don",
            "fund_code": "F-EDU",
            "donor_name": "关账并发人",
            "amount_cents": 123,
            "received_at": "2028-08-05T10:00:00+08:00",
        },
    )
    assert r.status == 201, r
    before = {i["code"]: i for i in H.get("/api/funds").json["items"]}
    results, errors = H.concurrent(lambda i: H.post("/api/periods/2028-08/close", {}), 6)
    assert not errors, errors
    statuses = Counter(r.status for r in results)
    assert statuses == Counter({200: 5, 201: 1}), statuses
    first = [r for r in results if r.status == 201][0].json
    for r in results:
        assert r.json["period"] == "2028-08"
        assert set(r.json) == {"period", "replayed", "snapshots"}
        assert r.json["snapshots"] == first["snapshots"], r
        if r.status == 200:
            assert r.json["replayed"] is True
        else:
            assert r.json["replayed"] is False
    snaps = first["snapshots"]
    assert [s["fund_code"] for s in snaps] == ["F-EDU", "F-GEN", "F-HOPE", "F-OLD", "F-YOUTH"]
    edu = [s for s in snaps if s["fund_code"] == "F-EDU"][0]
    assert edu["donation_cents"] == 123, edu
    assert edu["closing_balance_cents"] == before["F-EDU"]["balance_cents"], edu
    for snap in snaps:
        assert snap["closing_balance_cents"] == before[snap["fund_code"]]["balance_cents"], snap
    assert H.scalar("SELECT count(*) FROM ledger_periodclose WHERE period='2028-08'") == 5
    assert H.scalar("SELECT count(*) FROM ledger_periodclose WHERE period='2028-08' AND fund_id=(SELECT id FROM ledger_fund WHERE code='F-EDU')") == 1
