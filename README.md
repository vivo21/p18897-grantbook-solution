【p18897 [客户代发] B5 重构迁移·Django + Postgres·困难·#09884】delivering / 2026-12-29

# grantbook —— 社区基金会捐赠与拨款台账（Django + PostgreSQL 重构迁移题包）

一道「重构迁移」方向的全栈后端题：旧 SQLite Django 胖子单体 → Django 5.1 + PostgreSQL 17.6
分层实现 + 旧库数据清洗迁移 + 并发/幂等/查询预算。全部数据为合成（SEED=20261225），
代码原创，授权覆盖 AI 模型训练与评测并允许改写加工（见 `SOURCES.md`）。

> 做题者请先读 `TASK.md`（唯一契约）；判分资产 `verifier/` 与 `legacy/` 只读。

## 分支与 SHA（受审快照）

| 分支 | 内容 | commit |
|---|---|---|
| `main` | 初始 workspace + verifier + 题面/证据/补丁（本快照；由最终发布推送远程 main） | `78650cb948d5432b6bfd0fb7ab38f5301669a40d`（代码基线）+ 其后仅文档/证据/补丁/清单提交 |
| `solution-ref` | 参考解 A：`select_for_update` 行锁 + 唯一约束兜底 + 裸 SQL 聚合 | `297741aba0041c3dd44259a1ca21322917406d69` |
| `alt-ref` | 参考解 B：`pg_advisory_xact_lock` 事务级咨询锁 + ORM 聚合 + Python 汇总 | `61a555db6aa31393d8389a95d101fde82a0a9d25` |
| `evade-1` | 规避样本：去掉累计退款上限校验 | `72336f9d6d46c18844331ea9b883ea56db9db1ef` |
| `evade-2` | 规避样本：迁移不检查 `state=posted`（void/draft 也入账） | `e479c7400b1864c9306d0b6bf002df2ab5ee01fe` |
| `evade-3` | 规避样本：去掉拨款剩余额度校验 | `a21adb385218f0c8f5efd54ba64aec730f949ced` |
| `evade-4` | 规避样本：去掉拨款读余额与写入之间的行锁（并发超支） | `b76bfb3d0bc1ddb92579dd05e617348890378f2d` |

- 初始 workspace（基线）代码位于 `main`：`grantbook/` + `ledger/`（半成品，带 D1–D8，见 `TASK.md` §9）
  + `legacy/`（旧 SQLite 现场与生成器）+ `vendor/wheels/`（离线依赖）。
- `solution/apply.patch`（main → solution-ref）与 `alt/fix.patch`（main → alt-ref）只触及
  `ledger/views.py`、`ledger/services.py`、`ledger/importer.py`；两补丁在 `main` 上
  `git apply --check` 均为 0，应用后 `ledger/` 树与对应分支逐字节一致。
- 规避样本补丁在 `evidence/evasion/evade-{1,2,3,4}.patch`（在 `solution-ref` 树上可 apply）。

## 环境（实测）

| 组件 | 版本 |
|---|---|
| Python | 3.13.14（`.venv`，运行时自带） |
| Django | 5.1.15 |
| psycopg | 3.3.11（psycopg[binary]） |
| pytest | 9.2.0 |
| tzdata | 2026.6 |
| PostgreSQL | 17.6 @ `127.0.0.1:5433`（库 `grantbook`；本地开发口令 `clawhunt123`） |

依赖只有 `requirements.txt` 四项；不需要 Redis、前端或外部账号。判分只需 PostgreSQL 17.6 在 5433
端口可用（题面已声明）。

## 判分（28 例）

- 入口：`verifier/run.sh`（bash；无 `.venv` 时自动建环境并安装 `requirements.txt`，
  优先 `vendor/wheels` 离线安装）。
- 也可以直接用已有虚拟环境：`python -m pytest verifier/test_01_migration.py verifier/test_02_contract.py verifier/test_03_business.py verifier/test_04_concurrency.py verifier/test_05_perf.py verifier/test_06_guards.py -v -p no:cacheprovider`
- `verifier/harness.py` 会自动：重建 `grantbook` 库 → 生成旧 SQLite → `migrate` →
  `migrate_legacy` → 起 8228（并发用例再起 8229）→ 跑 6 个文件 → 停服。
- 分组与覆盖见 `TASK.md` §8；实测结果与原始输出见 `EVIDENCE.md` 与 `evidence/runs/`。

| 分支 | 实测尾行 | 红集 |
|---|---|---|
| `main`（基线） | `23 failed, 5 passed in 20.04s` | m1–m6 c1 c2 c3 c5 c6 c7 b1–b5 r2–r5 p1 p2 |
| `solution-ref` | `28 passed in 39.93s` | — |
| `alt-ref` | `28 passed in 51.24s` | — |
| `evade-1` | `5 failed, 23 passed in 65.45s` | c5 c7 b2 b5 r4 |
| `evade-2` | `8 failed, 20 passed in 27.48s` | m1–m6 c1 c5 |
| `evade-3` | `3 failed, 25 passed in 32.95s` | c6 b3 r3 |
| `evade-4` | `1 failed, 27 passed in 52.01s` | r3（本轮 10/10 笔 201 = 10000 分 > 授予 5000；另一次运行 6/10 笔 = 6000 分，仍超） |

（原始 `pytest -v` 输出逐字节落盘于 `evidence/runs/1_main.txt … 7_evade_4.txt`。）

## 目录

```
TASK.md                    做题者契约（12 节：环境/模型/接口/校验/幂等/迁移/性能/判分/缺陷/边界/来源）
README.md                  本文件
EVIDENCE.md                验证记录（命令 + 原始输出尾 + 版本 + SHA + 克隆复验 + 补丁等价）
SOURCES.md                 来源、授权与合规声明
SELF-CHECK.md              执行方八道闸门自查（SOP §4）
MANIFEST.sha256            受版本控制文件哈希清单（除自身）
manage.py                  Django 入口
grantbook/                 项目配置（settings/urls/wsgi）
ledger/                    目标应用（models / views / services / importer / middleware / util / command / migration）
legacy/                    旧 SQLite 生成器 seed_legacy.py + 旧单体 legacy_site/（只读对照）
solution/apply.patch       参考解 A 补丁（main → solution-ref）
alt/fix.patch              参考解 B 补丁（main → alt-ref）
verifier/                  判分器：run.sh / harness.py / conftest.py / 6 个测试文件（28 例）
evidence/runs/             七分支 pytest 原始输出
evidence/evasion/          四个规避样本补丁
evidence/tools/oracle_expected.py  独立 oracle（仅标准库 sqlite3）
evidence/oracle_expected.txt / oracle_compare.txt / versions.txt / seed.json / branches.txt
evidence/clone/            全新空目录克隆复验原始输出
trajectory.md              合成「重构迁移」用户轨迹（真实的迭代过程与取舍）
vendor/wheels/             离线 wheel（cp313 win_amd64；其他 Python 由 run.sh 回退在线 pip）
requirements.txt           依赖四项（Django 5.1.15 / psycopg[binary] 3.3.11 / tzdata 2026.6 / pytest 9.2.0）
```

## 参考解要点

- `solution-ref`：写操作先 `Fund.objects.select_for_update()` 锁基金行，与关账（锁全部基金行）串行化；
  捐赠/退款/拨款分别对唯一引用做「先查重 → 落库 → 唯一约束 IntegrityError 兜底回读」；
  余额与列表用一次性聚合（裸 SQL `SUM(...)::bigint` + ORM `Count`）；关账一次聚合 + `bulk_create`。
- `alt-ref`：用 `pg_advisory_xact_lock(hashtext(...))` 对幂等键、基金、拨款项目、会计期间分层加锁；
  余额/累计/关账全部用 ORM 聚合 + Python 汇总；外部契约与 `solution-ref` 完全一致。
  两套机制不同而 28 例结果一致，证明 verifier 判的是外部行为而非某一种实现。

## 已知取舍

1. 无 UI/截图：本题为 Django + PostgreSQL 后端与数据迁移题（工单未点名页面），
   接口每个状态由 c/b/r/p 28 例程序化覆盖；`TASK.md` §11 已声明。
2. 时间口径固定 UTC+8（题目日期范围内与 `Asia/Shanghai` 等价，无夏令时），避免 Windows 上的 tzdata 依赖差异。
3. 判分库名固定 `grantbook`、端口 8228/8229；并发用例会起第二个 runserver 进程验证跨进程幂等。
4. `verifier/harness.py` 的迁移绝对数断言要求 `test_01_migration.py` 在干净迁移库上最先运行
   （`run.sh` 已固定顺序；`conftest.py` 每个 pytest 会话只建一次库）。
5. 旧库 `cached_balance_cents` 是脏缓存列，故意不导入（g3 断言新库无此列）。
