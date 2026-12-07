class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)

class NotFoundError(AppError):
    status_code = 404
    code = "not_found"

class ConflictError(AppError):
    status_code = 409
    code = "conflict"

class RunInProgressError(AppError):
    status_code = 409
    code = "run_in_progress"

class BusinessRuleError(AppError):
    status_code = 422
    code = "business_rule_violation"

class UnauthorizedError(AppError):
    status_code = 401
    code = "unauthorized"

class ForbiddenError(AppError):
    status_code = 403
    code = "forbidden"

class ExternalServiceError(AppError):
    status_code = 502
    code = "external_service_error"

class PayloadTooLargeError(AppError):
    status_code = 413
    code = "payload_too_large"