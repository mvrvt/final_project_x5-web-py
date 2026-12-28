from fastapi import APIRouter

from app.dependencies import AuthServiceDep
from app.schemas.auth import TokenRequest, TokenResponse
from app.schemas.errors import ErrorResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/token",
    response_model=TokenResponse,
    operation_id="issueToken",
    responses={
        401: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def issue_token(request: TokenRequest, auth_service: AuthServiceDep) -> TokenResponse:
    token = await auth_service.login(request.username, request.password)
    return TokenResponse(access_token=token)
