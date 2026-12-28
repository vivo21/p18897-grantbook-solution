# legacy —— 旧 SQLite 台账系统（契约对照用的现场）

本目录是重构前的旧系统遗留物，只在迁移时被读取，判分期**不启动**它：

- `seed_legacy.py`：确定性生成 `legacy.sqlite3`（SEED=20261225），全部为合成数据。
- `legacy_site/`：旧 Django 单体（SQLite）的模型与胖视图，用于只读对照旧字段与旧口径；
  新接口不得要求启动旧服务。
- 旧表 `legacy_funds.cached_balance_cents` 是旧系统的**脏缓存**（与流水不一致），
  迁移时不得采信；余额必须由新台账 `ledger_ledgerentry` 汇总得到。

旧表的字段与每条异常行的处置规则见仓库根目录 `TASK.md` §6。
