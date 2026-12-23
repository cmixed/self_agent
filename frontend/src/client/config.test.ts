import { afterEach, describe, expect, it } from 'vite-plus/test'

import { apiUrl, configureApiBase, getApiBase, resetApiBase, DEFAULT_API_BASE } from './config'

describe('client config', () => {
  afterEach(() => {
    resetApiBase()
  })

  it('默认走同源 /api', () => {
    expect(getApiBase()).toBe(DEFAULT_API_BASE)
    expect(apiUrl('/health')).toBe('/api/health')
  })

  it('可配置其它端的 API 地址并去掉末尾斜杠', () => {
    configureApiBase('https://kb.example.com/api/')
    expect(getApiBase()).toBe('https://kb.example.com/api')
    expect(apiUrl('/tasks/stream')).toBe('https://kb.example.com/api/tasks/stream')
  })

  it('拒绝空地址与不以 / 开头的接口路径', () => {
    expect(() => configureApiBase('   ')).toThrow()
    expect(() => apiUrl('health')).toThrow()
  })
})
