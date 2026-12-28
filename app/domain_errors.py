class DomainError(Exception):
    default_code = "INTERNAL_ERROR"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        details: list[dict[str, str]] | None = None,
    ):
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        self.details = details or []


class AuthenticationError(DomainError):
    default_code = "UNAUTHORIZED"


class ForbiddenError(DomainError):
    default_code = "FORBIDDEN"


class NotFoundError(DomainError):
    default_code = "NOT_FOUND"


class ConflictError(DomainError):
    default_code = "CONFLICT"


class ValidationError(DomainError):
    default_code = "VALIDATION_ERROR"


class InvalidRequestError(DomainError):
    default_code = "INVALID_REQUEST"
