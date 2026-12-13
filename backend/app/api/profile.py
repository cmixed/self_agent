"""个人资料：自己改自己的昵称 / 用户名，上传头像；读取任意成员的头像。

为什么单独一个路由而不是塞进 `/api/members`：

- `/api/members` 整个路由需要管理员（成员维护），而这里做的是**每个人对自己**的操作；
- 头像读取又是「任何登录成员都能读别人的」——三种权限口径放在一起，
  靠 `require_admin` 兜底会很容易写错，分开反而更清楚。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from app.api.auth import to_member
from app.api.deps import build_auth_service, build_user_repository, get_current_user
from app.auth.service import AuthError
from app.memory.users import UserRecord
from app.models.auth_schemas import MemberOut, UpdateProfileRequest
from app.services.avatar_service import AvatarError, AvatarService, content_type_of

router = APIRouter(prefix="/api/profile", tags=["profile"])


def _http_error(exc: AuthError | AvatarError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=exc.message)


@router.patch("", response_model=MemberOut)
async def update_profile(
    payload: UpdateProfileRequest,
    user: UserRecord = Depends(get_current_user),
) -> MemberOut:
    """改昵称不需要密码；改用户名（登录名）必须带当前密码。"""
    try:
        updated = build_auth_service().update_self(
            user.user_id,
            display_name=payload.display_name,
            username=payload.username,
            current_password=payload.current_password,
        )
    except AuthError as exc:
        raise _http_error(exc) from exc
    return to_member(updated)


@router.post("/avatar", response_model=MemberOut)
async def upload_avatar(
    file: UploadFile = File(..., description="PNG 或 JPEG，≤2MB"),
    user: UserRecord = Depends(get_current_user),
) -> MemberOut:
    data = await file.read()
    service = AvatarService()
    try:
        name = service.save(user.user_id, data, previous=user.avatar)
    except AvatarError as exc:
        raise _http_error(exc) from exc
    updated = build_auth_service().set_avatar(user.user_id, name)
    return to_member(updated)


@router.delete("/avatar", response_model=MemberOut)
async def delete_avatar(user: UserRecord = Depends(get_current_user)) -> MemberOut:
    if user.avatar:
        AvatarService().remove_file(user.avatar)
    updated = build_auth_service().set_avatar(user.user_id, None)
    return to_member(updated)


@router.get("/avatar/{user_id}")
async def read_avatar(
    user_id: str,
    _: UserRecord = Depends(get_current_user),
) -> FileResponse:
    """按 user_id 取头像。

    文件名进查询参数之外的路径会让缓存键不稳定，所以缓存靠 `member.avatar`
    （换头像换名）驱动；这里只需要 `private` 缓存 + `nosniff`。
    """
    user = build_user_repository().get_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="成员不存在")
    path = AvatarService().path_of(user.avatar)
    if path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="该成员还没有头像")
    return FileResponse(
        path,
        media_type=content_type_of(path.name),
        headers={
            "Cache-Control": "private, max-age=300",
            "X-Content-Type-Options": "nosniff",
        },
    )
