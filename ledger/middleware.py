"""查询计数中间件：每个响应带 X-Grantbook-Queries（TASK.md §7）。

计的是本次请求处理期间真实执行的 SQL 语句条数（含会话之外一切经 Django 连接执行的语句）。
"""
from django.db import connection
from django.test.utils import CaptureQueriesContext


class QueryCountMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        with CaptureQueriesContext(connection) as ctx:
            response = self.get_response(request)
        try:
            response["X-Grantbook-Queries"] = str(len(ctx.captured_queries))
        except Exception:
            # 流式响应的迭代查询无法在返回前计数；仅在能设置时写入
            pass
        return response
