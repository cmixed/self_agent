import { Avatar } from 'antd'
import { useEffect, useState } from 'react'

import { authFetch } from '../services/auth'

/**
 * 带头像的成员标识。
 *
 * 头像接口需要登录态，`<img src>` 带不了 Authorization，所以这里用 fetch 取 blob
 * 再转 object URL。好处是权限口径与其它接口一致（不为了头像开一个公开端点）。
 *
 * 缓存键是 `user_id:avatar`——后端换头像会换文件名，所以缓存自动失效，不需要版本号。
 * object URL 全进程复用（头像只有几十 KB，且用户数有限），不做逐组件回收。
 */

const cache = new Map<string, string>()
const inflight = new Map<string, Promise<string | null>>()

function cacheKey(userId: string, avatar: string): string {
  return `${userId}:${avatar}`
}

async function fetchAvatar(userId: string, avatar: string): Promise<string | null> {
  const key = cacheKey(userId, avatar)
  const cached = cache.get(key)
  if (cached) return cached
  const pending = inflight.get(key)
  if (pending) return pending

  const task = (async () => {
    try {
      const response = await authFetch(`/api/profile/avatar/${encodeURIComponent(userId)}`)
      if (!response.ok) return null
      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      cache.set(key, url)
      return url
    } catch {
      // 头像取不到不是错误：回退到昵称首字，下次挂载再试
      return null
    } finally {
      inflight.delete(key)
    }
  })()
  inflight.set(key, task)
  return task
}

export interface AvatarUser {
  user_id: string
  display_name: string
  avatar?: string | null
}

export default function UserAvatar({
  user,
  size = 28,
  className,
}: {
  user: AvatarUser | null | undefined
  size?: number
  className?: string
}) {
  const avatar = user?.avatar ?? ''
  const userId = user?.user_id ?? ''
  const [url, setUrl] = useState<string | null>(() =>
    avatar && userId ? (cache.get(cacheKey(userId, avatar)) ?? null) : null,
  )

  useEffect(() => {
    if (!userId || !avatar) {
      setUrl(null)
      return
    }
    const key = cacheKey(userId, avatar)
    const cached = cache.get(key)
    if (cached) {
      setUrl(cached)
      return
    }
    let alive = true
    setUrl(null)
    void fetchAvatar(userId, avatar).then((next) => {
      if (alive && next) setUrl(next)
    })
    return () => {
      alive = false
    }
  }, [userId, avatar])

  return (
    <Avatar
      size={size}
      src={url ?? undefined}
      className={className}
      alt={user?.display_name || '成员头像'}
    >
      {(user?.display_name || '?').slice(0, 1).toUpperCase()}
    </Avatar>
  )
}
