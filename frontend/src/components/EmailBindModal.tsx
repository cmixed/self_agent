import { MailOutlined } from '@ant-design/icons'
import { Alert, App, Button, Form, Input, Modal, Typography } from 'antd'
import { useEffect, useState } from 'react'

import { confirmBindEmail, fetchAuthConfig, requestBindEmail } from '../services/auth'
import type { Member } from '../services/auth'
import { isValidEmail } from '../utils/email'

/** 与后端默认冷却一致；真正剩余时间以后端 retry_after 为准 */
const RESEND_COOLDOWN_SECONDS = 60

interface BindFormValues {
  current_password: string
  email: string
  code: string
}

interface EmailBindModalProps {
  open: boolean
  /** 当前已绑定邮箱；null = 尚未绑定（标题与按钮文案区分「绑定 / 修改」） */
  currentEmail: string | null
  onCancel: () => void
  /** 绑定 / 修改成功：回传最新成员（已写入本地缓存） */
  onUpdated: (user: Member) => void
}

/**
 * 绑定 / 修改邮箱。
 *
 * 邮箱是验证码登录与找回密码的入口，属于凭据类资料：
 * - 必须先验证**当前密码**——会话被他人接管时不能静默换绑；
 * - 验证码发往**新邮箱**，确认时邮箱必须与发码时一致——证明新邮箱确实归本人；
 * - 邮件服务未配置时禁用发送与提交，避免点了才报 503。
 */
export default function EmailBindModal({
  open,
  currentEmail,
  onCancel,
  onUpdated,
}: EmailBindModalProps) {
  const { message } = App.useApp()
  const [form] = Form.useForm<BindFormValues>()
  const [saving, setSaving] = useState(false)
  const [sending, setSending] = useState(false)
  const [hint, setHint] = useState('')
  const [codeSent, setCodeSent] = useState(false)
  const [cooldown, setCooldown] = useState(0)
  const [emailEnabled, setEmailEnabled] = useState<boolean | null>(null)

  useEffect(() => {
    if (!open) return
    let alive = true
    form.resetFields()
    setHint('')
    setCodeSent(false)
    setCooldown(0)
    fetchAuthConfig()
      .then((config) => {
        if (alive) setEmailEnabled(config.email_code_enabled)
      })
      .catch(() => {
        // 读不到配置时按可用处理，提交由后端兜底
        if (alive) setEmailEnabled(true)
      })
    return () => {
      alive = false
    }
  }, [open, form])

  useEffect(() => {
    if (cooldown <= 0) return
    const timer = window.setTimeout(() => setCooldown((value) => Math.max(0, value - 1)), 1000)
    return () => window.clearTimeout(timer)
  }, [cooldown])

  const handleSendCode = async () => {
    if (cooldown > 0) return
    try {
      await form.validateFields(['current_password', 'email'])
    } catch {
      return
    }
    const email = String(form.getFieldValue('email') ?? '').trim()
    const password = String(form.getFieldValue('current_password') ?? '')
    setSending(true)
    try {
      const result = await requestBindEmail(email, password)
      setHint(result.message)
      setCodeSent(true)
      if (result.retry_after > 0) {
        setCooldown(result.retry_after)
        message.info(result.message)
      } else {
        setCooldown(RESEND_COOLDOWN_SECONDS)
        message.success(result.message)
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : '发送失败')
    } finally {
      setSending(false)
    }
  }

  const handleConfirm = async (values: BindFormValues) => {
    setSaving(true)
    try {
      const user = await confirmBindEmail(values.email.trim(), values.code.trim())
      onUpdated(user)
      message.success(currentEmail ? '邮箱已修改' : '邮箱已绑定')
      onCancel()
    } catch (error) {
      message.error(error instanceof Error ? error.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  const disabledByMail = emailEnabled === false

  return (
    <Modal
      open={open}
      title={currentEmail ? '修改邮箱' : '绑定邮箱'}
      okText={currentEmail ? '确认修改' : '确认绑定'}
      cancelText="取消"
      confirmLoading={saving}
      okButtonProps={{ disabled: disabledByMail }}
      onOk={() => form.submit()}
      onCancel={onCancel}
      destroyOnHidden
    >
      <Form<BindFormValues>
        form={form}
        layout="vertical"
        requiredMark={false}
        onFinish={(values) => void handleConfirm(values)}
        initialValues={{ current_password: '', email: '', code: '' }}
      >
        {disabledByMail ? (
          <Alert
            type="warning"
            showIcon
            className="login-alert"
            message="邮件服务尚未配置"
            description="暂时无法发送验证码；请联系管理员配置 SMTP 后再绑定或修改邮箱。"
          />
        ) : null}
        <Form.Item
          label="当前密码"
          name="current_password"
          rules={[{ required: true, message: '请输入当前密码' }]}
        >
          <Input.Password placeholder="验证当前登录密码" autoComplete="current-password" />
        </Form.Item>
        <Form.Item
          label={currentEmail ? '新邮箱' : '邮箱'}
          name="email"
          rules={[
            { required: true, message: '请输入邮箱' },
            {
              validator: (_, value: string) =>
                !value || isValidEmail(value)
                  ? Promise.resolve()
                  : Promise.reject(new Error('邮箱格式不正确')),
            },
          ]}
          extra={
            currentEmail
              ? `当前已绑定 ${currentEmail}；验证码会发往新邮箱。`
              : '验证码会发往这个邮箱，绑定后可用于验证码登录与找回密码。'
          }
        >
          <Input prefix={<MailOutlined />} placeholder="name@example.com" autoComplete="email" />
        </Form.Item>
        <Form.Item label="验证码">
          <div className="login-code-row">
            <Form.Item name="code" noStyle rules={[{ required: true, message: '请输入验证码' }]}>
              <Input
                prefix={<MailOutlined />}
                placeholder="6 位验证码"
                maxLength={6}
                autoComplete="one-time-code"
              />
            </Form.Item>
            <Button
              onClick={() => void handleSendCode()}
              loading={sending}
              disabled={cooldown > 0 || disabledByMail}
            >
              {cooldown > 0 ? `${cooldown}s 后重发` : codeSent ? '重新发送' : '发送验证码'}
            </Button>
          </div>
        </Form.Item>
        {hint ? (
          <Typography.Text type="secondary" className="login-options__hint">
            {hint}
          </Typography.Text>
        ) : null}
      </Form>
    </Modal>
  )
}
