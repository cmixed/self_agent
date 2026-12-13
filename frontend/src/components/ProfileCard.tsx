import { App, Button, Form, Input, Space, Typography, Upload } from 'antd'
import { DeleteOutlined, UploadOutlined } from '@ant-design/icons'
import { useState } from 'react'

import UserAvatar from './UserAvatar'
import { removeAvatar, updateProfile, uploadAvatar } from '../services/auth'
import type { Member } from '../services/auth'

const { Text } = Typography

/** 头像上限与后端一致（2MB）：前端先拦一次，避免白传一遍再被 413 打回。 */
const MAX_AVATAR_BYTES = 2 * 1024 * 1024
const ACCEPTED = ['image/png', 'image/jpeg']

interface ProfileCardProps {
  me: Member | null
  /** 保存成功后把最新成员回传给页面（同时已写入本地缓存） */
  onUpdated: (user: Member) => void
}

/**
 * 个人资料：头像 / 昵称 / 用户名。
 *
 * 三者的敏感度不同，所以放在同一张卡里但规则不同：
 * - 头像、昵称：随便改，不校验口令；
 * - 用户名（登录名）：必须输入当前密码——它是入口凭证，会话被盗时不能被静默改掉。
 *
 * 识别基准始终是 `user_id`（卡片底部只读展示并说明），所以改名不会让任务、共享、
 * 分组里的引用断掉。
 */
export default function ProfileCard({ me, onUpdated }: ProfileCardProps) {
  const { message } = App.useApp()
  const [form] = Form.useForm<{
    display_name: string
    username: string
    current_password: string
  }>()
  const [saving, setSaving] = useState(false)
  const [avatarBusy, setAvatarBusy] = useState(false)

  const initialUsername = me?.username ?? ''

  const handleUpload = async (file: File) => {
    if (!ACCEPTED.includes(file.type)) {
      message.error('只支持 JPG / PNG 图片')
      return
    }
    if (file.size > MAX_AVATAR_BYTES) {
      message.error('头像不能超过 2MB，请先压缩或裁剪')
      return
    }
    setAvatarBusy(true)
    try {
      const user = await uploadAvatar(file)
      onUpdated(user)
      message.success('头像已更新')
    } catch (error) {
      message.error(error instanceof Error ? error.message : '头像上传失败')
    } finally {
      setAvatarBusy(false)
    }
  }

  const handleRemoveAvatar = async () => {
    setAvatarBusy(true)
    try {
      const user = await removeAvatar()
      onUpdated(user)
      message.success('已移除头像')
    } catch (error) {
      message.error(error instanceof Error ? error.message : '移除失败')
    } finally {
      setAvatarBusy(false)
    }
  }

  const handleSave = async (values: {
    display_name: string
    username: string
    current_password?: string
  }) => {
    const usernameChanged = (values.username ?? '').trim() !== initialUsername
    if (usernameChanged && !(values.current_password ?? '').trim()) {
      message.error('修改用户名需要输入当前密码')
      return
    }
    setSaving(true)
    try {
      const user = await updateProfile({
        display_name: values.display_name,
        ...(usernameChanged
          ? { username: values.username, current_password: values.current_password }
          : {}),
      })
      onUpdated(user)
      form.setFieldValue('current_password', '')
      message.success('资料已保存')
    } catch (error) {
      message.error(error instanceof Error ? error.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <div className="profile-head">
        <UserAvatar user={me} size={56} className="profile-head__avatar" />
        <div className="profile-head__meta">
          <Space size={8} wrap>
            <Upload
              accept="image/png,image/jpeg"
              showUploadList={false}
              beforeUpload={(file) => {
                void handleUpload(file)
                // 返回 false：自己发请求，不走 antd 的默认上传
                return false
              }}
            >
              <Button size="small" icon={<UploadOutlined />} loading={avatarBusy}>
                上传头像
              </Button>
            </Upload>
            {me?.avatar ? (
              <Button
                size="small"
                type="text"
                danger
                icon={<DeleteOutlined />}
                loading={avatarBusy}
                onClick={() => void handleRemoveAvatar()}
              >
                移除
              </Button>
            ) : null}
          </Space>
          <Text type="secondary">支持 JPG / PNG，不超过 2MB。不传则显示昵称首字。</Text>
        </div>
      </div>

      <Form
        form={form}
        layout="vertical"
        requiredMark={false}
        style={{ maxWidth: 420, marginTop: 16 }}
        initialValues={{ display_name: me?.display_name ?? '', username: initialUsername }}
        onFinish={(values) => void handleSave(values)}
      >
        <Form.Item
          label="昵称"
          name="display_name"
          rules={[
            { required: true, message: '请输入昵称' },
            { max: 32, message: '最多 32 个字符' },
          ]}
        >
          <Input placeholder="在团队里显示的名字" maxLength={32} />
        </Form.Item>
        <Form.Item
          label="用户名（登录名）"
          name="username"
          rules={[
            { required: true, message: '请输入用户名' },
            { max: 32, message: '最多 32 个字符' },
          ]}
          extra="改用户名需要输入当前密码；成员身份按 uid 识别，改名不影响历史任务与共享。"
        >
          <Input placeholder="登录使用的账号" maxLength={32} autoComplete="username" />
        </Form.Item>
        <Form.Item
          label="当前密码"
          name="current_password"
          dependencies={['username']}
          extra="仅修改用户名时需要填写。"
        >
          <Input.Password placeholder="只改昵称/头像时可留空" autoComplete="current-password" />
        </Form.Item>
        <Button type="primary" htmlType="submit" loading={saving}>
          保存资料
        </Button>
      </Form>
    </>
  )
}
