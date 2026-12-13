"""成员头像的落盘与读取。

设计取舍：

- **存文件而不是 base64**：成员列表每次都要带头像，二进制塞进 JSON 会把团队页拖慢；
  库里只记文件名，取图走独立接口，可以走浏览器缓存。
- **文件名带随机后缀**：换头像就换名字，前端按文件名做缓存键，天然拿到新图，
  不需要额外的版本号列；旧文件当场删掉，不留垃圾。
- **类型靠魔数判定**，不看扩展名、也不信 `Content-Type`：上传接口收到的文件名是
  客户端说的，唯一可信的是字节本身。只接受 PNG / JPEG 两种（需求范围）。
- 不引入 Pillow：本项目不需要缩放 / 裁切，加一个图像库只为读尺寸不值。
  因此**不做 EXIF 清理**，如果以后要展示大图或对外发布，再补这一步。
"""

from __future__ import annotations

import uuid
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# 头像上限 2MB：手机直出照片通常 2–5MB，超了让用户先裁一下，比默默压缩更可控。
MAX_AVATAR_BYTES = 2 * 1024 * 1024

# 魔数 → 扩展名。JPEG 以 FF D8 FF 开头，PNG 是固定 8 字节签名。
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_JPEG_MAGIC = b"\xff\xd8\xff"

EXT_CONTENT_TYPE = {"png": "image/png", "jpg": "image/jpeg"}


class AvatarError(Exception):
    """头像校验 / 读写的可预期错误。"""

    def __init__(self, message: str, *, code: str = "avatar_error", status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


def detect_extension(data: bytes) -> str | None:
    """按魔数判断图片类型；不是 PNG / JPEG 就返回 None。"""
    if data.startswith(_PNG_MAGIC):
        return "png"
    if data.startswith(_JPEG_MAGIC):
        return "jpg"
    return None


def content_type_of(name: str) -> str:
    suffix = Path(name).suffix.lstrip(".").lower()
    return EXT_CONTENT_TYPE.get(suffix, "application/octet-stream")


class AvatarService:
    """头像文件的生命周期：校验 → 落盘 → 读取 → 删除。"""

    def __init__(self, directory: Path | None = None) -> None:
        self._directory = directory or get_settings().avatars_dir

    @property
    def directory(self) -> Path:
        return self._directory

    def save(self, user_id: str, data: bytes, *, previous: str | None = None) -> str:
        """校验并写入，返回新文件名。"""
        if not data:
            raise AvatarError("上传的文件是空的", code="empty_file", status=400)
        if len(data) > MAX_AVATAR_BYTES:
            raise AvatarError(
                f"头像不能超过 {MAX_AVATAR_BYTES // (1024 * 1024)}MB",
                code="too_large",
                status=413,
            )
        extension = detect_extension(data)
        if extension is None:
            raise AvatarError("只支持 JPG / PNG 图片", code="unsupported_type", status=415)

        self._directory.mkdir(parents=True, exist_ok=True)
        name = f"{user_id}-{uuid.uuid4().hex[:8]}.{extension}"
        (self._directory / name).write_bytes(data)
        if previous and previous != name:
            self.remove_file(previous)
        return name

    def path_of(self, name: str | None) -> Path | None:
        """库里的文件名 → 磁盘路径；不存在或越界都返回 None。"""
        if not name:
            return None
        candidate = (self._directory / Path(name).name).resolve()
        # 只允许直接子文件：库里存的是文件名，不接受任何路径片段
        if candidate.parent != self._directory.resolve() or not candidate.is_file():
            return None
        return candidate

    def remove_file(self, name: str | None) -> None:
        path = self.path_of(name)
        if path is None:
            return
        try:
            path.unlink()
        except OSError:  # 删不掉不影响换图，最多留一个孤儿文件
            logger.warning(
                "删除旧头像失败",
                extra={"event": "avatar_delete_failed", "status": "warning", "file": path.name},
            )
