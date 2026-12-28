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
