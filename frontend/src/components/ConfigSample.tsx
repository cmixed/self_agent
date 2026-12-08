import { CopyOutlined } from '@ant-design/icons'
import { App, Button, Collapse, Typography } from 'antd'
import type { ReactNode } from 'react'

const { Text } = Typography

interface ConfigRow {
  /** 这一行是什么，例如「提交任务」「客户端配置」 */
  label: string
  /** 可复制的内容本身 */
  value: string
}

interface ConfigSampleProps {
  /** 一句话说明这段配置填到哪里 */
  hint: ReactNode
  rows: ConfigRow[]
}

/**
 * 凭证面板共用的「配置示例」块。
 *
 * 三条约束：
 * 1. **默认收起**。接口密钥的 curl 是 4 行、MCP 的 JSON 是 10 行，常驻展开会把
 *    表格挤出首屏——用户进这一页多数是来看列表或吊销，不是来抄配置。
 * 2. **复制入口固定在标题行**。不用 `Typography.copyable`：它把图标挂在文本末尾，
 *    十行 JSON 的图标就落在最后一行，得先滚到底才找得到。这里改成每块右上角。
 * 3. **形状统一**。两块之前一个是 Alert、另一个是夹在段落里的行内 code，
 *    同一个动作长了两种样子。
 */
export default function ConfigSample({ hint, rows }: ConfigSampleProps) {
  const { message } = App.useApp()

  const copy = async (value: string) => {
    try {
      await navigator.clipboard.writeText(value)
      message.success('已复制')
    } catch {
      message.error('复制失败，请手动选中')
    }
  }

  return (
    <Collapse
      ghost
      size="small"
      style={{ marginBottom: 8 }}
      items={[
        {
          key: 'sample',
          label: <Text type="secondary">配置示例</Text>,
          children: (
            <div>
              <div style={{ marginBottom: 8 }}>{hint}</div>
              {rows.map((row) => (
                <div key={row.label} className="config-sample">
                  <div className="config-sample__head">
                    <Text type="secondary">{row.label}</Text>
                    <Button
                      size="small"
                      type="text"
                      icon={<CopyOutlined />}
                      onClick={() => void copy(row.value)}
                    >
                      复制
                    </Button>
                  </div>
                  <pre className="config-sample__code">{row.value}</pre>
                </div>
              ))}
            </div>
          ),
        },
      ]}
    />
  )
}
