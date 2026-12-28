# vendor/wheels —— 离线依赖缓存（cp313 win_amd64，Python 3.13.x）

来源：PyPI 官方分发文件原样下载（`pip download -d vendor/wheels -r requirements.txt`，2026-12-29）。
用途：Python 3.13.x 的全新克隆可完全离线安装（`pip install --no-index --find-links vendor/wheels -r requirements.txt`）。
其它 Python 版本（如 3.10）不匹配 `psycopg_binary-…-cp313-…`，由 `verifier/run.sh` 回退在线 pip。
各 wheel 的许可元数据与随包许可文件已解出到 `vendor/wheels/licenses/<包名-版本>/`（文件内容保持原样）。

| wheel | 包 | 版本 | 许可（METADATA） | 随包许可文件 |
|---|---|---|---|---|
| asgiref-3.14.0-py3-none-any.whl | asgiref | 3.14.0 | BSD-3-Clause | LICENSE |
| colorama-0.4.6-py2.py3-none-any.whl | colorama | 0.4.6 | OSI Approved :: BSD License | LICENSE.txt |
| django-5.1.15-py3-none-any.whl | Django | 5.1.15 | BSD-3-Clause | LICENSE, LICENSE.python |
| iniconfig-2.3.1-py3-none-any.whl | iniconfig | 2.3.1 | MIT | LICENSE |
| packaging-26.4-py3-none-any.whl | packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | LICENSE, LICENSE.APACHE, LICENSE.BSD |
| pluggy-1.7.0-py3-none-any.whl | pluggy | 1.7.0 | MIT | LICENSE |
| psycopg-3.3.11-py3-none-any.whl | psycopg | 3.3.11 | LGPL-3.0-only | LICENSE.txt |
| psycopg_binary-3.3.11-cp313-cp313-win_amd64.whl | psycopg-binary | 3.3.11 | LGPL-3.0-only | LICENSE.txt |
| pygments-2.21.1-py3-none-any.whl | Pygments | 2.21.1 | BSD-2-Clause | LICENSE |
| pytest-9.2.0-py3-none-any.whl | pytest | 9.2.0 | MIT | LICENSE |
| sqlparse-0.6.1-py3-none-any.whl | sqlparse | 0.6.1 | OSI Approved :: BSD License | LICENSE |
| tzdata-2026.6-py2.py3-none-any.whl | tzdata | 2026.6 | Apache-2.0 | LICENSE, LICENSE_APACHE |

说明：`Django`（BSD-3-Clause）、`psycopg`/`psycopg_binary`（LGPL-3.0）、`pytest`（MIT）、
`tzdata`（Apache-2.0）、`asgiref`（BSD-3-Clause）、`sqlparse`（BSD-3-Clause）、`colorama`（BSD-3-Clause）、
`iniconfig`（MIT）、`packaging`（Apache-2.0 或 BSD-2-Clause）、`pluggy`（MIT）、`pygments`（BSD-2-Clause）
为各自版权人所有；本题包只原样分发其 PyPI wheel，未修改其源码。
