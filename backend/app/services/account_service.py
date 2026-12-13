"""注销账号：验证口令、挑承接人、清个人数据、删头像与检查点。

为什么单独一个服务而不是塞进 ``AuthService``：

- 口令校验归 ``AuthService``，但注销还要动头像文件与 LangGraph 检查点，
  这两样都不属于「认证」；
- 规则集中在这里：唯一的活跃管理员不能删（删完没人能审批、没人能管成员），
  名下资产必须有人接（否则会出现谁都看不见的孤儿知识库）。
"""

from __future__ import annotations

from app.auth.passwords import verify_password
from app.auth.service import AuthError
from app.core.checkpoint import CheckpointStore
from app.memory.users import AccountPurge, UserRecord, UserRepository
from app.services.avatar_service import AvatarService


class AccountService:
    def __init__(
        self,
        users: UserRepository,
        avatars: AvatarService | None = None,
        checkpoints: CheckpointStore | None = None,
    ) -> None:
        self._users = users
        self._avatars = avatars or AvatarService()
        self._checkpoints = checkpoints

    async def delete(self, user: UserRecord, password: str) -> AccountPurge:
        stored = self._users.get_password_hash(user.user_id)
        if not verify_password(password, stored):
            raise AuthError("密码不正确", code="invalid_credentials", status=400)

        if user.is_admin and self._users.count_admins() <= 1:
            raise AuthError(
                "系统需要至少保留一个可用管理员，无法删除当前账号",
                code="last_admin",
                status=409,
            )

        successor = self._users.first_admin_excluding(user.user_id)
        if successor is None:
            raise AuthError(
                "没有可承接资产的可用管理员，请先新增一个管理员账号",
                code="no_successor",
                status=409,
            )

        purge = self._users.purge(user.user_id, successor_id=successor.user_id)
        # 头像按文件存，库里只留文件名：行删了文件还在，就是一块永远读不到的死数据
        self._avatars.remove_file(user.avatar)
        if self._checkpoints is not None and purge.task_ids:
            await self._checkpoints.delete_threads(purge.task_ids)
        return purge
