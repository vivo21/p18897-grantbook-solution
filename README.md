【p18897 grantbook·重构迁移题】alt-ref（参考实现 B）代码分支 / 2026-12-29

> 本分支只承载参考实现 B 的代码与判分器；完整题包文档（TASK.md、README、EVIDENCE、SELF-CHECK、SOURCES）、
> 判分证据与分支 SHA 见 `solution` 分支。做题者工作区是独立仓库
> `vivo21/p18897-grantbook-migration` 的 `solver` 分支（不含参考解）。

- 参考实现 B（与 A 机制不同）：`ledger/services.py` 用 `pg_advisory_xact_lock` 事务级咨询锁
  （幂等键 / 基金 / 拨款项目 / 会计期间）做互斥，余额与累计用 Django ORM `Sum` + Python `int` 汇总，
  关账快照用 ORM 聚合；`ledger/views.py` 与 A 共用同一薄视图（CSV 日期边界、page 上界、JSON 错误体）；
  `ledger/importer.py` 与 A 同一份重建式迁移。
- 与 `solution` 分支的关系：`alt/fix.patch` 应用后 `ledger/` 树与本分支逐字节一致。
- 判分：与 `solution` 分支同一份 verifier（7 个测试文件 32 例：m/c/b/r/p/g/e）；
  本分支整套 32/32、32 例逐例隔离 32/32，原始输出在 solution 分支 `evidence/`。

- 2026-12-30 v4（订单消息 #6182）：`ledger/util.py` 的 `iso_z` / `local_period` / `local_date_str` 与 CSV 发生日期改为显式四位年份格式化（不依赖平台 `strftime("%Y")` 的补零行为）；e4 增加年 1 CSV 日期断言；两套参考解在 Windows 3.13.14 与 Linux 3.12 / PostgreSQL 17.6 均复测 32/32。
