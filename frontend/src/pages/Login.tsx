import { LockOutlined, MailOutlined, UserOutlined } from '@ant-design/icons'
import { App, Button, Card, Checkbox, Form, Input, Tag, Tooltip, Typography } from 'antd'
import { useState } from 'react'

import {
  confirmPasswordReset,
  forgetAccount,
  getAutoLogin,
  listSavedAccounts,
  login,
  rememberAccount,
  requestPasswordReset,
} from '../services/auth'
import type { SavedAccount } from '../services/auth'
import { APP_VERSION, BRAND_NAME } from '../theme/config'

interface LoginValues {
  account: string
  password: string
  /** 记住密码：把密码存到本机（否则只记账号） */
  remember: boolean
  /** 自动登录：令牌跨浏览器会话保留 */
  autoLogin: boolean
}

interface ResetValues {
  account: string
  code: string
  new_password: string
  confirm_password: string
}

/** 登录页：账号密码登录；已保存的账号可一键回填或移除；忘记密码走邮箱验证码。 */
export default function LoginPage({ onSuccess }: { onSuccess: () => void }) {
  const { message } = App.useApp()
  const [mode, setMode] = useState<'login' | 'reset'>('login')
  const [submitting, setSubmitting] = useState(false)
  const [codeSent, setCodeSent] = useState(false)
  const [hint, setHint] = useState('')
  const [resetForm] = Form.useForm<ResetValues>()
  const [form] = Form.useForm<LoginValues>()
  const [accounts, setAccounts] = useState<SavedAccount[]>(() => listSavedAccounts())
  // 回填只做一次：用首次渲染时最近登录的那个账号，避免每输入一个字就被覆盖
  const [preferred] = useState(() => accounts[0])
  const autoLogin = Form.useWatch('autoLogin', form)
  const remember = Form.useWatch('remember', form)

  const handleLogin = async (values: LoginValues) => {
    const account = values.account.trim()
    setSubmitting(true)
    try {
      const result = await login(account, values.password, { autoLogin: values.autoLogin })
      // 账号总是记下来（下次少打字）；密码只在勾选时落盘
      rememberAccount(account, {
        password: values.remember ? values.password : undefined,
        user: result.user,
      })
      setAccounts(listSavedAccounts())
      message.success('登录成功')
      onSuccess()
    } catch (error) {
      message.error(error instanceof Error ? error.message : '登录失败')
    } finally {
      setSubmitting(false)
    }
  }

  const handlePickAccount = (item: SavedAccount) => {
    form.setFieldsValue({
      account: item.account,
      password: item.password ?? '',
      remember: Boolean(item.password),
    })
  }

  const handleForgetAccount = (account: string) => {
    forgetAccount(account)
    setAccounts(listSavedAccounts())
    message.success(`已移除已保存的账号「${account}」`)
  }

  const handleSendCode = async () => {
    const account = (resetForm.getFieldValue('account') as string | undefined)?.trim()
    if (!account) {
      message.warning('请先填写用户名或邮箱')
      return
    }
    setSubmitting(true)
    try {
      const result = await requestPasswordReset(account)
      setCodeSent(true)
      setHint(result.message)
      message.success(result.message)
    } catch (error) {
      message.error(error instanceof Error ? error.message : '发送失败')
    } finally {
      setSubmitting(false)
    }
  }

  const handleReset = async (values: ResetValues) => {
    if (values.new_password !== values.confirm_password) {
      message.warning('两次输入的新密码不一致')
      return
    }
    setSubmitting(true)
    try {
      await confirmPasswordReset(values.account.trim(), values.code.trim(), values.new_password)
      message.success('密码已重置，请用新密码登录')
      setMode('login')
      setCodeSent(false)
      setHint('')
    } catch (error) {
      message.error(error instanceof Error ? error.message : '重置失败')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="login-shell">
      <Card className="login-card" variant="borderless">
        <div className="login-brand">
          <div className="brand-logo">AI</div>
          <div>
            <Typography.Title level={3} style={{ margin: 0 }}>
              {BRAND_NAME}
            </Typography.Title>
            <Typography.Text type="secondary">{APP_VERSION}</Typography.Text>
          </div>
        </div>

        {mode === 'login' ? (
          <>
            {accounts.length > 0 ? (
              <div className="login-accounts">
                <span className="login-accounts__label">已保存的账号</span>
                <div className="login-accounts__list">
                  {accounts.map((item) => (
                    <Tooltip key={item.account} title="点击回填账号；点 × 只移除本机记录">
                      <Tag
                        className="login-account"
                        closable
                        onClose={(event) => {
                          // 列表由 state 驱动，交给自己的处理函数删，别让 Tag 先把自己摘掉
                          event.preventDefault()
                          handleForgetAccount(item.account)
                        }}
                        onClick={() => handlePickAccount(item)}
                      >
                        {item.display_name && item.display_name !== item.account
                          ? `${item.display_name} · ${item.account}`
                          : item.account}
                      </Tag>
                    </Tooltip>
                  ))}
                </div>
              </div>
            ) : null}

            <Form<LoginValues>
              form={form}
              layout="vertical"
              onFinish={handleLogin}
              requiredMark={false}
              initialValues={{
                account: preferred?.account ?? '',
                password: preferred?.password ?? '',
                remember: Boolean(preferred?.password),
                autoLogin: getAutoLogin(),
              }}
            >
              <Form.Item
                name="account"
                label="账号"
                rules={[{ required: true, message: '请输入用户名或邮箱' }]}
              >
                <Input
                  size="large"
                  prefix={<UserOutlined />}
                  placeholder="用户名或邮箱"
                  autoComplete="username"
                />
              </Form.Item>
              <Form.Item
                name="password"
                label="密码"
                rules={[{ required: true, message: '请输入密码' }]}
              >
                <Input.Password
                  size="large"
                  prefix={<LockOutlined />}
                  placeholder="密码"
                  autoComplete="current-password"
                />
              </Form.Item>
              <div className="login-options">
                <Form.Item name="remember" valuePropName="checked" noStyle>
                  <Checkbox>记住密码</Checkbox>
                </Form.Item>
                <Form.Item name="autoLogin" valuePropName="checked" noStyle>
                  <Checkbox>自动登录</Checkbox>
                </Form.Item>
              </div>
              <Typography.Text type="secondary" className="login-options__hint">
                {autoLogin === false
                  ? '关闭浏览器后需要重新登录'
                  : remember
                    ? '下次打开浏览器直接进入；密码明文保存在本机浏览器'
                    : '下次打开浏览器直接进入；只记住账号，不保存密码'}
              </Typography.Text>
              <Button type="primary" htmlType="submit" size="large" block loading={submitting}>
                登录
              </Button>
              <div className="login-links">
                <Button type="link" size="small" onClick={() => setMode('reset')}>
                  忘记密码
                </Button>
              </div>
            </Form>
          </>
        ) : (
          <Form<ResetValues>
            form={resetForm}
            layout="vertical"
            onFinish={handleReset}
            requiredMark={false}
          >
            <Form.Item
              name="account"
              label="账号"
              rules={[{ required: true, message: '请输入用户名或邮箱' }]}
            >
              <Input size="large" prefix={<UserOutlined />} placeholder="用户名或邮箱" />
            </Form.Item>
            <Form.Item label="验证码">
              <div className="login-code-row">
                <Form.Item
                  name="code"
                  noStyle
                  rules={[{ required: true, message: '请输入验证码' }]}
                >
                  <Input size="large" prefix={<MailOutlined />} placeholder="6 位验证码" />
                </Form.Item>
                <Button size="large" onClick={handleSendCode} loading={submitting}>
                  {codeSent ? '重新发送' : '发送验证码'}
                </Button>
              </div>
            </Form.Item>
            {hint ? <Typography.Text type="secondary">{hint}</Typography.Text> : null}
            <Form.Item
              name="new_password"
              label="新密码"
              rules={[
                { required: true, message: '请输入新密码' },
                { min: 8, message: '至少 8 位' },
              ]}
            >
              <Input.Password size="large" prefix={<LockOutlined />} placeholder="至少 8 位" />
            </Form.Item>
            <Form.Item
              name="confirm_password"
              label="确认新密码"
              dependencies={['new_password']}
              rules={[{ required: true, message: '请再次输入新密码' }]}
            >
              <Input.Password size="large" prefix={<LockOutlined />} placeholder="再次输入" />
            </Form.Item>
            <Button type="primary" htmlType="submit" size="large" block loading={submitting}>
              重置密码
            </Button>
            <div className="login-links">
              <Button type="link" size="small" onClick={() => setMode('login')}>
                返回登录
              </Button>
            </div>
          </Form>
        )}
      </Card>
    </div>
  )
}
