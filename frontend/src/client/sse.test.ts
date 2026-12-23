import { describe, expect, it } from 'vite-plus/test'

import { SseParser } from './sse'

describe('SseParser', () => {
  it('解析 data 帧，忽略事件名以外的字段', () => {
    const parser = new SseParser()
    expect(parser.feed('data: {"event":"task_started"}\n\n')).toEqual([
      { event: '', data: '{"event":"task_started"}' },
    ])
  })

  it('跨 chunk 拆分的数据与多帧一次到达都能拼回', () => {
    const parser = new SseParser()
    expect(parser.feed('data: {"event":"writer_')).toEqual([])
    expect(parser.feed('token"}\n\ndata: {"event":"task_completed"}\n')).toEqual([
      { event: '', data: '{"event":"writer_token"}' },
    ])
    expect(parser.feed('\n')).toEqual([{ event: '', data: '{"event":"task_completed"}' }])
  })

  it('支持 CRLF 与单独的 CR 行尾，且 CRLF 被拆开也不会多出空行', () => {
    const parser = new SseParser()
    expect(parser.feed('data: a\r')).toEqual([])
    expect(parser.feed('\n\r\n')).toEqual([{ event: '', data: 'a' }])
    expect(parser.feed('data: b\r\n\r')).toEqual([])
    expect(parser.feed('\n')).toEqual([{ event: '', data: 'b' }])
  })

  it('多行 data 以换行连接，注释行与 event 字段按规范处理', () => {
    const parser = new SseParser()
    const frames = parser.feed(': keep-alive\nevent: progress\ndata: line-1\ndata: line-2\n\n')
    expect(frames).toEqual([{ event: 'progress', data: 'line-1\nline-2' }])
  })

  it('流结束时 flush 最后一帧', () => {
    const parser = new SseParser()
    expect(parser.feed('data: {"event":"task_failed"}')).toEqual([])
    expect(parser.flush()).toEqual([{ event: '', data: '{"event":"task_failed"}' }])
    expect(parser.flush()).toEqual([])
  })
})
