"""grantbook verifier 编排：重建库、生成旧库、Django 迁移、跑数据迁移、起停服务。

判分只依赖 manage.py 与 HTTP，不 import 被测应用的任何模块。
"""
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent
PRIMARY_PORT = 8228
SECONDARY_PORT = 8229

DB = {
    "host": os.environ.get("GRANTBOOK_DB_HOST", "127.0.0.1"),
    "port": os.environ.get("GRANTBOOK_DB_PORT", "5433"),
    "user": os.environ.get("GRANTBOOK_DB_USER", "postgres"),
    "password": os.environ.get("GRANTBOOK_DB_PASSWORD", "clawhunt123"),
    "name": os.environ.get("GRANTBOOK_DB_NAME", "grantbook"),
}

STATE = {"first_migration": None, "primary": None, "secondary": None}


def db_env():
    env = os.environ.copy()
    env.update(
        {
            "GRANTBOOK_DB_HOST": DB["host"],
            "GRANTBOOK_DB_PORT": str(DB["port"]),
            "GRANTBOOK_DB_USER": DB["user"],
            "GRANTBOOK_DB_PASSWORD": DB["password"],
            "GRANTBOOK_DB_NAME": DB["name"],
            "PYTHONIOENCODING": "utf-8",
        }
    )
    return env


def connect(dbname=None, autocommit=True):
    return psycopg.connect(
        host=DB["host"],
        port=int(DB["port"]),
        user=DB["user"],
        password=DB["password"],
        dbname=dbname or DB["name"],
        autocommit=autocommit,
        connect_timeout=10,
    )


def execute(sql, params=None):
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or None)


def fetchall(sql, params=None):
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or None)
            return cur.fetchall()


def fetchone(sql, params=None):
    rows = fetchall(sql, params)
    return rows[0] if rows else None


def scalar(sql, params=None):
    row = fetchone(sql, params)
    return row[0] if row else None


def reset_database():
    with connect(dbname="postgres") as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_backend_pid()",
                (DB["name"],),
            )
            cur.execute('DROP DATABASE IF EXISTS "%s" WITH (FORCE)' % DB["name"])
            cur.execute('CREATE DATABASE "%s" ENCODING \'UTF8\'' % DB["name"])


def run_cmd(args, timeout=300):
    return subprocess.run(
        args,
        cwd=str(ROOT),
        env=db_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def legacy_seed():
    proc = run_cmd([sys.executable, str(ROOT / "legacy" / "seed_legacy.py")])
    if proc.returncode != 0:
        raise RuntimeError("legacy seed failed:\n%s\n%s" % (proc.stdout, proc.stderr))
    return proc


def django_migrate():
    proc = run_cmd([sys.executable, "manage.py", "migrate", "--noinput"])
    if proc.returncode != 0:
        raise RuntimeError("django migrate failed:\n%s\n%s" % (proc.stdout, proc.stderr))
    return proc


def last_json_line(stdout):
    for line in reversed((stdout or "").splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                continue
    return None


def run_migrate_legacy(timeout=300, extra=None):
    args = [sys.executable, "manage.py", "migrate_legacy"]
    if extra:
        args.extend(extra)
    proc = run_cmd(args, timeout=timeout)
    return {
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "report": last_json_line(proc.stdout),
    }


def port_is_open(port):
    s = socket.socket()
    s.settimeout(0.5)
    try:
        s.connect(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _start_server(port, log_name):
    log_path = ROOT / log_name
    log = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "manage.py", "runserver", "127.0.0.1:%d" % port, "--noreload"],
        cwd=str(ROOT),
        env=db_env(),
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    deadline = time.time() + 45
    while time.time() < deadline:
        if proc.poll() is not None:
            log.close()
            raise RuntimeError(
                "server on %d exited early:\n%s"
                % (port, log_path.read_text(encoding="utf-8", errors="replace")[-2000:])
            )
        if port_is_open(port):
            return proc, log
        time.sleep(0.25)
    proc.kill()
    log.close()
    raise RuntimeError(
        "server on %d did not become ready:\n%s"
        % (port, log_path.read_text(encoding="utf-8", errors="replace")[-2000:])
    )


def start_primary():
    if STATE["primary"] is not None:
        return
    STATE["primary"] = _start_server(PRIMARY_PORT, ".verifier-server.log")


def start_secondary():
    if STATE["secondary"] is not None:
        return
    STATE["secondary"] = _start_server(SECONDARY_PORT, ".verifier-server2.log")


def _stop(pair):
    if not pair:
        return
    proc, log = pair
    try:
        proc.terminate()
        proc.wait(timeout=10)
    except Exception:
        try:
            proc.kill()
            proc.wait(timeout=5)
        except Exception:
            pass
    try:
        log.close()
    except Exception:
        pass


def stop_secondary():
    _stop(STATE["secondary"])
    STATE["secondary"] = None


def teardown():
    stop_secondary()
    _stop(STATE["primary"])
    STATE["primary"] = None


def setup():
    for port in (PRIMARY_PORT, SECONDARY_PORT):
        if port_is_open(port):
            raise RuntimeError("端口 %d 已被占用，请先停掉旧进程再判分" % port)
    reset_database()
    legacy_seed()
    django_migrate()
    STATE["first_migration"] = run_migrate_legacy()
    start_primary()


class Resp:
    def __init__(self, status, headers, text):
        self.status = status
        self.headers = headers
        self.text = text
        try:
            self.json = json.loads(text)
        except ValueError:
            self.json = None

    def header(self, name):
        return self.headers.get(name) if self.headers is not None else None

    def __repr__(self):
        return "Resp(status=%s, body=%s)" % (self.status, self.text[:400])


def api(method, path, body=None, port=None, timeout=60):
    port = port or PRIMARY_PORT
    url = "http://127.0.0.1:%d%s" % (port, path)
    data = None
    headers = {"Connection": "close", "Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return Resp(r.status, r.headers, r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return Resp(e.code, e.headers, e.read().decode("utf-8", "replace"))


def post(path, body=None, port=None):
    return api("POST", path, body if body is not None else {}, port=port)


def raw_post(path, text, port=None):
    """原样发送请求体（用于坏 JSON / 空 body 校验）。"""
    port = port or PRIMARY_PORT
    url = "http://127.0.0.1:%d%s" % (port, path)
    data = text.encode("utf-8") if isinstance(text, str) else text
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Connection": "close", "Accept": "application/json", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return Resp(r.status, r.headers, r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return Resp(e.code, e.headers, e.read().decode("utf-8", "replace"))


def get(path, port=None):
    return api("GET", path, port=port)


def concurrent(fn, n, timeout=120):
    """同时起 n 个线程执行 fn(i)，返回 (results, errors)。"""
    results = [None] * n
    errors = []
    barrier = threading.Barrier(n)

    def worker(i):
        try:
            barrier.wait(timeout=60)
            results[i] = fn(i)
        except Exception as exc:  # noqa: BLE001
            errors.append("thread %d: %r" % (i, exc))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout)
    alive = [t for t in threads if t.is_alive()]
    if alive:
        errors.append("%d thread(s) still alive after %ss" % (len(alive), timeout))
    return results, errors


# ---------- 契约常量与读库辅助（供断言复用） ----------
FUND_KEYS = {
    "code",
    "name",
    "kind",
    "active",
    "balance_cents",
    "donation_cents",
    "refund_cents",
    "disbursement_cents",
    "donation_count",
}
DONATION_KEYS = {
    "id",
    "external_ref",
    "fund_code",
    "donor_name",
    "amount_cents",
    "received_at",
    "replayed",
    "refunded_cents",
    "net_cents",
}
REFUND_KEYS = {
    "id",
    "external_ref",
    "donation_id",
    "amount_cents",
    "refunded_at",
    "replayed",
    "refunded_total_cents",
    "net_cents",
}
DISBURSEMENT_KEYS = {
    "id",
    "external_ref",
    "grant_code",
    "amount_cents",
    "paid_at",
    "replayed",
    "remaining_cents",
}
ROW_KEYS = {
    "id",
    "external_ref",
    "fund_code",
    "donor_name",
    "amount_cents",
    "received_at",
    "refunded_cents",
    "net_cents",
}

# 迁移后字面期望（独立 oracle 见 evidence/oracle_expected.txt）
IMPORTED = {"funds": 5, "grants": 5, "donations": 22, "disbursements": 8}
QUARANTINED = {"funds": 3, "grants": 5, "donations": 18, "payouts": 10}
BALANCES = {
    "F-EDU": 33050,
    "F-GEN": 123291439,
    "F-HOPE": 27549,
    "F-OLD": 0,
    "F-YOUTH": 220000,
}


def fund(code):
    return get("/api/funds/%s" % code)


def db_balance(code):
    return scalar(
        "SELECT COALESCE(SUM(e.amount_cents), 0) FROM ledger_ledgerentry e "
        "JOIN ledger_fund f ON f.id = e.fund_id WHERE f.code = %s",
        (code,),
    )


def make_grant(code, fund_code, awarded_cents, status="active"):
    """测试夹具：在已迁移的基金下直接建一个专用拨款项目。

    只新增 ledger_grant 行（不新增基金），因此不会改变基金列表/关账快照的基金集合；
    供 c6/b1/b3 等用例自建独立额度，避免对先前用例的副作用依赖。
    """
    execute(
        "INSERT INTO ledger_grant (code, fund_id, awarded_cents, status) "
        "SELECT %s, f.id, %s, %s FROM ledger_fund f WHERE f.code = %s",
        (code, int(awarded_cents), status, fund_code),
    )
