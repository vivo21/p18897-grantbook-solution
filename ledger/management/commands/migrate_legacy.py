"""manage.py migrate_legacy [--legacy PATH] [--report PATH]

把旧 SQLite 台账按 TASK.md §6 规则重建导入 PostgreSQL，stdout 输出一行 JSON 报告。
"""
import json

from django.conf import settings
from django.core.management.base import BaseCommand

from ledger import importer


class Command(BaseCommand):
    help = "把 legacy SQLite 台账重建导入 grantbook 新库，并输出 JSON 迁移报告"

    def add_arguments(self, parser):
        parser.add_argument("--legacy", default=None, help="旧 SQLite 文件路径（默认 settings.GRANTBOOK_LEGACY_DB）")
        parser.add_argument("--report", default=None, help="把 JSON 报告另存到此文件")

    def handle(self, *args, **options):
        legacy_path = options["legacy"] or settings.GRANTBOOK_LEGACY_DB
        report = importer.run(legacy_path)
        text = json.dumps(report, ensure_ascii=False, sort_keys=True)
        report_path = options.get("report")
        if report_path:
            with open(report_path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
        self.stdout.write(text)
