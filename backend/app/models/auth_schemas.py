"""登录与成员管理的请求/响应模型。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    account: str = Field(description="用户名或邮箱")
    password: str


class RegisterRequest(BaseModel):
    """开放注册：新账号固定为 member / active，不接受客户端指定角色。"""

    username: str = Field(min_length=1, max_length=32, description="登录用户名")
    display_name: str = Field(default="", max_length=32, description="展示昵称，留空同用户名")
    email: str | None = Field(
        default=None, max_length=254, description="可选；绑定后才能自助重置密码"
    )
    password: str = Field(min_length=1, description="登录密码，至少 8 位")


class AuthConfigResponse(BaseModel):
    """未登录即可读取的认证能力开关（决定登录页显示哪些入口）。"""

    registration_enabled: bool
    password_reset_enabled: bool
    # 邮件服务是否可用：验证码登录 / 绑定邮箱 / 找回密码共用同一 SMTP 配置
    email_code_enabled: bool
    min_password_length: int


class MemberOut(BaseModel):
    user_id: str
    username: str | None = None
    display_name: str
    email: str | None = None
    role: str
    status: str
    created_at: str
    last_login_at: str | None = None
    # 头像文件名（非空即有头像）；前端用 `/api/profile/avatar/{user_id}` 取图，
    # 文件名同时充当缓存键——换头像换名，旧缓存自然失效。
    avatar: str | None = None


class LoginResponse(BaseModel):
    token: str
    expires_at: str
    user: MemberOut


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


class ResetRequestRequest(BaseModel):
    account: str


class EmailCodeRequestResponse(BaseModel):
    """验证码发送结果（找回密码 / 验证码登录 / 绑定邮箱共用同一形状）。"""

    sent: bool
    email_hint: str | None = None
    message: str
    # 冷却期内重复请求时返回还需等待的秒数；0 表示无需等待
    retry_after: int = 0


class ResetConfirmRequest(BaseModel):
    account: str
    code: str
    new_password: str


class EmailLoginHintRequest(BaseModel):
    """验证码登录：按用户名（或邮箱）查询该账号的预留邮箱脱敏线索。"""

    account: str = Field(max_length=254, description="用户名或邮箱")


class EmailLoginHintResponse(BaseModel):
    """该账号的「预留邮箱」脱敏线索；账号不存在 / 停用 / 未绑定邮箱时为 null。"""

    email_hint: str | None = None


class EmailLoginRequest(BaseModel):
    email: str = Field(max_length=254, description="已绑定账号的邮箱")
    account: str | None = Field(
        default=None, max_length=254, description="用户名或邮箱；带上时按该账号的预留邮箱比对"
    )


class EmailLoginConfirmRequest(BaseModel):
    email: str = Field(max_length=254, description="已绑定账号的邮箱")
    code: str = Field(max_length=12, description="6 位邮箱验证码")


class BindEmailRequest(BaseModel):
    """绑定 / 更换邮箱：需要当前密码，验证码发往新邮箱。"""

    email: str = Field(max_length=254, description="要绑定或更换成的新邮箱")
    current_password: str = Field(description="当前登录密码")


class BindEmailConfirmRequest(BaseModel):
    email: str = Field(max_length=254, description="与发送验证码时一致的新邮箱")
    code: str = Field(max_length=12, description="6 位邮箱验证码")


class CreateMemberRequest(BaseModel):
    username: str
    display_name: str = ""
    email: str | None = None
    password: str
    role: str = "member"


class UpdateProfileRequest(BaseModel):
    """自己改自己的资料（昵称 / 用户名）。

    改登录名是敏感操作，必须带当前密码；只改昵称时 `current_password` 可省略。
    """

    display_name: str | None = None
    username: str | None = None
    current_password: str | None = None


class UpdateMemberRequest(BaseModel):
    display_name: str | None = None
    email: str | None = None
    role: str | None = None
    status: str | None = None


class AdminResetPasswordRequest(BaseModel):
    new_password: str


class DeleteAccountRequest(BaseModel):
    """注销自己的账号：必须再输一次密码，避免拿着未锁屏的会话误点。"""

    password: str = Field(min_length=1, description="当前登录密码")


class DeleteAccountResponse(BaseModel):
    """注销结果：谁接下了资产，以及各表清理了多少行。"""

    successor_id: str
    deleted: dict[str, int] = Field(default_factory=dict)


class MemberListResponse(BaseModel):
    items: list[MemberOut]
