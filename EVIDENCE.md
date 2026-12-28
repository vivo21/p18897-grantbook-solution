# EVIDENCE —— p18897 grantbook 题包验证记录

> 记录口径（SOP R2）：命令 + 原始输出 + 版本 + commit SHA。
> 所有原始输出都在仓库内：`evidence/runs/`（七分支 pytest）、`evidence/clone/`（全新克隆复验）、
> `evidence/oracle_*.txt`、`evidence/versions.txt`、`evidence/seed.json`、`evidence/branches.txt`。

## 0. 版本（实测，`evidence/versions.txt`）

```
python: 3.13.14
platform: Windows-11-10.0.26300-SP0
Django: 5.1.15
psycopg: 3.3.11
psycopg-binary: 3.3.11
pytest: 9.2.0
tzdata: 2026.6
PostgreSQL server: PostgreSQL 17.6 on x86_64-windows, compiled by msvc-19.44.35213, 64-bit
```

- 数据库：本机 PostgreSQL 17.6，`127.0.0.1:5433`，判分库 `grantbook`（由 harness 每次重建）。
- 依赖来源：`requirements.txt` 四项 + `vendor/wheels/`（`pip download` 自 PyPI 的 cp313 win_amd64 wheel 原样缓存）。
- 判分 Python 为该仓库 `.venv`（3.13.14，Django 5.1.15 / psycopg 3.3.11 / pytest 9.2.0 / tzdata 2026.6）。

## 1. 受审快照与分支

`evidence/branches.txt`（`git rev-parse <branch>` 当场输出）：

```
main=78650cb948d5432b6bfd0fb7ab38f5301669a40d      # 代码基线（初始 workspace 代码）；其后 main 只追加文档/证据/补丁/清单
solution-ref=297741aba0041c3dd44259a1ca21322917406d69
alt-ref=61a555db6aa31393d8389a95d101fde82a0a9d25
evade-1=72336f9d6d46c18844331ea9b883ea56db9db1ef
evade-2=e479c7400b1864c9306d0b6bf002df2ab5ee01fe
evade-3=a21adb385218f0c8f5efd54ba64aec730f949ced
evade-4=b76bfb3d0bc1ddb92579dd05e617348890378f2d
```

- 受审 main 快照 = 最终 `main` HEAD（= 远程 `candidate` 分支；远程 `main` 由最终发布 Agent 推送同一 commit）。
  本文件、`MANIFEST.sha256` 与 `evidence/clone/` 的提交只改文档/证据/清单，不改代码、verifier、legacy。
- 代码/判分器/旧夹具/补丁自基线 `78650cb…` 起未再改动；`git diff --stat 78650cb HEAD -- ledger verifier legacy grantbook solution alt` 只列 `solution/`、`alt/` 的补丁（新增文件）。

## 2. 七分支判分（`evidence/runs/`，原始 `pytest -v` UTF-8 输出）

运行方式：在仓库根目录、对应分支检出状态下执行（harness 负责重建库、生成旧库、`migrate`、
`migrate_legacy`、起停 8228/8229）：

```
python -m pytest verifier/test_01_migration.py verifier/test_02_contract.py \
  verifier/test_03_business.py verifier/test_04_concurrency.py \
  verifier/test_05_perf.py verifier/test_06_guards.py -v -p no:cacheprovider
```

| 文件 | 分支 | 实测尾行 | 红集（逐例） |
|---|---|---|---|
| `1_main.txt` | main（基线） | `23 failed, 5 passed in 20.04s` | m1–m6, c1, c2, c3, c5, c6, c7, b1–b5, r2–r5, p1, p2；绿：c4, r1, g1, g2, g3 |
| `2_solution_ref.txt` | solution-ref | `28 passed in 39.93s` | — |
| `3_alt_ref.txt` | alt-ref | `28 passed in 51.24s` | — |
| `4_evade_1.txt` | evade-1 | `5 failed, 23 passed in 65.45s` | c5, c7, b2, b5, r4 |
| `5_evade_2.txt` | evade-2 | `8 failed, 20 passed in 27.48s` | m1, m2, m3, m4, m5, m6, c1, c5 |
| `6_evade_3.txt` | evade-3 | `3 failed, 25 passed in 32.95s` | c6, b3, r3 |
| `7_evade_4.txt` | evade-4 | `1 failed, 27 passed in 52.01s` | r3 |
| `8_run_sh_main.txt` | main（经 `bash verifier/run.sh`） | `24 failed, 4 passed in 16.44s`，exit 1 | 入口脚本实测可跑（Git Bash） |

- 基线绿集：c4（未知/停用基金拒绝）、r1（同引用并发 — 基线靠 `existing` 检查偶尔也能过，见 §8）、
  g1（旧夹具不可改）、g2（真 PostgreSQL）、g3（schema 约束）。其余 23 例稳定红。
- 判分入口 `verifier/run.sh` 在 Git Bash 下实测：识别 `.venv` → 执行 6 文件 → 退出码 1（基线应有红）。

## 3. 补丁等价（在 main 树上实跑）

```
git apply --check solution/apply.patch   → exit 0
git apply --check alt/fix.patch          → exit 0
git apply solution/apply.patch; git add ledger; git diff --cached solution-ref -- ledger/  → 空
git apply alt/fix.patch;        git add ledger; git diff --cached alt-ref -- ledger/        → 空
```

- 两条补丁都只触及 `ledger/views.py`、`ledger/services.py`、`ledger/importer.py`；
  应用后的 `ledger/` 树与对应参考分支**零差异**（`evidence/clone/tree_solution_ref.txt`、
  `evidence/clone/tree_alt_ref.txt` 均为 `True`）。
- 四个规避补丁在 `solution-ref` 树上 `git apply --check` 全部 exit 0
  （`evidence/clone/patch_checks.txt`）。

## 4. 全新空目录克隆复验（`evidence/clone/`）

- 源快照：main commit `ccbd8f5a2c42ab6071a1d2c524da1c4b83e2a364`（代码/verifier/legacy/补丁与最终
  HEAD 相同；其后仅 EVIDENCE/克隆证据/MANIFEST 等文档与清单）。
- 方式：`git clone <本地仓库> D:\ClawHunt\var\p18897-clone-check`（空目录；不含 `.venv`、
  `legacy.sqlite3`、任何缓存）。使用仓库虚拟环境 Python 运行判分；harness 自动重新生成旧库并重建数据库。
- 结果（`evidence/clone/clone_summary.txt` 与三个原始输出）：

| 步骤 | 原始尾行 |
|---|---|
| clone 后基线（main） | `24 failed, 4 passed in 18.25s` |
| `git apply solution/apply.patch` → 跑判分 | `28 passed in 32.42s` |
| 还原后 `git apply alt/fix.patch` → 跑判分 | `28 passed in 32.60s` |
| 树比对 | ledger 树与 solution-ref / alt-ref 逐一 `diff --cached` 为空（`True`） |
| 规避补丁 apply --check（solution 树） | evade-1/2/3/4 全部 rc=0 |

- 克隆基线这次是 24F/4P（仓库内那次是 23F/5P）：差异只在 r1 —— 基线没有并发控制，同引用并发
  偶尔也能靠「第二次读已存在」侥幸通过；参考解与第二实现下 r1 稳定绿。详见 §8。

## 5. 迁移独立 oracle 与守恒

- 独立 oracle：`evidence/tools/oracle_expected.py` 只用标准库 `sqlite3` 直读旧库，独立实现
  `TASK.md` §6 的规则（不 import `ledger` 任何模块）。
- 输出：`evidence/oracle_expected.txt`；与现场 `manage.py migrate_legacy`（solution-ref）报告逐字段比较：
  `report==oracle: True`（`evidence/oracle_compare.txt`）。
- 字面期望（verifier `EXPECTED_*` 与 oracle 两处独立给出，人工核对）：
  - `legacy_counts = {"funds": 8, "donations": 40, "grants": 10, "payouts": 18}`
  - `imported = {"funds": 5, "grants": 5, "donations": 22, "disbursements": 8}`
  - `quarantined = {"funds": 3, "grants": 5, "donations": 18, "payouts": 10}`，`ImportIssue` 合计 **36** 行
  - `balances = {"F-EDU": 33050, "F-GEN": 123291439, "F-HOPE": 27549, "F-OLD": 0, "F-YOUTH": 220000}`
  - 台账 = 22 条 donation + 8 条 disbursement = **30** 行；合计 `SUM(amount_cents) = 123572038`
  - `reasons` 20 项（计数）：bad_amount 1、bad_donation_ref 2、bad_donor 2、bad_fund_field 1、
    bad_fund_kind 1、bad_grant_awarded 2、bad_grant_status 1、bad_payout_ref 1、bad_timestamp 5、
    donation_not_posted 2、duplicate_donation_ref 2、duplicate_fund_code 1、duplicate_grant_code 1、
    duplicate_payout_ref 2、grant_closed 1、inactive_fund 1、non_positive_amount 5、orphan_payout 1、
    over_awarded 2、unknown_fund 2
- 守恒（m5 断言）：每基金 余额 == 台账合计 == 捐赠合计 − 支出合计；无孤儿台账；
  每笔台账都有对应业务行（donation / disbursement）；重复执行迁移后计数/余额/报告不变（m6）。

## 6. 规避样本的判红细节（原始输出摘录）

- **evade-1（去掉累计退款上限）**，`4_evade_1.txt` c5：
  `Resp(status=201, body={... "external_ref": "c5-r2", "amount_cents": 8000, "refunded_total_cents": 11000, ...})`
  —— 对 10000 分的捐赠接受第二笔 8000 退款、累计 11000；继续级联到 c7/b5 的 CSV 与 b2/r4 的上限断言。
- **evade-2（迁移不检查 state=posted）**，`5_evade_2.txt`：
  `assert item["balance_cents"] == H.BALANCES[item["code"]] → assert 123311439 == 123291439`；
  `SELECT count(*) FROM ledger_donation → assert 24 == 22`；
  `SELECT count(*) FROM ledger_importissue → assert 34 == 36`（void/draft 两行被入账，少两条隔离）。
- **evade-3（去掉拨款剩余额度校验）**，`6_evade_3.txt`：
  c6 `G-EDU` 收到 200000 分后 `"remaining_cents": -6000`（超出剩余 194000）；
  b3 `G-OPEN` 收到 7001 分后 `"remaining_cents": -1`；r3 并发也因 `201: 10` 失败。
- **evade-4（去掉拨款读余额到写入之间的行锁）**，`7_evade_4.txt` r3：
  `assert statuses == Counter({201: 5, 422: 5}), statuses` → `Counter({201: 10})`
  —— 10 个并发各 1000 分全部成功 = 10000 分，超过 `G-RACE` 授予 5000；
  另一次恢复后复跑（`_final_runs` 前的独立运行）为 `Counter({201: 6, 422: 4})` = 6000 分，同样被 r3 抓住。
  两种调度都只让 r3 红（evade-4 在 7 文件全跑中 `1 failed, 27 passed`）。

## 7. 夹具完整性

- `legacy/seed_legacy.py` sha256 = `8afb38d0a8478ab5fc4d7778bca128f2b6533d85732fd12171438d1cfbab7014`
- `legacy/legacy_site/views.py` sha256 = `392387e1dd14bc7e6b5aa5795afac94dccdd853ad8a3b23cb92088192560a9f5`
- `legacy/legacy_site/models.py` sha256 = `7ffd36082893177ab0c3d870ad30ec77946324f02ea30009a96d18836e665c98`
- 旧库行数（每次由 `seed_legacy.py` 重新生成）：funds 8 / donations 40 / grants 10 / payouts 18
  （g1 断言；`evidence/seed.json`）。
- 旧库生成器是确定性的（固定列表 + 固定顺序），不依赖系统时间、随机数或网络。

## 8. 已知观察与不确定性（如实记录）

1. **基线 r1 的偶发性**：`main` 没有并发控制与唯一约束兜底，r1（同引用并发捐赠）在两次运行中一次通过
   （23F/5P，`evidence/runs/1_main.txt`）、一次失败（24F/4P，克隆基线；`8_run_sh_main.txt` 亦 24F/4P）。
   这不是 verifier 不稳定：r1 在 `solution-ref` / `alt-ref` 上多次运行均稳定通过；
   基线的 23 个确定性缺陷由 m/c/b/r/p 其余用例覆盖。交付正文与自查以「基线 23–24 红」如实表述。
2. **evade-4 的得手数量随调度变化**（6/10 或 10/10 成功），但每次均超过授予额且 r3 必红；
   r3 断言的是「成功数 == 5 且累计 == 5000」，不依赖具体调度得到的具体超支数。
3. **Windows 控制台编码**：本机控制台默认 GBK；`evidence/runs/` 的原始输出由子进程 UTF-8 字节直接落盘
   （`PYTHONUTF8=1`），不含乱码；单独手工运行时控制台里的中文 repr 可能显示为替换字符，不影响断言
   （断言比较的是 UTF-8 JSON 解码后的字符串）。
4. **无 UI/截图**：本题为 Django + PostgreSQL 后端与数据迁移题，工单未点名页面；
   §4.3 的截图类证据不适用，接口每个状态由 28 例程序化覆盖。
5. **`run.sh`**：在 Git Bash 下实测（见 §2 最后一行）；其他无 bash 环境可直接用同一条 pytest 命令。
6. **安装回退**：`vendor/wheels` 是 cp313 win_amd64（本机 3.13.14）；其它 Python 小版本由 `run.sh`
   回退在线 `pip install -r requirements.txt`（依赖仅四项，无编译扩展之外的特殊需求；psycopg 用 binary wheel）。
7. **本地数据库口令**：`clawhunt123` 是合成开发口令，不是真实凭证；仓库不含任何平台 key 或 GitHub token。

## 9. 复核命令（可逐条重跑）

- 看七分支结果：`evidence/runs/` 每个文件末尾的总计行。
- 重跑本机全套：在仓库根目录执行
  `python -m pytest verifier/test_01_migration.py verifier/test_02_contract.py verifier/test_03_business.py verifier/test_04_concurrency.py verifier/test_05_perf.py verifier/test_06_guards.py -v -p no:cacheprovider`
  （需 PostgreSQL 17.6 在 5433、库 `grantbook` 可由 harness 重建）。
- 独立复核迁移数字：`python evidence/tools/oracle_expected.py legacy/legacy.sqlite3`。
- 校验清单：`python <仓库外脚本> verify MANIFEST.sha256`（见任务交接 selfcheck.md 的实跑结果；
  `MANIFEST.sha256` 覆盖除自身外的全部受版本控制文件）。
