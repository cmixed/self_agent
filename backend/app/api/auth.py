"""登录、注册、登出、改密、验证码登录、邮箱绑定与重置接口。

约定：
- 除 ``/api/auth/login``、``/api/auth/register``、``/api/auth/config``、
  ``/api/auth/reset/*``、``/api/auth/email-login/*`` 外，其余接口都需要登录态。
- 错误一律用 HTTP 状态码 + ``detail`` 文案，前端 ``ApiError`` 直接展示。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status

from app.api.deps import (
    build_auth_service,
    build_user_repository,
    get_checkpoint_store,
    get_current_user,
)
from app.auth.passwords import MIN_PASSWORD_LENGTH
from app.auth.service import AuthError, EmailCodeOutcome
from app.core.config import get_settings
from app.core.logging import get_logger
from app.memory.users import UserRecord
from app.models.auth_schemas import (
    AuthConfigResponse,
    BindEmailConfirmRequest,
    BindEmailRequest,
    ChangePasswordRequest,
    DeleteAccountRequest,
    DeleteAccountResponse,
    EmailCodeRequestResponse,
    EmailLoginConfirmRequest,
    EmailLoginHintRequest,
    EmailLoginHintResponse,
    EmailLoginRequest,
    LoginRequest,
    LoginResponse,
    MemberOut,
    RegisterRequest,
    ResetConfirmRequest,
    ResetRequestRequest,
)
from app.services.account_service import AccountService
from app.services.avatar_service import AvatarService

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = get_logger(__name__)


def to_member(user: UserRecord) -> MemberOut:
    return MemberOut(
        user_id=user.user_id,
        username=user.username,
        display_name=user.display_name,
        email=user.email,
        role=user.role,
        status=user.status,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
        avatar=user.avatar,
    )


def _http_error(exc: AuthError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=exc.message)


def _code_response(
    outcome: EmailCodeOutcome | None, *, generic_message: str
) -> EmailCodeRequestResponse:
    """验证码请求结果 → 响应。``None`` = 账号 / 邮箱不可用，统一给通用提示。"""
    if outcome is None:
        return EmailCodeRequestResponse(sent=False, email_hint=None, message=generic_message)
    if not outcome.sent:
        return EmailCodeRequestResponse(
            sent=False,
            email_hint=None,
            message=f"发送过于频繁，请 {outcome.retry_after} 秒后重试",
            retry_after=outcome.retry_after,
        )
    return EmailCodeRequestResponse(
        sent=True,
        email_hint=outcome.email_hint,
        message=f"验证码已发送至 {outcome.email_hint}",
    )


@router.get("/config", response_model=AuthConfigResponse)
async def auth_config() -> AuthConfigResponse:
    """公开的认证能力开关：登录页据此决定是否展示注册 / 验证码 / 找回密码入口。"""
    settings = get_settings()
    return AuthConfigResponse(
        registration_enabled=settings.auth_allow_registration,
        password_reset_enabled=settings.smtp_configured,
        email_code_enabled=settings.smtp_configured,
        min_password_length=MIN_PASSWORD_LENGTH,
    )


@router.post("/register", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest) -> LoginResponse:
    service = build_auth_service()
    try:
        result = service.register(
            username=payload.username,
            display_name=payload.display_name,
            email=payload.email,
            password=payload.password,
        )
    except AuthError as exc:
        raise _http_error(exc) from exc
    return LoginResponse(
        token=result.token, expires_at=result.expires_at, user=to_member(result.user)
    )


@router.post("/login", response_model=LoginResponse)
async def login(payload: LoginRequest) -> LoginResponse:
    service = build_auth_service()
    try:
        result = service.login(payload.account, payload.password)
    except AuthError as exc:
        raise _http_error(exc) from exc
    return LoginResponse(
        token=result.token, expires_at=result.expires_at, user=to_member(result.user)
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    authorization: str | None = Header(default=None),
) -> Response:
    scheme, _, token = (authorization or "").partition(" ")
    if token and scheme.lower() == "bearer":
        build_auth_service().logout(token.strip())
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=MemberOut)
async def me(user: UserRecord = Depends(get_current_user)) -> MemberOut:
    return to_member(user)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    payload: ChangePasswordRequest,
    user: UserRecord = Depends(get_current_user),
) -> Response:
    try:
        build_auth_service().change_password(
            user.user_id, payload.old_password, payload.new_password
        )
    except AuthError as exc:
        raise _http_error(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/reset/request", response_model=EmailCodeRequestResponse)
async def request_reset(payload: ResetRequestRequest) -> EmailCodeRequestResponse:
    """发送找回密码验证码。账号不存在时同样返回成功提示，避免枚举账号。"""
    service = build_auth_service()
    try:
        outcome = await service.request_reset(payload.account)
    except AuthError as exc:
        raise _http_error(exc) from exc
    return _code_response(
        outcome,
        generic_message="如果该账号已绑定邮箱，验证码已发送；未绑定邮箱请联系管理员重置",
    )


@router.post("/reset/confirm", status_code=status.HTTP_204_NO_CONTENT)
async def confirm_reset(payload: ResetConfirmRequest) -> Response:
    try:
        build_auth_service().confirm_reset(payload.account, payload.code, payload.new_password)
    except AuthError as exc:
        raise _http_error(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/email-login/hint", response_model=EmailLoginHintResponse)
async def email_login_hint(payload: EmailLoginHintRequest) -> EmailLoginHintResponse:
    """公开：按用户名（或邮箱）查询该账号的预留邮箱脱敏线索（前后几位 + 星号）。

    登录页先让用户填用户名，再据此提示该账号预留邮箱的前后几位；用户补全完整邮箱后
    走 ``email-login/request`` 比对。接口只返回掩码后的地址，不返回完整邮箱；
    账号不存在 / 停用 / 未绑定邮箱统一返回 null。
    """
    return EmailLoginHintResponse(
        email_hint=build_auth_service().reserved_email_hint(payload.account)
    )


@router.post("/email-login/request", response_model=EmailCodeRequestResponse)
async def request_email_login(payload: EmailLoginRequest) -> EmailCodeRequestResponse:
    """发送邮箱登录验证码。

    只有完整邮箱与该账号（请求带 ``account`` 时）的预留邮箱完全一致才真的发码；
    不一致 / 未绑定 / 已停用统一返回 ``sent=false`` 且 ``email_hint`` 为空，文案明确
    告知「验证码未发送」，不会回显预留邮箱线索。
    """
    service = build_auth_service()
    try:
        outcome = await service.request_email_login(payload.email, payload.account)
    except AuthError as exc:
        raise _http_error(exc) from exc
    return _code_response(outcome, generic_message="邮箱与预留邮箱不一致，验证码未发送")


@router.post("/email-login/confirm", response_model=LoginResponse)
async def confirm_email_login(payload: EmailLoginConfirmRequest) -> LoginResponse:
    """邮箱验证码登录：成功返回与密码登录相同的令牌与成员信息。"""
    service = build_auth_service()
    try:
        result = service.confirm_email_login(payload.email, payload.code)
    except AuthError as exc:
        raise _http_error(exc) from exc
    return LoginResponse(
        token=result.token, expires_at=result.expires_at, user=to_member(result.user)
    )


@router.post("/email/request", response_model=EmailCodeRequestResponse)
async def request_bind_email(
    payload: BindEmailRequest,
    user: UserRecord = Depends(get_current_user),
) -> EmailCodeRequestResponse:
    """绑定 / 更换邮箱：验证当前密码后，往新邮箱发送验证码。"""
    service = build_auth_service()
    try:
        outcome = await service.request_bind_email(
            user.user_id, payload.email, payload.current_password
        )
    except AuthError as exc:
        raise _http_error(exc) from exc
    return _code_response(outcome, generic_message="邮箱不可用，无法发送验证码")


@router.post("/email/confirm", response_model=MemberOut)
async def confirm_bind_email(
    payload: BindEmailConfirmRequest,
    user: UserRecord = Depends(get_current_user),
) -> MemberOut:
    """校验验证码并把邮箱写入当前账号。"""
    service = build_auth_service()
    try:
        updated = service.confirm_bind_email(user.user_id, payload.email, payload.code)
    except AuthError as exc:
        raise _http_error(exc) from exc
    return to_member(updated)


@router.delete("/account", response_model=DeleteAccountResponse)
async def delete_account(
    payload: DeleteAccountRequest,
    user: UserRecord = Depends(get_current_user),
) -> DeleteAccountResponse:
    """注销自己的账号（不可恢复）。

    - 需要再输一次密码：会话被他人接管时，不能凭一个有效令牌就把账号删掉；
    - 唯一的可用管理员不能删（删完没人能审批共享、管理成员）；
    - 名下知识库 / 资料集 / 分组转给最早的管理员，个人数据（任务、记忆、偏好、
      密钥、令牌、组关系、生效中的共享授予、提案）一并清掉，头像与检查点也删。
    """
    service = AccountService(build_user_repository(), AvatarService(), get_checkpoint_store())
    try:
        purge = await service.delete(user, payload.password)
    except AuthError as exc:
        raise _http_error(exc) from exc
    logger.info(
        "注销账号",
        extra={
            "event": "account_deleted",
            "user_id": user.user_id,
            "successor_id": purge.successor_id,
            **{f"deleted_{key}": value for key, value in purge.counts.items()},
            "status": "ok",
        },
    )
    return DeleteAccountResponse(successor_id=purge.successor_id, deleted=purge.counts)
