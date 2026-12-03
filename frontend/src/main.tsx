import React from 'react'
import ReactDOM from 'react-dom/client'

import App from './App'
import { prefetchPage } from './pages/preload'
import { getToken } from './services/auth'
import { applyThemeCssVars } from './theme/cssVars'
import './index.css'

const rootElement = document.getElementById('root')
if (!rootElement) {
  throw new Error('未找到 #root 挂载点')
}

// 首屏默认工作台：有令牌时不等鉴权 / 壳渲染，先把页面 chunk 拉下来
if (getToken()) prefetchPage('workspace')

// index.html 的内联脚本已经把主题写到 dataset；这里在首次渲染前把材质 token
// 同步写进 :root，避免首屏拿到空变量（之后由 useUiPreferences 在切换时重写）。
applyThemeCssVars(document.documentElement.dataset.theme === 'light' ? 'light' : 'dark')

// 主题与 locale 配置在 App 内（ConfigProvider），此处只负责挂载
ReactDOM.createRoot(rootElement).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
