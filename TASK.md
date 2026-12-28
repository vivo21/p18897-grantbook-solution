# grantbook —— 社区基金会捐赠与拨款台账（Django + PostgreSQL 重构迁移）

> 题包版本：2026-12-29（SEED=20261225）。这是一道「重构迁移」方向的全栈后端题：
> 把一套跑在 SQLite 上的旧 Django 胖子单体，迁移到 Django 5.1 + PostgreSQL 的分层实现，
> 清洗旧库业务数据，并让同一套 HTTP 契约在并发与查询预算下成立。
> 本文是做题者的**唯一契约**；`verifier/` 与 `legacy/` 为只读判分资产，不得修改。

## 1. 背景

`legacy/` 目录是一套社区基金会旧台账系统遗留物：

- 旧库 `legacy/legacy.sqlite3`（由 `legacy/seed_legacy.py` 确定性生成，SEED=20261225）；
- 旧 Django 单体 `legacy/legacy_site/`：模型把金额存成带 `$` 与千分位的文本、状态存成自由文本、
  基金余额存在可写的 `cached_balance_cents` 缓存列；视图是胖视图（读脏缓存、没有幂等、
  支出只比单笔授予额、列表逐行查库）。

旧系统的毛病正是本题要迁掉的债。目标系统 `grantbook/` + `ledger/` 已经有：

- Django 5.1 项目骨架与 PostgreSQL 连接配置（库名 `grantbook`，`127.0.0.1:5433`）；
- 新的规范化模型与 `0001_initial` 迁移（8 张 `ledger_*` 表）；
- 接口路由、查询计数中间件 `QueryCountMiddleware`（响应头 `X-Grantbook-Queries`）；
- 一份能启动、能跑通部分接口的**半成品实现**（`ledger/views.py`、`ledger/services.py`、
  `ledger/importer.py`）——它带着 §10 列出的 D1–D8 缺陷。

你的工作：让 `verifier/` 的 28 个用例全部通过，同时不修改 `verifier/` 与 `legacy/`。

## 2. 环境与启动

| 组件 | 版本（实测） |
|---|---|
| Python | 3.13.14（虚拟环境 `.venv`） |
| Django | 5.1.15 |
| psycopg | 3.3.11（psycopg[binary]） |
| pytest | 9.2.0 |
| PostgreSQL | 17.6，`127.0.0.1:5433`，库名 `grantbook` |
| tzdata | 2026.6 |

- 数据库口令是本地开发常量 `clawhunt123`（合成环境专用，不是真实凭证）；
  连接参数可用环境变量覆盖：`GRANTBOOK_DB_HOST / PORT / USER / PASSWORD / NAME`。
- 判分流程（`verifier/harness.py` 自动执行）：
  1. 重建 `grantbook` 库；
  2. 运行 `python legacy/seed_legacy.py` 重新生成旧库；
  3. 运行 `manage.py migrate --noinput`；
  4. 运行 `manage.py migrate_legacy`（把旧库重建导入新库，stdout 输出一行 JSON 报告）；
  5. 起 `runserver 127.0.0.1:8228 --noreload`；并发用例还会起第二个实例 `8229`；
  6. 按固定顺序跑 `verifier/test_01_migration.py … test_06_guards.py`。
- 手工复现同一环境：

```
manage.py migrate --noinput
legacy/seed_legacy.py
manage.py migrate_legacy
manage.py runserver 127.0.0.1:8228 --noreload
```

（以上四条分别用项目虚拟环境的 Python 执行。）
- 判分入口是 `verifier/run.sh`（bash）：没有可用 `.venv` 时它会建虚拟环境并安装
  `requirements.txt`（优先 `vendor/wheels` 离线安装，装不上再在线 pip）。
- 环境依赖只有 PostgreSQL 17.6 在 5433 端口运行；不需要 Redis、消息队列或前端。

## 3. 目标模型（`ledger/models.py`，已给定，不得改表结构）

余额只认 `ledger_ledgerentry` 的带符号合计：捐赠为正，退款与拨款为负。

| 表 | 关键列 | 约束 |
|---|---|---|
| `ledger_fund` | `code`(32), `name`(100), `kind`∈{restricted,unrestricted}, `active` | `code` 唯一 |
| `ledger_donation` | `external_ref`(64), `fund_id`, `donor_name`(100), `amount_cents`(bigint>0), `received_at`(UTC) | `external_ref` 唯一 |
| `ledger_refund` | `external_ref`(64), `donation_id`, `amount_cents`, `refunded_at`(UTC) | `external_ref` 唯一 |
| `ledger_grant` | `code`(32), `fund_id`, `awarded_cents`, `status`∈{active,closed} | `code` 唯一 |
| `ledger_disbursement` | `external_ref`(64), `grant_id`, `amount_cents`, `paid_at`(UTC) | `external_ref` 唯一 |
| `ledger_ledgerentry` | `fund_id`, `kind`∈{donation,refund,disbursement}, `amount_cents`(带符号), `ref`(64), `occurred_at`(UTC), `period`(YYYY-MM) | 索引 (fund, occurred_at) |
| `ledger_periodclose` | `period`(YYYY-MM), `fund_id`, `closing_balance_cents`, `donation_cents`, `refund_cents`, `disbursement_cents`, `closed_at` | 唯一 (period, fund) |
| `ledger_importissue` | `source_table`, `source_row_id`, `reason`(48), `detail`, `raw_json` | 无唯一约束 |

口径：

- 所有时间入库为 UTC（`USE_TZ=True`，`TIME_ZONE="UTC"`）；接口输出统一
  `YYYY-MM-DDTHH:MM:SSZ`（有微秒时保留 6 位，如 `…T10:00:00.123456Z`）。
- 会计期间 `period` = 发生时刻在 **UTC+8**（中国标准时间，无夏令时）下的自然月 `YYYY-MM`。
  例：`2025-12-31T15:30:00Z` → 本地 `2025-12-31 23:30` → 期间 `2025-12`；
  `2025-12-31T16:30:00Z` → 本地 `2026-01-01 00:30` → 期间 `2026-01`。
- 基金余额 = `SUM(ledger_ledgerentry.amount_cents)`；
  `donation_cents` = 期间内 `kind='donation'` 的正向合计；
  `refund_cents` / `disbursement_cents` = 对应负向台账取绝对值；
  `balance_cents = donation_cents − refund_cents − disbursement_cents`。
- 业务表（donation/refund/disbursement）与台账表必须在**同一事务**内成对写入。
- 金额一律整数「分」，拒绝浮点、字符串、布尔与 null。

## 4. HTTP 契约

所有响应为 JSON（CSV 导出除外）；成功体字段与下表一致，错误体统一为 `{"detail": "<中文说明>"}`。
路由见 `grantbook/urls.py`：

| 方法 | 路径 | 成功 |
|---|---|---|
| GET | `/api/health` | 200 `{"status":"ok","database":"postgres"}` |
| GET | `/api/funds`（可选 `?active=true|false`） | 200 `{"items":[基金…],"total":N}`，按 `code` 升序 |
| GET | `/api/funds/<code>` | 200 基金对象 |
| GET | `/api/donations`（`fund_code`、`page`、`page_size`） | 200 `{"items":[行…],"total":N,"page":P,"page_size":S}` |
| POST | `/api/donations` | 201 新建 / 200 幂等重放 |
| POST | `/api/donations/<id>/refund` | 201 新建 / 200 重放 |
| POST | `/api/grants/<code>/disbursements` | 201 新建 / 200 重放 |
| POST | `/api/periods/<YYYY-MM>/close` | 201 新建 / 200 重放 |
| GET | `/api/reports/ledger.csv`（`fund_code`、`from`、`to`） | 200 `text/csv; charset=utf-8` |

基金对象（9 键）：

```json
{"code":"F-GEN","name":"通用基金","kind":"unrestricted","active":true,
 "balance_cents":123291439,"donation_cents":123741439,"refund_cents":0,
 "disbursement_cents":450000,"donation_count":8}
```

捐赠对象（新建/重放，9 键）：

```json
{"id":1,"external_ref":"D-001","fund_code":"F-GEN","donor_name":"张三",
 "amount_cents":100000,"received_at":"2025-11-02T01:00:00Z","replayed":false,
 "refunded_cents":0,"net_cents":100000}
```

捐赠列表行（8 键，不含 `replayed`）：`id, external_ref, fund_code, donor_name, amount_cents,
received_at, refunded_cents, net_cents`；排序 `received_at DESC, id DESC`。

退款对象（8 键）：

```json
{"id":1,"external_ref":"R-1","donation_id":1,"amount_cents":3000,
 "refunded_at":"2026-05-11T02:00:00Z","replayed":false,
 "refunded_total_cents":3000,"net_cents":7000}
```

拨款对象（7 键）：

```json
{"id":1,"external_ref":"P-1","grant_code":"G-EDU","amount_cents":1000,
 "paid_at":"2026-05-12T00:00:00Z","replayed":false,"remaining_cents":194000}
```

关账对象：`{"period":"2028-06","replayed":false,"snapshots":[…]}`；每个快照 5 键：
`fund_code, closing_balance_cents, donation_cents, refund_cents, disbursement_cents`，
按 `fund_code` 升序，覆盖**全部基金**（含无流水的基金，数值为 0）。

CSV：UTF-8 无 BOM、LF 换行；表头 `基金编码,发生日期,类型,金额(分),外部编号`；
类型中文标签 `捐赠 / 退款 / 拨款`；金额为带符号整数分（退款与拨款为负）；
发生日期为 UTC+8 本地日期 `YYYY-MM-DD`；排序 `occurred_at ASC, id ASC`；
`from`/`to` 为本地日期、闭区间；`fund_code` 可选。

方法不匹配 → 405 `{"detail":"方法不允许"}`；未知路径 → 404 `{"detail":"接口不存在"}`。

## 5. 校验、幂等与顺序

### 5.1 校验错误（全部 422，除注明外）

| 触发 | detail |
|---|---|
| JSON 体解析失败 / 空 body | 400 `请求体不是有效的 JSON` |
| JSON 非对象 | 400 `请求体必须是 JSON 对象` |
| 缺 `external_ref` / `fund_code` / `donor_name` / `amount_cents` / `received_at`（或退款缺 `refunded_at`、拨款缺 `paid_at`） | `字段 <name> 必填` |
| `external_ref` 非字符串、空白、>64 字符 | `external_ref 必须为非空字符串，最长 64 个字符`（退款、拨款同） |
| `donor_name` 非字符串、空白、>100 字符 | `donor_name 必须为非空字符串，最长 100 个字符` |
| `fund_code` 非字符串或空白 | `fund_code 必须为非空字符串` |
| `amount_cents` 非整数 / 布尔 / ≤0 / null / 浮点 / 数字字符串 | `amount_cents 必须为正整数` |
| 时间非字符串、空、无时区、格式非法（纯日期也拒） | `<字段> 必须是包含时区的 ISO8601 时间`（`received_at` / `refunded_at` / `paid_at`） |
| 捐赠基金不存在 | `基金不存在` |
| 捐赠基金已停用 | `基金已停用` |
| 记账期间已关账 | `会计期间已关账` |
| 累计退款超过捐赠金额 | `退款金额超过可退余额` |
| 拨款项目已结项 | `拨款已结项` |
| 拨款超过项目剩余额度 | `拨款金额超过可用额度` |
| `page` 非法（0、负数、非整数） | `page 必须为正整数` |
| `page_size` 非法（0、>100、非整数） | `page_size 必须在 1 到 100 之间` |
| `active` 不是 `true`/`false` | `active 必须是 true 或 false` |
| `from` / `to` 非法 | `from 必须为 YYYY-MM-DD` / `to 必须为 YYYY-MM-DD` |
| `period` 非法 | `period 格式必须为 YYYY-MM` |

- 数字判断用「JSON 整数」口径：`true`/`false`/`100.5`/`"100"`/`null` 全部拒绝；`100` 接受。
- 缺失字段与「字段存在但值为 null」不同：后者走类型校验（金额 null → `amount_cents 必须为正整数`）。

404：`基金不存在`（基金详情）、`捐赠不存在`（退款目标）、`拨款项目不存在`（拨款项目）。
409：`幂等键已被不同请求使用`。

### 5.2 幂等（external_ref 维度的唯一键）

- 幂等指纹：
  - 捐赠：`fund_code`、`donor_name`、`amount_cents`、`received_at` 的**瞬时**（不同时区写法等价）。
  - 退款：`donation_id`（路径目标）、`amount_cents`、`refunded_at` 瞬时。
  - 拨款：`grant_code`（路径目标）、`amount_cents`、`paid_at` 瞬时。
- 同引用 + 同指纹 → 返回已存在记录（200，`replayed=true`；状态码 200；响应里的累计字段取**当前值**：
  捐赠返回当前 `refunded_cents`/`net_cents`，退款返回当前 `refunded_total_cents`/`net_cents`，
  拨款返回当前 `remaining_cents`）。
- 同引用 + 不同指纹 → 409，不新建、不改动已有记录。
- 重放（同指纹）在基金停用或期间关账之后依然返回 200（幂等重放不重新过业务闸门）。
- 并发同引用：只有一条记录、一条台账；同指纹的并发请求全部成功（一个 201、其余 200），
  不同指纹的并发请求只有一个 201、其余 409。

### 5.3 处理顺序（先到先报）

- 捐赠 POST：① 字段校验（顺序 `external_ref` → `fund_code` → `donor_name` → `amount_cents` →
  `received_at`）→ ② 同引用已存在（重放/409）→ ③ 基金不存在/已停用 → ④ 期间已关账 → ⑤ 落库。
- 退款 POST：① 字段校验（`external_ref` → `amount_cents` → `refunded_at`）→ ② 捐赠不存在（404）→
  ③ 同引用退款已存在（重放/409）→ ④ 期间已关账 → ⑤ 累计超退 → ⑥ 落库。
- 拨款 POST：① 字段校验（`external_ref` → `amount_cents` → `paid_at`）→ ② 项目不存在（404）→
  ③ 同引用拨款已存在（重放/409）→ ④ 期间已关账 → ⑤ 项目已结项 → ⑥ 超剩余额度 → ⑦ 落库。
- 基金停用只拦「新增捐赠」；退款与拨款只按上面的顺序判断。

### 5.4 上限与并发

- 退款上限：同一捐赠累计退款 ≤ 捐赠 `amount_cents`；恰好等于允许，再退 1 分拒绝。
  并发多笔不同引用的退款不得把累计值推过上限。
- 拨款上限：同一项目累计支出 ≤ `awarded_cents`；恰好等于允许，再多 1 分拒绝。
  并发多笔不同引用的拨款不得把累计支出推过授予额（必须用数据库层互斥，不能用进程内锁）。
- 关账：见 §5.5。

### 5.5 会计期间关账

- `POST /api/periods/<YYYY-MM>/close`：
  - 校验 `period` 形如 `YYYY-MM` 且月份 01–12，否则 422 `period 格式必须为 YYYY-MM`；
  - 首次：为**全部基金**写 5 值快照并返回 201（`replayed=false`）；
    `closing_balance_cents` = 该期间及以前所有台账之和（即关账时刻的基金余额）；
    `donation_cents / refund_cents / disbursement_cents` = **仅该期间内**的三类发生额；
  - 重复调用：返回已冻结的快照，200，`replayed=true`，快照不随之后的新记账变化；
  - 并发调用同一期间：只有一个事务写快照（201），其余返回同一份快照（200），
    同一 `(period, fund)` 只能有 1 行；
- 关账后，发生时刻属于该已关账期间的**新增捐赠 / 新增退款 / 新增拨款**一律 422 `会计期间已关账`，
  且不落库；幂等重放（同指纹）与发生在未关账期间的记账不受影响；
- 关账与并发写入必须串行化：已关账期间不得在关账事务提交后再插入台账。

## 6. 迁移规则（`legacy/*.sqlite3` → 新库）

入口 `manage.py migrate_legacy [--legacy PATH] [--report PATH]`；stdout 输出一行 JSON 报告，
`--report` 时另存同内容；迁移是**重建式**的：先清空目标域 8 张表
（`ledger_periodclose`、`ledger_ledgerentry`、`ledger_refund`、`ledger_disbursement`、
`ledger_donation`、`ledger_grant`、`ledger_fund`、`ledger_importissue`），再全量导入；
重复执行结果逐字节一致（除自增 id 可能重置外，业务内容与报告相同）。

旧表：`legacy_funds(id, code, name, kind, active, cached_balance_cents)`、
`legacy_grants(id, code, fund_code, awarded_cents, status)`、
`legacy_donations(id, ext_ref, fund_code, donor, amount_text, received_text, state)`、
`legacy_payouts(id, ext_ref, grant_code, amount_cents, paid_text)`。

所有文本字段先 `strip()`；金额与时间文本的解析规则：

- 金额文本（捐赠）：去 `$`、去千分位逗号、去首尾空白；允许 1–2 位小数（1 位小数按 ×10 补足 2 位，
  如 `1.5` → 150 分）；括号包裹或前置 `-` 视为负数；解析失败 → `bad_amount`；
  解析成功但 ≤0 → `non_positive_amount`。**`legacy_funds.cached_balance_cents` 不得采信。**
- 时间文本：`YYYY-MM-DD` → 当日 00:00:00 +08:00；`YYYY-MM-DD HH:MM:SS` 或无时区
  `YYYY-MM-DDTHH:MM:SS` → 按 +08:00 解释；带 `Z` 或 ±HH:MM → 按该偏移；其余或空 → `bad_timestamp`。
- 状态 `state` 必须等于 `posted`，否则 `donation_not_posted`。

### 6.1 基金（源表 `legacy_funds`，按 `id` 升序）

逐行判断顺序：`code` 为空或 >32、`name` 为空或 >100 → `bad_fund_field`；
`kind` 不在 {`restricted`,`unrestricted`} → `bad_fund_kind`；`code` 已在更小 id 的有效行出现 →
`duplicate_fund_code`（保留最小 id）。`active` 非 0 即 true。

### 6.2 拨款项目（源表 `legacy_grants`，按 `id` 升序）

顺序：`code` 为空或 >32 → `bad_grant_field`；`awarded_cents` 非正整数（含 0、负数、非 int）→
`bad_grant_awarded`；`status` 不在 {`active`,`closed`} → `bad_grant_status`；
`fund_code` 不在已导入基金 → `unknown_fund`；`code` 已在更小 id 的有效行出现 →
`duplicate_grant_code`（保留最小 id）。

### 6.3 捐赠（源表 `legacy_donations`，按 `id` 升序处理，去重按时间）

逐行顺序：`ext_ref` 为空或 >64 → `bad_donation_ref`；`donor` 为空或 >100 → `bad_donor`；
金额文本解析失败 → `bad_amount`；金额 ≤0 → `non_positive_amount`；时间解析失败 → `bad_timestamp`；
`state != posted` → `donation_not_posted`；`fund_code` 不在已导入基金 → `unknown_fund`；
基金 `active=false` → `inactive_fund`。通过全部检查的为候选。
候选按 `(received_at, 源行 id)` 升序，同一 `ext_ref` 只保留第一条；
其余候选 → `duplicate_donation_ref`。保留行写入 `ledger_donation` 与一条 `+amount` 台账
（`kind='donation'`、`ref=ext_ref`、`occurred_at=received_at`、`period` 按 +08 自然月）。

### 6.4 拨款支出（源表 `legacy_payouts`）

逐行顺序：`ext_ref` 为空或 >64 → `bad_payout_ref`；`amount_cents` 非正整数（含 0、负数、布尔）→
`non_positive_amount`；`paid_text` 解析失败 → `bad_timestamp`；`grant_code` 不在已导入项目 →
`orphan_payout`。通过者为候选。
候选按 `(paid_at, 源行 id)` 升序，同一 `ext_ref` 只保留第一条，其余 → `duplicate_payout_ref`。
保留候选再按 `(paid_at, 源行 id)` 升序逐条判断：项目 `status != active` → `grant_closed`；
该项目的**已导入支出累计** + 本条金额 > `awarded_cents` → `over_awarded`；否则导入：
`ledger_disbursement` + 一条 `-amount` 台账（`kind='disbursement'`、`ref=ext_ref`、
`occurred_at=paid_at`、`period` 按 +08 自然月）。

### 6.5 隔离与报告

- 每个被隔离的旧行写一条 `ledger_importissue`：`source_table`（`legacy_funds` / `legacy_grants` /
  `legacy_donations` / `legacy_payouts`）、`source_row_id`（旧行 id）、`reason`、`detail`（任意非空说明）、
  `raw_json`（旧行值的 JSON 数组）。**同一旧行只记一个 reason**（按上面每张表的判断顺序先到先记）。
- `reason` 全集（本题实际会出现的 20 种）：
  `bad_fund_field`、`bad_fund_kind`、`duplicate_fund_code`、`bad_grant_awarded`、`bad_grant_status`、
  `unknown_fund`、`duplicate_grant_code`、`bad_donation_ref`、`bad_donor`、`bad_amount`、
  `non_positive_amount`、`bad_timestamp`、`donation_not_posted`、`inactive_fund`、
  `duplicate_donation_ref`、`bad_payout_ref`、`orphan_payout`、`duplicate_payout_ref`、
  `grant_closed`、`over_awarded`（另有保留原因 `bad_grant_field`，给定种子中不出现）。
- 报告结构（键必须齐全；`reasons` 只列出现次数 >0 的原因，键升序；`balances` 覆盖全部已导入基金，键升序）：

```json
{
  "legacy_counts": {"funds": 8, "donations": 40, "grants": 10, "payouts": 18},
  "imported": {"funds": 5, "grants": 5, "donations": 22, "disbursements": 8},
  "quarantined": {"funds": 3, "grants": 5, "donations": 18, "payouts": 10},
  "reasons": {
    "bad_amount": 1, "bad_donation_ref": 2, "bad_donor": 2, "bad_fund_field": 1,
    "bad_fund_kind": 1, "bad_grant_awarded": 2, "bad_grant_status": 1, "bad_payout_ref": 1,
    "bad_timestamp": 5, "donation_not_posted": 2, "duplicate_donation_ref": 2,
    "duplicate_fund_code": 1, "duplicate_grant_code": 1, "duplicate_payout_ref": 2,
    "grant_closed": 1, "inactive_fund": 1, "non_positive_amount": 5, "orphan_payout": 1,
    "over_awarded": 2, "unknown_fund": 2
  },
  "balances": {"F-EDU": 33050, "F-GEN": 123291439, "F-HOPE": 27549, "F-OLD": 0, "F-YOUTH": 220000}
}
```

（上面是本题给定种子的正确报告；`reasons` 的完整 20 项与计数在 `verifier/test_01_migration.py`
的 `EXPECTED_REASONS` 与 `evidence/oracle_expected.txt` 两处独立给出。）

## 7. 性能契约（真实 SQL 条数，不是耗时）

`ledger/middleware.py` 的 `QueryCountMiddleware` 在最外层统计本次请求经 Django 连接执行的
SQL 条数并写入响应头 `X-Grantbook-Queries`。预算（**硬性**，`verifier/test_05_perf.py` 断言）：

- `GET /api/funds`（5 个基金）：≤ 5 条 SQL；`GET /api/funds?active=true`：≤ 5 条；
- `GET /api/funds/<code>`：≤ 5 条；
- `GET /api/donations?fund_code=…&page=1&page_size=5`（第一页与第二页）：≤ 4 条 SQL。

禁止在响应头里写固定数字冒充计数（中间件已给定；不得修改中间件）。

## 8. 判分与验收

判分器 `verifier/` 固定 6 个文件、28 个用例，**不 import 被测应用模块**，只走 `manage.py`、
HTTP 与 psycopg 直查 PostgreSQL。按顺序运行（`m` 组在最前，其绝对数依赖干净迁移库）：

| 组 | 文件 | 数量 | 覆盖 |
|---|---|---|---|
| m 迁移 | `test_01_migration.py` | 6 | 基金/捐赠/拨款/支出的导入、金额与时间口径、去重、隔离原因、报告字面量、守恒、重复执行幂等 |
| c 契约 | `test_02_contract.py` | 7 | 基金/错误体、捐赠创建/重放/409、字段校验文案、基金闸门、退款生命周期、拨款上限、分页与 CSV |
| b 业务 | `test_03_business.py` | 5 | 台账守恒、分次退款上限、多次拨款余额、关账快照与冻结、CSV 排序与区间 |
| r 并发 | `test_04_concurrency.py` | 5 | 跨进程同引用并发、并发冲突裁决、并发拨款不超授予额、并发退款不超退、并发关账 |
| p 性能 | `test_05_perf.py` | 2 | `X-Grantbook-Queries` 预算 |
| g 回归 | `test_06_guards.py` | 3 | legacy 夹具 sha256 与旧库行数、真 PostgreSQL、唯一/外键约束与无脏缓存列 |

验收判据（与工单 AC 对应）：

1. 题包完整：任务说明（本文）、初始 workspace（`main` 分支）、参考解（`solution-ref` / `alt-ref`
   及补丁）、verifier（`verifier/`）齐全；
2. 环境可独立启动、稳定复现（`verifier/harness.py` 一键重建库 + 迁移 + 起服）；
3. verifier 独立设计，覆盖功能与回归，含正确性、并发与查询预算；
4. 不完整实现与规避样本不通过、两套机制不同的正确实现均 28/28（见 `EVIDENCE.md`）；
5. 来源与授权说明见 `SOURCES.md`。

## 9. 初始 workspace 的已知缺陷（`main` 分支，D1–D8）

基线是一份「能跑一半」的半成品，故意保留以下缺陷；参考解把它们全部修掉：

| 编号 | 位置 | 缺陷 |
|---|---|---|
| D1 | `ledger/services.py`（`amount_of` / `time_of`） | 金额用 `int(float(x))` 宽松转换（接受字符串/小数/bool）；无时区时间按 UTC 收下 |
| D2 | `ledger/views.py`（捐赠/退款/拨款 POST） | 幂等只做「存在即返回 200」，同引用不同载荷不回 409、不比较指纹 |
| D3 | `ledger/views.py`（退款） | 不校验累计退款上限，超退直接入账 |
| D4 | `ledger/views.py`（拨款） | 不校验项目剩余额度，超授予额直接入账 |
| D5 | `ledger/views.py`（关账与三类写入） | 关账只写快照不拦已关账期间的写入；快照的发生额取全部历史而非本期 |
| D6 | `ledger/views.py` / `ledger/services.py` | 基金列表/详情与捐赠列表逐行查库（N+1） |
| D7 | `ledger/importer.py` | 迁移只导入基金与捐赠：不去重、不隔离、不写 `ImportIssue`、不导入拨款与支出、报告口径错误 |
| D8 | `ledger/services.py`（`fund_payload`） | 基金余额 = 捐赠 − 支出，漏减退款 |

基线通过用例（5/28）：`c4`、`r1`、`g1`、`g2`、`g3`；其余 23 个失败（见 `EVIDENCE.md`）。
`solution-ref`（行锁 `select_for_update` + 唯一约束兜底 + 裸 SQL 聚合）与 `alt-ref`
（`pg_advisory_xact_lock` 事务级咨询锁 + ORM 聚合 + Python 汇总）是两套机制不同的正确实现，
均 28/28。规避样本（在 `solution-ref` 上单点退化）：`evade-1` 去退款上限、`evade-2` 迁移不查
`state`、`evade-3` 去拨款剩余额度校验、`evade-4` 去支出行锁（并发超支），均被 verifier 判红。

## 10. 边界输入清单（均有对应用例）

空/坏 JSON、缺字段、每字段的非法类型（0、负数、字符串、小数、布尔、null、列表、超长、空白）、
无时区/纯日期/非法时间、未知基金、停用基金、重复引用同/异载荷、等价时区写法、期间边界跨年、
重放发生在关账或停用之后、恰好等于上限与超 1 分、第二次关账、非法期间格式、非法分页参数、
未知基金过滤、CSV 区间与非法日期、迁移中的 20 类隔离原因与重复行取舍、跨进程并发（8228/8229）、
真实 PostgreSQL 多连接并发、查询预算。

## 11. 来源、授权与偏差

见 `SOURCES.md`。要点：全部数据为合成（SEED=20261225），代码为本题原创，不含真实个人信息、
生产数据、凭证或无权交付的第三方内容；授权覆盖 AI 模型训练与评测并允许改写加工。
偏差声明：无前端/截图（本题为 Django + PostgreSQL 后端与数据迁移题，工单未点名页面）；
时间口径固定 UTC+8（题目日期范围内与中国标准时间等价）；数据库为本地 PostgreSQL 17.6 @ 5433。
