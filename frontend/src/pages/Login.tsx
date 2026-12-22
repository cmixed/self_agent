import { ArrowLeftOutlined, LockOutlined, MailOutlined, UserOutlined } from '@ant-design/icons'
import { Alert, App, Button, Card, Checkbox, Form, Input, Segmented, Typography } from 'antd'
import { useCallback, useEffect, useMemo, useState } from 'react'

import AccountPicker from '../components/AccountPicker'
import {
  confirmPasswordReset,
  fetchAuthConfig,
  fetchEmailLoginHint,
  forgetAccount,
  forgetAccountPassword,
  getAutoLogin,
  listSavedAccounts,
  login,
  loginWithEmailCode,
  register,
  rememberAccount,
  requestEmailLogin,
  requestPasswordReset,
} from '../services/auth'
import type { AuthConfig, SavedAccount } from '../services/auth'
import { APP_VERSION, BRAND_NAME } from '../theme/config'
import { isValidEmail } from '../utils/email'
import { localReservedHint } from '../utils/loginAccounts'

interface LoginValues {
  account: string
  password: string
  /** 记住密码：把密码存到本机（否则只记账号） */
  remember: boolean
  /** 自动登录：令牌跨浏览器会话保留 */
  autoLogin: boolean
}

interface RegisterValues {
  username: string
  display_name: string
  email: string
  password: string
  confirm_password: string
}

interface ResetValues {
  account: string
  code: string
  new_password: string
  confirm_password: string
}

interface CodeLoginValues {
  account: string
  email: string
  code: string
}

/** 按用户名查到的预留邮箱线索状态（hint 为 null 表示该账号未绑定预留邮箱） */
interface ReservedHintState {
  account: string
  loading: boolean
  loaded: boolean
  hint: string | null
}

const EMPTY_HINT: ReservedHintState = { account: '', loading: false, loaded: false, hint: null }

/** 顶部分段只有「登录 / 注册」两个板块；验证码登录与找回密码收在登录板块内 */
type Tab = 'login' | 'register'
/** 登录板块的三个子视图：账号密码 / 邮箱验证码 / 找回密码 */
type LoginView = 'password' | 'code' | 'reset'

/** 与后端默认冷却一致；真正剩余时间以后端 retry_after 为准 */
const RESEND_COOLDOWN_SECONDS = 60

/**
 * 登录页：顶部只保留「登录 / 注册」两个板块。
 *
 * 登录板块内以交替链接承接「验证码登录」与「找回密码」，各自子表单带返回入口，
 * 不再与注册并列成四段，避免顶部切换被低频入口占满。
 * 已保存账号可上下键选择；支持自助注册与找回密码。
 */
export default function LoginPage({ onSuccess }: { onSuccess: () => void }) {
  const { message } = App.useApp()
  const [tab, setTab] = useState<Tab>('login')
  const [loginView, setLoginView] = useState<LoginView>('password')
  const [submitting, setSubmitting] = useState(false)
  const [sendingCode, setSendingCode] = useState(false)
  const [codeSent, setCodeSent] = useState(false)
  const [hint, setHint] = useState('')
  const [cooldown, setCooldown] = useState(0)
  const [form] = Form.useForm<LoginValues>()
  const [codeForm] = Form.useForm<CodeLoginValues>()
  const [registerForm] = Form.useForm<RegisterValues>()
  const [resetForm] = Form.useForm<ResetValues>()
  const [accounts, setAccounts] = useState<SavedAccount[]>(() => listSavedAccounts())
  const [authConfig, setAuthConfig] = useState<AuthConfig | null>(null)
  // 按用户名查到的预留邮箱脱敏线索（前后几位 + 星号）；接口不返回完整地址
  const [reservedHint, setReservedHint] = useState<ReservedHintState>(EMPTY_HINT)
  // 回填只做一次：用首次渲染时最近登录的那个账号，避免每输入一个字就被覆盖
  const [preferred] = useState(() => accounts[0])
  const autoLogin = Form.useWatch('autoLogin', form)
  const remember = Form.useWatch('remember', form)
  const codeAccount = Form.useWatch('account', codeForm)
  const minPasswordLength = authConfig?.min_password_length ?? 8
  const emailCodeEnabled = authConfig?.email_code_enabled !== false
  const registrationEnabled = authConfig?.registration_enabled !== false

  // 分段切换（含同板块内点「登录」）都回到密码登录子视图并重置验证码提示
  const resetCodeState = useCallback(() => {
    setHint('')
    setCodeSent(false)
    // 冷却按用途各自计时（找回 / 登录互不占用），切视图时清本地倒计时
    setCooldown(0)
  }, [])

  useEffect(() => {
    let alive = true
    fetchAuthConfig()
      .then((config) => {
        if (alive) setAuthConfig(config)
      })
      .catch(() => {
        // 读取失败时按默认（开放注册 / 可找回）展示，提交时由后端兜底
      })
    return () => {
      alive = false
    }
  }, [])

  useEffect(() => {
    if (cooldown <= 0) return
    const timer = window.setTimeout(() => setCooldown((value) => Math.max(0, value - 1)), 1000)
    return () => window.clearTimeout(timer)
  }, [cooldown])

  // 配置返回后若邮件服务未配置，把可能已经打开的验证码子视图退回密码登录
  useEffect(() => {
    if (!emailCodeEnabled && loginView === 'code') setLoginView('password')
  }, [emailCodeEnabled, loginView])

  const codeAccountKey = (codeAccount ?? '').trim()

  // 换账号后上一账号的发送状态（冷却 / 已发送 / 提示）不再适用
  useEffect(() => {
    resetCodeState()
  }, [codeAccountKey, resetCodeState])

  // 按用户名查询预留邮箱线索：输入停顿 250ms 再查，避免每敲一个字都打接口；
  // 账号一变先回到「查询中」，不把上一个账号的线索挂在新账号下面
  useEffect(() => {
    if (loginView !== 'code' || !emailCodeEnabled) return
    if (!codeAccountKey) {
      setReservedHint(EMPTY_HINT)
      return
    }
    let alive = true
    setReservedHint({ account: codeAccountKey, loading: true, loaded: false, hint: null })
    const timer = window.setTimeout(() => {
      fetchEmailLoginHint(codeAccountKey)
        .then((hint) => {
          if (!alive) return
          setReservedHint({ account: codeAccountKey, loading: false, loaded: true, hint })
        })
        .catch(() => {
          if (!alive) return
          // 接口不可用时退回本机已保存账号的预留邮箱线索，不阻塞登录
          setReservedHint({
            account: codeAccountKey,
            loading: false,
            loaded: true,
            hint: localReservedHint(accounts, codeAccountKey),
          })
        })
    }, 250)
    return () => {
      alive = false
      window.clearTimeout(timer)
    }
  }, [loginView, emailCodeEnabled, codeAccountKey, accounts])

  const handleTabChange = (next: Tab) => {
    setTab(next)
    setLoginView('password')
    resetCodeState()
  }

  // 登录板块的三个子视图共用「账号」：密码登录里填的用户名切到验证码登录时保留，
  // 在验证码视图改了用户名切回密码登录也带回去，避免用户重复输入
  const switchLoginView = (next: LoginView) => {
    const typedAccount = ((form.getFieldValue('account') as string | undefined) ?? '').trim()
    const typedCodeAccount = (
      (codeForm.getFieldValue('account') as string | undefined) ?? ''
    ).trim()
    if (next === 'code' && typedAccount) {
      codeForm.setFieldsValue({ account: typedAccount })
    } else if (next === 'password' && typedCodeAccount) {
      form.setFieldsValue({ account: typedCodeAccount })
    } else if (next === 'reset' && typedAccount) {
      resetForm.setFieldsValue({ account: typedAccount })
    }
    setLoginView(next)
    resetCodeState()
  }

  const tabOptions = useMemo(() => {
    const options: Array<{ label: string; value: Tab }> = [{ label: '登录', value: 'login' }]
    if (registrationEnabled) {
      options.push({ label: '注册', value: 'register' })
    }
    return options
  }, [registrationEnabled])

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
    if (form.getFieldValue('account') === account) {
      form.setFieldsValue({ password: '', remember: false })
    }
    message.success(`已移除已保存的账号「${account}」`)
  }

  const handleRegister = async (values: RegisterValues) => {
    if (values.password !== values.confirm_password) {
      message.warning('两次输入的密码不一致')
      return
    }
    setSubmitting(true)
    try {
      const username = values.username.trim()
      const result = await register({
        username,
        display_name: values.display_name.trim() || undefined,
        email: values.email.trim() || undefined,
        password: values.password,
      })
      rememberAccount(username, { user: result.user })
      setAccounts(listSavedAccounts())
      message.success('注册成功，已自动登录')
      onSuccess()
    } catch (error) {
      message.error(error instanceof Error ? error.message : '注册失败')
    } finally {
      setSubmitting(false)
    }
  }

  const handleSendCode = async () => {
    const account = (resetForm.getFieldValue('account') as string | undefined)?.trim()
    if (!account) {
      message.warning('请先填写用户名或邮箱')
      return
    }
    if (cooldown > 0) return
    setSendingCode(true)
    try {
      const result = await requestPasswordReset(account)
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
      setSendingCode(false)
    }
  }

  const handleReset = async (values: ResetValues) => {
    if (values.new_password !== values.confirm_password) {
      message.warning('两次输入的新密码不一致')
      return
    }
    setSubmitting(true)
    try {
      const account = values.account.trim()
      await confirmPasswordReset(account, values.code.trim(), values.new_password)
      // 旧密码已经失效：清掉本机保存的旧密码，并把账号回填到登录表单
      forgetAccountPassword(account)
      setAccounts(listSavedAccounts())
      form.setFieldsValue({ account, password: '', remember: false })
      message.success('密码已重置，请用新密码登录')
      resetForm.resetFields()
      setLoginView('password')
      resetCodeState()
    } catch (error) {
      message.error(error instanceof Error ? error.message : '重置失败')
    } finally {
      setSubmitting(false)
    }
  }

  const handleSendLoginCode = async () => {
    const account = ((codeForm.getFieldValue('account') as string | undefined) ?? '').trim()
    if (!account) {
      message.warning('请先填写用户名')
      return
    }
    if (reservedHint.account === account && reservedHint.loaded && !reservedHint.hint) {
      message.warning('该账号未绑定预留邮箱，无法发送验证码')
      return
    }
    const email = ((codeForm.getFieldValue('email') as string | undefined) ?? '').trim()
    if (!email) {
      message.warning('请填写预留邮箱的完整地址')
      return
    }
    if (!isValidEmail(email)) {
      message.warning('邮箱格式不正确')
      return
    }
    if (cooldown > 0) return
    setSendingCode(true)
    try {
      const result = await requestEmailLogin(email, account)
      setHint(result.message)
      if (result.sent) {
        setCodeSent(true)
        setCooldown(RESEND_COOLDOWN_SECONDS)
        message.success(result.message)
      } else if (result.retry_after > 0) {
        setCodeSent(true)
        setCooldown(result.retry_after)
        message.info(result.message)
      } else {
        // 邮箱与预留邮箱不一致（或账号不可用）：没发码，不进入冷却，允许立刻重试
        setCodeSent(false)
        message.warning(result.message)
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : '发送失败')
    } finally {
      setSendingCode(false)
    }
  }

  const handleEmailCodeLogin = async (values: CodeLoginValues) => {
    const email = values.email.trim()
    setSubmitting(true)
    try {
      const result = await loginWithEmailCode(email, values.code.trim())
      // 与密码登录一样记下账号（不存密码）：下次可直接补发验证码或改用密码
      rememberAccount(email, { user: result.user })
      setAccounts(listSavedAccounts())
      message.success('登录成功')
      onSuccess()
    } catch (error) {
      message.error(error instanceof Error ? error.message : '登录失败')
    } finally {
      setSubmitting(false)
    }
  }

  const passwordForm = (
    <>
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
          label={accounts.length > 0 ? '账号（聚焦后可用 ↑↓ 选择已保存账号，Enter 填入）' : '账号'}
          rules={[{ required: true, message: '请输入用户名或邮箱' }]}
        >
          <AccountPicker
            accounts={accounts}
            onPick={handlePickAccount}
            onForget={handleForgetAccount}
          />
        </Form.Item>
        <Form.Item name="password" label="密码" rules={[{ required: true, message: '请输入密码' }]}>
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
      </Form>
      <div className="login-links login-links--split">
        {emailCodeEnabled ? (
          <Button
            type="link"
            size="small"
            icon={<MailOutlined />}
            onClick={() => switchLoginView('code')}
          >
            验证码登录
          </Button>
        ) : (
          <span />
        )}
        <Button type="link" size="small" onClick={() => switchLoginView('reset')}>
          忘记密码？
        </Button>
      </div>
    </>
  )

  // 该账号的预留邮箱线索已查完且为空：未绑定邮箱，无法走验证码登录
  const reservedChecked = reservedHint.account === codeAccountKey && reservedHint.loaded
  const reservedMissing = reservedChecked && !reservedHint.hint

  const codeLoginForm = (
    <>
      <div className="login-subhead">
        <div className="login-subhead__title">邮箱验证码登录</div>
        <div className="login-subhead__desc">
          先填写用户名，再核对它预留邮箱的前后几位；输入完整邮箱匹配一致后才会发送验证码。
        </div>
      </div>
      <Form<CodeLoginValues>
        form={codeForm}
        layout="vertical"
        onFinish={handleEmailCodeLogin}
        requiredMark={false}
        initialValues={{ account: '', email: '', code: '' }}
      >
        {!emailCodeEnabled ? (
          <Alert
            type="warning"
            showIcon
            className="login-alert"
            message="邮件服务尚未配置"
            description="暂时无法发送验证码，请改用账号密码登录，或联系管理员配置 SMTP。"
          />
        ) : null}
        <Form.Item
          name="account"
          label="用户名"
          rules={[{ required: true, message: '请输入用户名或邮箱' }]}
        >
          <AccountPicker
            accounts={accounts}
            placeholder="用户名或邮箱"
            autoComplete="username"
            onPick={(item) => codeForm.setFieldsValue({ account: item.account })}
            onForget={handleForgetAccount}
          />
        </Form.Item>
        {emailCodeEnabled && codeAccountKey ? (
          reservedMissing ? (
            <Alert
              type="warning"
              showIcon
              className="login-alert"
              title="该账号未绑定预留邮箱"
              description="无法使用验证码登录：请返回密码登录，或联系管理员在成员页为该账号绑定邮箱后再试。"
            />
          ) : (
            <div className="login-reserved">
              <div className="login-reserved__label">预留邮箱（中间已用 * 掩盖）</div>
              <div className="login-reserved__masks">
                <span className="login-reserved__mask">{reservedHint.hint ?? '查询中…'}</span>
              </div>
              <div className="login-reserved__desc">
                请输入上面预留邮箱的完整地址；与预留邮箱匹配一致后才会发送验证码。
              </div>
            </div>
          )
        ) : null}
        <Form.Item
          name="email"
          label="完整邮箱"
          rules={[
            { required: true, message: '请输入邮箱' },
            {
              validator: (_, value: string) =>
                !value || isValidEmail(value)
                  ? Promise.resolve()
                  : Promise.reject(new Error('邮箱格式不正确')),
            },
          ]}
        >
          <Input
            size="large"
            prefix={<MailOutlined />}
            placeholder="输入预留的完整邮箱"
            autoComplete="email"
            disabled={reservedMissing}
          />
        </Form.Item>
        <Form.Item label="验证码">
          <div className="login-code-row">
            <Form.Item name="code" noStyle rules={[{ required: true, message: '请输入验证码' }]}>
              <Input
                size="large"
                prefix={<MailOutlined />}
                placeholder="6 位验证码"
                maxLength={6}
                autoComplete="one-time-code"
              />
            </Form.Item>
            <Button
              size="large"
              onClick={handleSendLoginCode}
              loading={sendingCode}
              disabled={
                cooldown > 0 || !emailCodeEnabled || reservedMissing || reservedHint.loading
              }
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
        <Button
          type="primary"
          htmlType="submit"
          size="large"
          block
          loading={submitting}
          disabled={!emailCodeEnabled || reservedMissing}
        >
          登录
        </Button>
      </Form>
      <div className="login-links login-links--split">
        <Button
          type="link"
          size="small"
          icon={<ArrowLeftOutlined />}
          onClick={() => switchLoginView('password')}
        >
          返回密码登录
        </Button>
        <Button type="link" size="small" onClick={() => switchLoginView('reset')}>
          忘记密码？
        </Button>
      </div>
    </>
  )

  const resetFormView = (
    <>
      <div className="login-subhead">
        <div className="login-subhead__title">找回密码</div>
        <div className="login-subhead__desc">
          通过绑定邮箱验证身份后重设密码，重置后请用新密码登录。
        </div>
      </div>
      <Form<ResetValues>
        form={resetForm}
        layout="vertical"
        onFinish={handleReset}
        requiredMark={false}
        initialValues={{ account: preferred?.account ?? '' }}
      >
        {authConfig?.password_reset_enabled === false ? (
          <Alert
            type="warning"
            showIcon
            className="login-alert"
            message="邮件服务尚未配置"
            description="暂时无法发送验证码，请联系管理员在「成员」页重置密码。"
          />
        ) : null}
        <Form.Item
          name="account"
          label="账号（用户名或邮箱）"
          rules={[{ required: true, message: '请输入用户名或邮箱' }]}
        >
          <AccountPicker
            accounts={accounts}
            placeholder="用户名或邮箱"
            autoComplete="username"
            onPick={(item) => resetForm.setFieldsValue({ account: item.account })}
            onForget={handleForgetAccount}
          />
        </Form.Item>
        <Form.Item label="验证码">
          <div className="login-code-row">
            <Form.Item name="code" noStyle rules={[{ required: true, message: '请输入验证码' }]}>
              <Input
                size="large"
                prefix={<MailOutlined />}
                placeholder="6 位验证码"
                maxLength={6}
              />
            </Form.Item>
            <Button
              size="large"
              onClick={handleSendCode}
              loading={sendingCode}
              disabled={cooldown > 0}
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
        <Form.Item
          name="new_password"
          label="新密码"
          rules={[
            { required: true, message: '请输入新密码' },
            { min: minPasswordLength, message: `至少 ${minPasswordLength} 位` },
          ]}
        >
          <Input.Password
            size="large"
            prefix={<LockOutlined />}
            placeholder={`至少 ${minPasswordLength} 位`}
            autoComplete="new-password"
          />
        </Form.Item>
        <Form.Item
          name="confirm_password"
          label="确认新密码"
          dependencies={['new_password']}
          rules={[
            { required: true, message: '请再次输入新密码' },
            ({ getFieldValue }) => ({
              validator: (_, value: string) =>
                !value || value === getFieldValue('new_password')
                  ? Promise.resolve()
                  : Promise.reject(new Error('两次输入的密码不一致')),
            }),
          ]}
        >
          <Input.Password
            size="large"
            prefix={<LockOutlined />}
            placeholder="再次输入"
            autoComplete="new-password"
          />
        </Form.Item>
        <Button type="primary" htmlType="submit" size="large" block loading={submitting}>
          重置密码
        </Button>
      </Form>
      <div className="login-links login-links--split">
        {emailCodeEnabled ? (
          <Button
            type="link"
            size="small"
            icon={<MailOutlined />}
            onClick={() => switchLoginView('code')}
          >
            改用验证码登录
          </Button>
        ) : (
          <span />
        )}
        <Button
          type="link"
          size="small"
          icon={<ArrowLeftOutlined />}
          onClick={() => switchLoginView('password')}
        >
          返回密码登录
        </Button>
      </div>
    </>
  )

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

        <Segmented<Tab>
          className="login-mode-switch"
          block
          value={tab}
          options={tabOptions}
          onChange={(value) => handleTabChange(value)}
        />

        {tab === 'login'
          ? loginView === 'password'
            ? passwordForm
            : loginView === 'code'
              ? codeLoginForm
              : resetFormView
          : null}

        {tab === 'register' ? (
          <Form<RegisterValues>
            form={registerForm}
            layout="vertical"
            onFinish={handleRegister}
            requiredMark={false}
            initialValues={{
              username: '',
              display_name: '',
              email: '',
              password: '',
              confirm_password: '',
            }}
          >
            <Form.Item
              name="username"
              label="用户名（登录用）"
              rules={[
                { required: true, message: '请输入用户名' },
                { max: 32, message: '最多 32 个字符' },
                {
                  validator: (_, value: string) =>
                    value && /\s/.test(value)
                      ? Promise.reject(new Error('用户名不能包含空格'))
                      : Promise.resolve(),
                },
              ]}
            >
              <Input
                size="large"
                prefix={<UserOutlined />}
                placeholder="例如 zhangsan"
                autoComplete="username"
              />
            </Form.Item>
            <Form.Item name="display_name" label="昵称（可选）">
              <Input size="large" placeholder="留空则使用用户名" autoComplete="nickname" />
            </Form.Item>
            <Form.Item
              name="email"
              label="邮箱（可选，用于验证码登录与找回密码）"
              rules={[{ type: 'email', message: '邮箱格式不正确' }]}
            >
              <Input
                size="large"
                prefix={<MailOutlined />}
                placeholder="不填则只能用账密登录、忘记密码需联系管理员"
                autoComplete="email"
              />
            </Form.Item>
            <Form.Item
              name="password"
              label="密码"
              rules={[
                { required: true, message: '请输入密码' },
                { min: minPasswordLength, message: `至少 ${minPasswordLength} 位` },
              ]}
            >
              <Input.Password
                size="large"
                prefix={<LockOutlined />}
                placeholder={`至少 ${minPasswordLength} 位`}
                autoComplete="new-password"
              />
            </Form.Item>
            <Form.Item
              name="confirm_password"
              label="确认密码"
              dependencies={['password']}
              rules={[
                { required: true, message: '请再次输入密码' },
                ({ getFieldValue }) => ({
                  validator: (_, value: string) =>
                    !value || value === getFieldValue('password')
                      ? Promise.resolve()
                      : Promise.reject(new Error('两次输入的密码不一致')),
                }),
              ]}
            >
              <Input.Password
                size="large"
                prefix={<LockOutlined />}
                placeholder="再次输入密码"
                autoComplete="new-password"
              />
            </Form.Item>
            <Button type="primary" htmlType="submit" size="large" block loading={submitting}>
              注册并登录
            </Button>
          </Form>
        ) : null}
      </Card>
    </div>
  )
}
