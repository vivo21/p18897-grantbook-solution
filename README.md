【p18897 grantbook·重构迁移题】evade-2（规避样本）代码分支 / 2026-12-29

> 本分支只承载规避样本代码；完整题包文档、判分证据与分支 SHA 见 `solution` 分支。

- 在 `solution-ref` 上单点退化：迁移不检查旧行 `state=posted`（`ledger/importer.py`），void/draft 也当已入账导入。
- 预期被 verifier 判红：`m1`–`m6`、`c1`；原始输出见 solution 分支 `evidence/runs/5_evade_2.txt`。
