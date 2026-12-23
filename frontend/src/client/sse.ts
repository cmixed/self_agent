/**
 * 服务端事件流（SSE）的增量帧解析。
 *
 * 后端固定输出 `data: <json>\n\n`（见 `backend/app/api/tasks.py`），但解析器
 * 按 SSE 规范处理：支持跨 chunk 拆分、CRLF / CR / LF、多行 `data:`、注释行
 * 与 `event:` 字段。不依赖 DOM 或 React，便于在 Node 单测和其它客户端复用。
 */

export interface SseFrame {
  /** `event:` 字段；后端未使用，保留给通用 SSE 端点。 */
  event: string
  /** 多行 `data:` 以换行拼接后的载荷。 */
  data: string
}

export class SseParser {
  private buffer = ''
  private eventName = ''
  private dataLines: string[] = []

  /** 喂入一段文本，返回本次完整收到的帧（可能为空）。 */
  feed(chunk: string): SseFrame[] {
    if (!chunk) return []
    this.buffer += chunk
    const frames: SseFrame[] = []
    let start = 0
    for (let i = 0; i < this.buffer.length; i += 1) {
      const char = this.buffer[i]
      if (char === '\n') {
        this.handleLine(this.buffer.slice(start, i), frames)
        start = i + 1
      } else if (char === '\r') {
        // 缓冲区末尾的单独 CR 可能是被拆开的 CRLF，留给下一块判断
        if (i === this.buffer.length - 1) break
        this.handleLine(this.buffer.slice(start, i), frames)
        if (this.buffer[i + 1] === '\n') i += 1
        start = i + 1
      }
    }
    this.buffer = this.buffer.slice(start)
    return frames
  }

  /** 流结束时调用：处理没有换行结尾的最后一帧。 */
  flush(): SseFrame[] {
    const frames: SseFrame[] = []
    if (this.buffer.length > 0) {
      const line = this.buffer.endsWith('\r') ? this.buffer.slice(0, -1) : this.buffer
      this.buffer = ''
      this.handleLine(line, frames)
    }
    this.dispatch(frames)
    return frames
  }

  private handleLine(line: string, frames: SseFrame[]): void {
    if (line === '') {
      this.dispatch(frames)
      return
    }
    if (line.startsWith(':')) return
    const colon = line.indexOf(':')
    const field = colon === -1 ? line : line.slice(0, colon)
    let value = colon === -1 ? '' : line.slice(colon + 1)
    // SSE 规范：字段值开头的单个空格不属于值
    if (value.startsWith(' ')) value = value.slice(1)
    if (field === 'event') {
      this.eventName = value
    } else if (field === 'data') {
      this.dataLines.push(value)
    }
  }

  private dispatch(frames: SseFrame[]): void {
    if (this.dataLines.length > 0) {
      frames.push({ event: this.eventName, data: this.dataLines.join('\n') })
    }
    this.eventName = ''
    this.dataLines = []
  }
}
