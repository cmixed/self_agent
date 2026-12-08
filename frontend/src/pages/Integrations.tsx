import { ApiOutlined, KeyOutlined, RobotOutlined } from '@ant-design/icons'
import { useCallback, useEffect, useState } from 'react'
import type { ReactNode } from 'react'

import KeysPanel from '../components/KeysPanel'
import McpTokenPanel from '../components/McpTokenPanel'
import PageContainer from '../components/PageContainer'
import PageTabs from '../components/PageTabs'
import TeamAssistantPanel from '../components/TeamAssistantPanel'
import { usePageRefresh } from '../hooks/usePageRefresh'
import { listApiKeys } from '../services/auth'
import type { ApiKey } from '../services/auth'

/** 页面内的一级分区：标签栏与内容面板共用同一份定义。 */
interface IntegrationTab {
  key: string
  label: ReactNode
  icon: ReactNode
  children: ReactNode
}

/**
 * 接入与自动化：外部程序与 AI 凭什么、以何种方式操作这个团队。
 *
 * 与「团队管理」的分界是**操作者是谁**，不是功能归类：团队管理是人点界面，
 * 这里是非人主体——API 密钥（其他系统）、MCP 令牌（外部 AI 客户端）、
 * AI 助理（模型直接提方案、仍由人审批）。
 *
 * 三块都涉及凭证或越权风险，所以整页仍是管理员可见，后端逐次二次校验。
 */
export default function IntegrationsPage() {
  // 落地页给 AI 助理：它是本页唯一有日常动作的分区（提指令、审批、看历史），
  // 另外两个是配好就不动的凭证。默认停在密钥表格上等于每次进来先看一张死表。
  const [tab, setTab] = useState('assistant')
  const [keys, setKeys] = useState<ApiKey[]>([])
  const [keyLoading, setKeyLoading] = useState(false)

  const loadKeys = useCallback(async () => {
    setKeyLoading(true)
    try {
      setKeys(await listApiKeys())
    } catch {
      setKeys([])
    } finally {
      setKeyLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadKeys()
  }, [loadKeys])

  usePageRefresh(loadKeys)

  const activeKeyCount = keys.filter((key) => !key.revoked_at).length

  // 顺序按「多久用一次」排，不按「概念由低到高」排：
  // AI 助理（日常）→ 接口密钥（对接一次）→ MCP 令牌（配一次）。
  const tabItems: IntegrationTab[] = [
    {
      key: 'assistant',
      label: 'AI 助理',
      icon: <RobotOutlined />,
      children: <TeamAssistantPanel />,
    },
    {
      key: 'keys',
      label: `接口密钥（${activeKeyCount}）`,
      icon: <KeyOutlined />,
      children: <KeysPanel keys={keys} loading={keyLoading} onChange={loadKeys} />,
    },
    {
      key: 'mcp',
      label: 'MCP 令牌',
      icon: <ApiOutlined />,
      children: <McpTokenPanel />,
    },
  ]

  return (
    <PageContainer
      eyebrow="接入"
      title="接入与自动化"
      description="接口密钥、MCP 令牌与 AI 助理：程序与模型操作团队的三种通道。"
    >
      <PageTabs
        label="接入与自动化分区"
        activeKey={tab}
        onChange={setTab}
        items={tabItems.map((item) => ({
          key: item.key,
          label: (
            <>
              {item.icon}
              {item.label}
            </>
          ),
        }))}
      />

      <div className="side-main">{tabItems.find((item) => item.key === tab)?.children}</div>
    </PageContainer>
  )
}
