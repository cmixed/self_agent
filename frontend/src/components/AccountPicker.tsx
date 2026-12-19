import { CloseOutlined, UserOutlined } from '@ant-design/icons'
import { Button, Input } from 'antd'
import type { KeyboardEvent as ReactKeyboardEvent } from 'react'
import { useId, useMemo, useState } from 'react'

import type { SavedAccount } from '../services/auth'
import { accountLabel, filterSavedAccounts, stepAccountIndex } from '../utils/loginAccounts'

export interface AccountPickerProps {
  /** Form.Item 注入的受控值 */
  value?: string
  onChange?: (value: string) => void
  accounts: SavedAccount[]
  placeholder?: string
  autoComplete?: string
  onPick: (item: SavedAccount) => void
  onForget: (account: string) => void
}

/**
 * 账号输入 + 已保存账号下拉列表。
 *
 * - 聚焦时展示全部已保存账号（按最近登录排序），输入后按账号 / 昵称过滤；
 * - ↑ / ↓ 移动高亮，Enter 填入账号与已保存密码，Esc 收起；
 * - 每行右侧 × 只移除本机记录（阻止冒泡，不会误选中）。
 */
export default function AccountPicker({
  value,
  onChange,
  accounts,
  placeholder = '用户名或邮箱',
  autoComplete = 'username',
  onPick,
  onForget,
}: AccountPickerProps) {
  const [open, setOpen] = useState(false)
  const [searching, setSearching] = useState(false)
  const [active, setActive] = useState(0)
  const listId = useId()

  const visible = useMemo(
    () => (searching ? filterSavedAccounts(accounts, value ?? '') : accounts),
    [accounts, searching, value],
  )
  const activeIndex = visible.length === 0 ? -1 : Math.min(Math.max(active, 0), visible.length - 1)

  const close = () => {
    setOpen(false)
    setSearching(false)
  }

  const choose = (item: SavedAccount) => {
    onChange?.(item.account)
    onPick(item)
    close()
  }

  const handleKeyDown = (event: ReactKeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      if (!open && visible.length > 0) {
        setOpen(true)
        setSearching(false)
        setActive(event.key === 'ArrowDown' ? 0 : visible.length - 1)
        return
      }
      if (visible.length === 0) return
      setActive(stepAccountIndex(activeIndex, event.key === 'ArrowDown' ? 1 : -1, visible.length))
      return
    }
    if (event.key === 'Enter' && open && activeIndex >= 0) {
      event.preventDefault()
      choose(visible[activeIndex])
      return
    }
    if (event.key === 'Escape' && open) {
      event.preventDefault()
      close()
    }
  }

  return (
    <div className="login-account-picker">
      <Input
        size="large"
        prefix={<UserOutlined />}
        placeholder={placeholder}
        autoComplete={autoComplete}
        value={value}
        role="combobox"
        aria-expanded={open}
        aria-controls={listId}
        aria-autocomplete="list"
        onFocus={() => {
          setOpen(accounts.length > 0)
          setSearching(false)
          const current = accounts.findIndex((item) => item.account === value)
          setActive(current >= 0 ? current : 0)
        }}
        onBlur={() => {
          // 延迟收起，让列表项的 mousedown / click 先完成
          window.setTimeout(close, 120)
        }}
        onChange={(event) => {
          onChange?.(event.target.value)
          setSearching(true)
          setActive(0)
          setOpen(accounts.length > 0)
        }}
        onKeyDown={handleKeyDown}
      />
      {open && visible.length > 0 ? (
        <div className="login-account-panel" role="listbox" id={listId}>
          {visible.map((item, index) => (
            <div
              key={item.account}
              role="option"
              aria-selected={index === activeIndex}
              className={`login-account-item${index === activeIndex ? ' is-active' : ''}`}
              onMouseEnter={() => setActive(index)}
              onMouseDown={(event) => {
                // 防止输入框失焦触发关闭
                event.preventDefault()
              }}
              onClick={() => choose(item)}
            >
              <span className="login-account-item__main">
                <span className="login-account-item__name">{accountLabel(item)}</span>
                {index === 0 && !searching ? (
                  <span className="login-account-item__meta">上次登录</span>
                ) : item.password ? (
                  <span className="login-account-item__meta">已保存密码</span>
                ) : null}
              </span>
              <Button
                type="text"
                size="small"
                className="login-account-item__remove"
                aria-label={`移除已保存账号 ${item.account}`}
                icon={<CloseOutlined />}
                onMouseDown={(event) => {
                  event.preventDefault()
                  event.stopPropagation()
                }}
                onClick={(event) => {
                  event.stopPropagation()
                  onForget(item.account)
                  setActive(0)
                }}
              />
            </div>
          ))}
        </div>
      ) : null}
    </div>
  )
}
