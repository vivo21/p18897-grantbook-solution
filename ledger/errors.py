"""接口业务错误：统一为 {"detail": "<中文说明>"}。"""


class ApiError(Exception):
    def __init__(self, status, detail):
        super().__init__(detail)
        self.status = status
        self.detail = detail
