【p18897 [客户代发] B5 重构迁移·Django + Postgres·困难·#09884】solution package / 2026-12-29（v3）

# grantbook —— 社区基金会捐赠与拨款台账（重构迁移题）· solution / 判分包

> **这是 solution 包（买家/审核方专用），不是做题者工作区。**
> 做题者只拿到干净的初始工作区仓库 `vivo21/p18897-grantbook-migration`（默认分支 `solver`）：
> 该仓库不含参考解、补丁、规避样本、判分运行输出或答案分支。本仓库（`vivo21/p18897-grantbook-solution`，
> 默认分支 `solution`）保存本题包的参考解、判分证据与全部文档，用于买家验收与独立审查。

一道「重构迁移」方向的全栈后端题：旧 SQLite Django 胖子单体 → Django 5.1 + PostgreSQL 17.6 分层实现 +
旧库数据清洗迁移 + 并发/幂等/查询预算 + 合法极值输入（CSV 日期、金额/页号上界、bigint 上限累计、
API 时间戳可表示范围）。全部数据为合成（SEED=20261225），代码原创，MIT 许可见 `LICENSE`
（授权覆盖 AI 模型训练与评测并允许改写加工）。

## 仓库与分支（受审快照，Round 3）

| 分支 | 内容 | commit |
|---|---|---|
| `solution`（本仓默认，= 完整题包 + 文档/证据/补丁） | 交付快照；最终 commit SHA 见 `delivery.json` 的 `commit_sha` | 代码基线 `fcc68d2732a1831f9b02c8f032cc78c27526a868` 之后只加文档/证据/补丁/清单 |
| `solution-ref` | 参考解 A：`select_for_update` 行锁 + 唯一约束兜底 + numeric 聚合（Python int）+ 时间可表示范围校验 | `bd74cd0385c1556453e7eb26d868bbc42e06a385` |
| `alt-ref` | 参考解 B：`pg_advisory_xact_lock` 事务级咨询锁 + ORM 聚合 + Python 汇总 + 同一份 util | `8cc426b35733d58f5d98a153bc2f3ad1ee33955a` |
| `evade-1` | 规避：去掉累计退款上限校验 | `22e5b2c3fb6f4dacf83dc82de341d574c50a4a9a` |
| `evade-2` | 规避：迁移不检查 `state=posted`（void/draft 也入账） | `447abc61fff145461dbf5572cff0bf295f0af15e` |
| `evade-3` | 规避：去掉拨款剩余额度校验 | `90cbeaa178b37ed9579a98c1380609d983e699ec` |
| `evade-4` | 规避：去掉拨款读余额到写入之间的行锁（并发超支） | `eb3109a5b8418d54ff922a641f74a3d4d520c205` |

做题者工作区仓库 `vivo21/p18897-grantbook-migration`：默认分支 `solver`，HEAD
`76f7ad4d25ddad444e65fd69882a701810574785`（72 个受控文件 = 71 清单项 + MANIFEST；不含任何答案文件/分支）。

- `solution-ref` / `alt-ref` / `evade-*` 的顶层 `README.md` 是**代码分支短说明**（不再携带旧轮 28 例/旧 SHA 文本）；
  完整题包文档在本仓 `solution` 分支。
- `solution/apply.patch`（`solution` → solution-ref）与 `alt/fix.patch`（→ alt-ref）只触及
  `ledger/views.py`、`ledger/services.py`、`ledger/importer.py`；在干净树上 `git apply --check` 均为 0，
  应用后 `ledger/` 树与对应分支逐字节一致。规避补丁在 `evidence/evasion/evade-{1,2,3,4}.patch`。
- 初始 workspace：`solver` / 本仓 `solution` 的 `grantbook/` + `ledger/` 半成品（D1–D8，见 `TASK.md` §9）+
  `legacy/`（旧 SQLite 生成器 + 旧单体）+ `verifier/`（7 文件 **32 例**）+ `vendor/wheels/`
  （12 个 cp313 win_amd64 离线 wheel + `vendor/wheels/licenses/` **16 个许可文件** + README）+ `LICENSE`。

## 环境（实测）

| 组件 | 版本 |
|---|---|
| Python | 3.13.14（`.venv`；`vendor/wheels` 为 cp313 win_amd64 离线 wheel） |
| Django | 5.1.15 |
| psycopg | 3.3.11（psycopg[binary]） |
| pytest | 9.2.0 |
| tzdata | 2026.6 |
| PostgreSQL | 17.6 @ `127.0.0.1:5433`（库 `grantbook`；本地开发口令 `clawhunt123`，非真实凭证） |

- Python 3.13.x 全新克隆可完全离线安装（`pip install --no-index --find-links vendor/wheels -r requirements.txt`，
  实测 rc=0）；其它 Python 版本（本机 `python` 为 3.10.11）由 `verifier/run.sh` 回退在线 pip。
- 唯一服务依赖：PostgreSQL 17.6 在 5433；不需要 Redis、消息队列或前端（无 UI/截图，工单未点名页面）。

## 判分（32 例）

- 入口：`verifier/run.sh`（bash；无可用 `.venv` 时自动建环境并安装依赖；3.13 走离线 wheels，其余版本在线回退）。
- 或直接用已有虚拟环境：

```
python -m pytest verifier/test_01_migration.py verifier/test_02_contract.py \
  verifier/test_03_business.py verifier/test_04_concurrency.py \
  verifier/test_05_perf.py verifier/test_06_guards.py verifier/test_07_bounds.py \
  -v -p no:cacheprovider
```

- `verifier/harness.py` 每个 pytest 会话自动：重建 `grantbook` 库 → 生成旧 SQLite → `migrate`（含 `0002`）→
  `migrate_legacy` → 起 8228（并发用例再起 8229）→ 跑 7 文件 32 例 → 停服；
  **每个用例都可以单独运行**（session fixture 每次重建库与迁移）。

七分支整套实测（`evidence/runs/`，原始 `pytest -v` 输出）：

| 分支 | 实测尾行 | 红集 |
|---|---|---|
| `solution` / main（基线） | `26 failed, 6 passed in 19.50s` | 绿 c4 c7 g1 g2 g3 e1；其余 26 红（r1 本轮失败） |
| `solution-ref` | `32 passed in 37.26s` | — |
| `alt-ref` | `32 passed in 37.03s` | — |
| `evade-1` | `3 failed, 29 passed in 39.26s` | c5 b2 r4 |
| `evade-2` | `7 failed, 25 passed in 34.79s` | m1–m6 c1 |
| `evade-3` | `3 failed, 29 passed in 37.51s` | c6 b3 r3 |
| `evade-4` | `1 failed, 31 passed in 36.55s` | r3（并发超授予额） |

- **单例隔离运行**（`evidence/isolated_solution-ref.txt`、`evidence/isolated_alt-ref.txt`）：
  solution-ref 32/32 PASS、alt-ref 32/32 PASS（每例独立进程 + 重建库）。
- 全新克隆（`evidence/clone/`）：solution 包树基线 26F/6P（r1 红）→ `git apply solution/apply.patch`
  → `32 passed in 37.99s` → 还原 → `git apply alt/fix.patch` → `32 passed in 37.28s`；
  solver 工作区单分支克隆：基线 26F/6P、`run.sh` 离线（3.13）26F/6P 20.34s 与在线回退（3.10）26F/6P 17.04s 均可跑；
  无答案文件、参考实现标记 grep 0 命中、`MANIFEST checked=71 bad=0`。
- 独立 oracle 与现场迁移报告 `report==oracle: True`；`evidence/clone/` 含全部原始输出。

## v3 修复摘要（独立审查第 2 轮 D1–D5）

1. **许可文件数**：实际为 **16**（`git ls-files vendor/wheels` = 12 wheel + README + 16 许可 = 29），
   README/EVIDENCE/SELF-CHECK/TASK/任务交接/delivery 正文统一改为 16。
2. **API 时间戳极值**：`ledger/util.py` 的 `parse_iso_tz` 校验「换算为 UTC 与 UTC+8 会计期间都在年 1..9999」，
   `parse_legacy_timestamp` 捕获越界；越界 API 时间 → 422 `<字段> 必须是包含时区的 ISO8601 时间`（不落库、不 500）；
   新增 `e4` 用例（verify 32 例）；TASK §5.1/§10 写明范围与可接受/拒绝示例。
   旧 Round-2 参考提交上的 500 复现见 `evidence/old_probe_r3.txt`。
3. **legacy/README.md** 迁移规则引用改为 `TASK.md` §6（两仓同步）。
4. **EVIDENCE 历史与 r1 运行次数**：如实写明 solution 包历史含 Round-1 祖先 `94665ee`、工作区为 orphan 独立历史；
   Round-2 基线 5 次运行 1 过 4 败、Round-3 5 次运行 0 过 5 败（与 `evidence/` 原始文件一致）。
5. **参考分支 README**：`solution-ref`/`alt-ref`/`evade-1..4` 改为代码分支短说明，删除旧 28 例/旧 SHA/`::bigint` 文本。

## 目录

```
TASK.md                    做题者契约（11 节；v3 含 API 时间戳可表示范围与 32 例判分表）
README.md                  本文件（solution 包说明）
EVIDENCE.md                验证记录（Round-3 修复、旧实现复现、32 例结果、克隆、版本、SHA）
SELF-CHECK.md              执行方八道闸门自查（SOP §4）
SOURCES.md                 来源、授权、依赖许可与仓库分离说明
trajectory.md              合成「重构迁移」用户轨迹
LICENSE                    MIT 全文
MANIFEST.sha256            本仓受控文件哈希清单（除自身）
manage.py / grantbook/ / ledger/   目标项目（基线为半成品）
legacy/                    旧 SQLite 生成器 + 旧单体（只读对照）
verifier/                  判分器：run.sh / harness.py / conftest.py / 7 个测试文件（32 例）
solution/apply.patch       参考解 A 补丁
alt/fix.patch              参考解 B 补丁
evidence/runs/             七分支 32 例 pytest 原始输出
evidence/isolated_*.txt    两套参考解 32 例逐例隔离运行原始输出
evidence/clone/            全新克隆复验（solution 树 + solver 工作区、离线/在线 run.sh）
evidence/evasion/          四个规避样本补丁
evidence/tools/oracle_expected.py   独立 oracle（仅标准库 sqlite3）
evidence/oracle_expected.txt / oracle_compare.txt / versions.txt / seed.json / branches.txt
evidence/old_probe.txt / old_isolated.txt    Round-1 旧实现的 D3/D4/D5/D6 复现
evidence/old_probe_r3.txt                   Round-2 旧参考解的 API 时间极值 500 复现
vendor/wheels/             12 个离线 wheel（cp313 win_amd64）+ licenses/（16 个许可文件）+ README.md
requirements.txt           依赖四项（Django 5.1.15 / psycopg[binary] 3.3.11 / tzdata 2026.6 / pytest 9.2.0）
```

## 参考解要点

- `solution-ref`：写操作先 `Fund.objects.select_for_update()` 锁基金行，与关账（锁全部基金行）串行化；
  捐赠/退款/拨款先查重 → 落库 → 唯一约束 IntegrityError 兜底回读；余额用 PostgreSQL `SUM(...)` 保持
  `numeric` 后 `int()`（累计可超 int64）；关账快照列 `numeric(40,0)`；CSV 日期边界用
  `ledger/util.py` 的 `local_day_start_utc` / `local_day_end_utc` 无溢出计算；API 时间用
  `parse_iso_tz` 的 UTC / UTC+8 可表示范围校验。
- `alt-ref`：`pg_advisory_xact_lock(hashtext(...))` 对幂等键、基金、拨款项目、会计期间分层加锁；
  余额/累计/关账全部用 ORM 聚合 + Python `int` 汇总；外部契约与 `solution-ref` 完全一致。
  两套机制不同而 32 例结果一致（整套与单例隔离均通过），证明 verifier 判的是外部行为而非某一种实现。

## 已知取舍

1. 无 UI/截图：本题为 Django + PostgreSQL 后端与数据迁移题（工单未点名页面）；接口每个状态由 32 例覆盖。
2. 时间口径固定 UTC+8（题目日期范围内与 `Asia/Shanghai` 等价、无夏令时）；API 时间戳可表示范围为年 1..9999
   （UTC 与 UTC+8 会计期间都必须可表示），越界 422 JSON，TASK 已声明。
3. 判分库名固定 `grantbook`、端口 8228/8229；并发用例起第二个 runserver 验证跨进程幂等。
4. 基线（solver 起点）保留 D1–D8 且未实现极值契约，预期红；参考解与 second implementation 32/32。
5. 基线 r1（并发）偶发红绿属基线无并发控制；两套参考解稳定绿。
6. 工作区与 solution 包物理分离：做题者只拿到工作区仓库，本仓不随题目下发。

- 2026-12-30 v4（订单消息 #6182）：`ledger/util.py` 的 `iso_z` / `local_period` / `local_date_str` 与 CSV 发生日期改为显式四位年份格式化（不依赖平台 `strftime("%Y")` 的补零行为）；e4 增加年 1 CSV 日期断言；两套参考解在 Windows 3.13.14 与 Linux 3.12 / PostgreSQL 17.6 均复测 32/32。
