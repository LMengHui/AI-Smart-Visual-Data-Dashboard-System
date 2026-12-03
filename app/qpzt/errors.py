class ApiError(Exception):
    def __init__(self, message, code=400, detail=None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.detail = detail or {}

    def payload(self):
        body = {"code": self.code, "msg": self.message}
        if self.detail:
            body["detail"] = self.detail
        return body


class NotFound(ApiError):
    def __init__(self, message="记录不存在"):
        super().__init__(message, 404)


class Denied(ApiError):
    def __init__(self, message="没有操作权限"):
        super().__init__(message, 403)


class Unauthorized(ApiError):
    def __init__(self, message="登录状态已失效"):
        super().__init__(message, 401)


class Conflict(ApiError):
    def __init__(self, message="数据冲突"):
        super().__init__(message, 409)


class ValidationFailed(ApiError):
    def __init__(self, message, fields=None):
        super().__init__(message, 422, {"fields": fields or []})


ERROR_MAP = {
    400: "参数不合法",
    401: "未登录",
    403: "无权限",
    404: "资源不存在",
    409: "数据冲突",
    422: "校验未通过",
    500: "服务内部错误",
}


def wrap_unexpected(exc):
    text = str(exc) or exc.__class__.__name__
    return ApiError(text, 500)
