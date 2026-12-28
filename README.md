【p18897 grantbook·重构迁移题】solution-ref（参考实现 A）代码分支 / 2026-12-29

> 本分支只承载参考实现 A 的代码与判分器；完整题包文档（TASK.md、README、EVIDENCE、SELF-CHECK、SOURCES）、
> 判分证据与分支 SHA 见 `solution` 分支。做题者工作区是独立仓库
> `vivo21/p18897-grantbook-migration` 的 `solver` 分支（不含参考解）。

- 参考实现 A：`ledger/views.py`（薄视图、溢出安全的 CSV 日期边界、page 上界 10^12、JSON 400/404/500、
  `DataError` → 422 JSON）、`ledger/services.py`（金额 1..2^63-1、带时区且可表示范围校验、
  `select_for_update` 行锁、幂等指纹与 409、`SUM` 保持 numeric 后转 Python int、关账串行化与
  numeric(40,0) 快照）、`ledger/importer.py`（TASK §6 重建式迁移 + 20 类隔离）。
- 与 `solution` 分支的关系：`solution/apply.patch` 应用后 `ledger/` 树与本分支逐字节一致。
- 判分：与 `solution` 分支同一份 verifier（7 个测试文件 32 例：m/c/b/r/p/g/e）；
  本分支整套 32/32、32 例逐例隔离 32/32，原始输出在 solution 分支 `evidence/`。
