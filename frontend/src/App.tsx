import {
  ApiOutlined,
  CloudServerOutlined,
  BulbOutlined,
  DatabaseOutlined,
  HistoryOutlined,
  LinkOutlined,
  MenuFoldOutlined,
  MenuOutlined,
  MenuUnfoldOutlined,
  ReloadOutlined,
  RocketOutlined,
  SettingOutlined,
  TagsOutlined,
  TeamOutlined,
  LogoutOutlined,
} from '@ant-design/icons'
import { App as AntApp, Badge, Button, ConfigProvider, Drawer, Layout, Menu, Tooltip } from 'antd'
import type { MenuProps } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import type { ReactNode } from 'react'
import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from 'react'

import AppBootSkeleton from './components/AppBootSkeleton'
import AppDock from './components/AppDock'
import ErrorBoundary from './components/ErrorBoundary'
import { PageActivity } from './components/PageActivity'
import PageSkeleton from './components/PageSkeleton'
import PageSwitcher from './components/PageSwitcher'
import UserAvatar from './components/UserAvatar'
import { PageSearchBar, PageSearchProvider, usePageSearch } from './components/PageSearch'
import QuickSearch from './components/QuickSearch'
import ShortcutHelp from './components/ShortcutHelp'
import { getTeamPendingSummary } from './services/api'
import { fetchMe, getCachedUser, getToken, logout, onUnauthorized } from './services/auth'
import { prefetchPage } from './pages/preload'
import { prefetchAfterBoot } from './services/prefetch'
import ProviderSwitch from './components/ProviderSwitch'
import { ViewStackProvider, useViewStack } from './components/ViewStack'
import { BadgesProvider, useBadges, useReportBadge } from './state/badges'
import type { PageBadge } from './state/badges'
import { ShortcutProvider, useShortcut, useShortcuts } from './state/shortcuts'
import { useHealth } from './hooks/useHealth'
import { useIsNarrow } from './hooks/useIsNarrow'
import { NavProvider, isPageVisible, useNav } from './state/nav'
import type { PageKey } from './state/nav'
import { SoloModeProvider, useSoloMode } from './state/soloMode'
import { TaskRunProvider, useTaskList } from './state/taskRun'
import { APP_VERSION, BRAND_NAME, LAYOUT, buildThemeConfig } from './theme/config'
import type { ResolvedTheme, ThemeMode } from './theme/config'
import { useUiPreferences } from './theme/useUiPreferences'

// 页面与叠加视图按需加载：首屏只解析应用壳，页面重依赖（Markdown / 表格等）随路由拆包。
const TaskPage = lazy(() => import('./pages/Task'))
const KnowledgeBasePage = lazy(() => import('./pages/KnowledgeBase'))
const SkillsPage = lazy(() => import('./pages/Skills'))
const PresetsPage = lazy(() => import('./pages/Presets'))
const ProvidersPage = lazy(() => import('./pages/Providers'))
const HistoryPage = lazy(() => import('./pages/History'))
const MemoryPage = lazy(() => import('./pages/Memory'))
const TeamPage = lazy(() => import('./pages/Members'))
const IntegrationsPage = lazy(() => import('./pages/Integrations'))
const SettingsPage = lazy(() => import('./pages/Settings'))
const LoginPage = lazy(() => import('./pages/Login'))

const DocumentView = lazy(() => import('./components/DocumentView'))
const SkillView = lazy(() => import('./components/SkillView'))
const TaskDetailView = lazy(() => import('./components/TaskDetailView'))

const { Content, Sider } = Layout

interface PageMeta {
  key: PageKey
  label: string
  icon: ReactNode
  /** 顶栏主标题：加粗提亮 */
  title: string
  /** 顶栏副标题：一句话说明该板块 */
  description: string
}

const PAGE_META: PageMeta[] = [
  {
    key: 'workspace',
    label: '工作台',
    icon: <RocketOutlined />,
    title: '工作台',
    description: 'Agent 基于你的资料规划、检索、分章撰写并自校验。',
  },
  {
    key: 'knowledge',
    label: '知识库',
    icon: <DatabaseOutlined />,
    title: '知识库',
    description: '上传资料建库，按类别组织、按库共享与检索。',
  },
  {
    key: 'presets',
    label: '预设任务',
    icon: <TagsOutlined />,
    title: '预设任务',
    description: '快捷任务：一键填入输入框，或直接运行。',
  },
  {
    key: 'history',
    label: '任务历史',
    icon: <HistoryOutlined />,
    title: '任务历史',
    description: '历史任务的状态与结果，可查看正文、来源与校验。',
  },
  {
    key: 'skills',
    label: '技能',
    icon: <ApiOutlined />,
    title: '技能',
    description: 'Agent 可调用的技能，以 SKILL.md 目录保存。',
  },
  {
    key: 'memory',
    label: '长期记忆',
    icon: <BulbOutlined />,
    title: '长期记忆',
    description: '跨任务保留的偏好与信息，后续任务按模式生效。',
  },
  {
    key: 'team',
    label: '团队管理',
    icon: <TeamOutlined />,
    title: '团队管理',
    description: '成员、分组、共享与权限集中管理。',
  },
  {
    key: 'integrations',
    label: '接入与自动化',
    icon: <LinkOutlined />,
    title: '接入与自动化',
    description: '接口密钥、MCP 令牌与 AI 助理：程序与模型操作团队的三种通道。',
  },
  {
    key: 'providers',
    label: '模型服务',
    icon: <CloudServerOutlined />,
    title: '模型服务',
    description: '接入模型接口：OpenAI 兼容端点或本地 Ollama。',
  },
  {
    key: 'settings',
    label: '设置',
    icon: <SettingOutlined />,
    title: '设置',
    description: '长期偏好与提醒，只保存在当前浏览器。',
  },
]

export default function App() {
  const { mode, resolvedMode, setMode, toggleMode, showPageSwitcher, setShowPageSwitcher } =
    useUiPreferences()
  // false = 未登录；null = 有待校验的令牌但没有缓存用户。
  // 有令牌 + 缓存用户时先按已登录渲染，`fetchMe` 在后台校验：避免每次刷新都先
  // 闪一层全屏转圈、再整块换成应用壳。
  const [authed, setAuthed] = useState<boolean | null>(() => {
    if (!getToken()) return false
    return getCachedUser() ? true : null
  })

  useEffect(() => {
    let alive = true
    onUnauthorized(() => {
      if (alive) setAuthed(false)
    })
    const bootstrap = async () => {
      if (!getToken()) {
        if (alive) setAuthed(false)
        return
      }
      try {
        await fetchMe()
        if (alive) setAuthed(true)
      } catch {
        if (alive) setAuthed(false)
      }
    }
    void bootstrap()
    return () => {
      alive = false
      onUnauthorized(null)
    }
  }, [])

  // 登录成功后立即预热默认工作台；首屏已由 main.tsx 提前触发
  useEffect(() => {
    if (authed === true) prefetchPage('workspace')
  }, [authed])

  const handleLogout = async () => {
    await logout()
    setAuthed(false)
  }

  return (
    <ConfigProvider locale={zhCN} theme={buildThemeConfig(resolvedMode)}>
      <AntApp>
        {authed === null ? (
          <AppBootSkeleton />
        ) : authed === false ? (
          <Suspense fallback={<PageSkeleton />}>
            <LoginPage onSuccess={() => setAuthed(true)} />
          </Suspense>
        ) : (
          /* 任务运行状态提升到 App 层：切换页面不丢进度，任务继续在后台执行 */
          <NavProvider>
            <SoloModeProvider>
              <TaskRunProvider>
                <ViewStackProvider>
                  <ShortcutProvider>
                    <BadgesProvider>
                      <PageSearchProvider>
                        <AppShell
                          mode={mode}
                          resolvedMode={resolvedMode}
                          setMode={setMode}
                          toggleMode={toggleMode}
                          showPageSwitcher={showPageSwitcher}
                          setShowPageSwitcher={setShowPageSwitcher}
                          onLogout={() => void handleLogout()}
                        />
                      </PageSearchProvider>
                    </BadgesProvider>
                  </ShortcutProvider>
                </ViewStackProvider>
              </TaskRunProvider>
            </SoloModeProvider>
          </NavProvider>
        )}
      </AntApp>
    </ConfigProvider>
  )
}

function AppShell({
  mode,
  resolvedMode,
  setMode,
  toggleMode,
  showPageSwitcher,
  setShowPageSwitcher,
  onLogout,
}: {
  mode: ThemeMode
  resolvedMode: ResolvedTheme
  setMode: (mode: ThemeMode) => void
  toggleMode: () => void
  showPageSwitcher: boolean
  setShowPageSwitcher: (visible: boolean) => void
  onLogout: () => void
}) {
  const { page, navigate } = useNav()
  const { soloMode } = useSoloMode()
  const [collapsed, setCollapsed] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(false)
  // 访问过的页面保持挂载：切走只隐藏，回来时列表、筛选、滚动位置都还在，
  // 不再重新请求一次并经历「骨架 → 内容」的跳动。最多 9 个页面，内存可控。
  const [visited, setVisited] = useState<PageKey[]>(() => [page])
  const narrow = useIsNarrow()

  useEffect(() => {
    setVisited((prev) => (prev.includes(page) ? prev : [...prev, page]))
  }, [page])

  // 登录后空闲预取：优先页面 chunk + 公共列表数据，再补其余页面（单人模式不预取团队页）
  useEffect(() => prefetchAfterBoot(soloMode), [soloMode])

  // 首次进入某页时，visited 要到 effect 之后才更新；这里先把当前页并入渲染集合，
  // 否则切页的第一帧会出现「全部隐藏」的空白。
  const renderedPages = useMemo(
    () => (visited.includes(page) ? visited : [...visited, page]),
    [page, visited],
  )

  // 内容区是唯一的滚动容器；页面常驻后切页要恢复各自的位置，
  // 否则从长页面切到短页面会「继承」上一页的 scrollTop，看起来像内容错位。
  const contentRef = useRef<HTMLElement | null>(null)
  const pageScrollRef = useRef<Partial<Record<PageKey, number>>>({})
  const prevPageRef = useRef(page)

  useLayoutEffect(() => {
    const container = contentRef.current
    if (!container) return
    const previous = prevPageRef.current
    if (previous !== page) {
      pageScrollRef.current[previous] = container.scrollTop
      prevPageRef.current = page
    }
    container.scrollTop = pageScrollRef.current[page] ?? 0
  }, [page])

  const { health, loaded, reload } = useHealth()
  const { running, runningTasks, finishedTasks } = useTaskList()
  const { overlays, canGoBack, back, closeAll } = useViewStack()
  const { setHelpOpen, searchOpen, setSearchOpen, register, unregister } = useShortcuts()
  const { badges } = useBadges()
  const {
    openSearch: triggerPageSearch,
    open: pageSearchOpen,
    closeSearch: closePageSearch,
  } = usePageSearch()

  // 切页时收起页内搜索：避免上一个页面的关键词继续过滤新页面
  useEffect(() => {
    closePageSearch()
  }, [closePageSearch, page])

  // 工作台徽标：运行中任务用圆点，待查看任务显示数字
  const workspaceBadge = useMemo<PageBadge>(() => {
    const pending = finishedTasks.length
    if (pending > 0) return { count: pending }
    if (running || runningTasks.length > 0) return { dot: true }
    return {}
  }, [running, runningTasks.length, finishedTasks.length])
  useReportBadge('workspace', workspaceBadge)

  // 当前成员：侧栏头像与昵称、管理员入口都读它。
  // 资料页改完后派发 app:refresh，这里从本地缓存同步一次（不额外请求 /me）。
  const [currentUser, setCurrentUser] = useState(() => getCachedUser())
  useEffect(() => {
    const sync = () => setCurrentUser(getCachedUser())
    window.addEventListener('app:refresh', sync)
    return () => window.removeEventListener('app:refresh', sync)
  }, [])

  // 团队待办徽标：由应用壳自己拉，不依赖团队页是否打开过。
  // 原来这个数字由团队页上报，用户从没进过团队页就永远看不到——徽标成了摆设。
  const [teamPending, setTeamPending] = useState({ shares: 0, members: 0 })
  const loadTeamPending = useCallback(async () => {
    // 单人模式隐藏团队页，也不再请求待办徽标
    if (soloMode || getCachedUser()?.role !== 'admin') {
      setTeamPending({ shares: 0, members: 0 })
      return
    }
    try {
      const summary = await getTeamPendingSummary()
      setTeamPending({ shares: summary.pending_shares, members: summary.pending_group_members })
    } catch {
      // 失败静默：徽标不是关键路径，下次刷新会再试
    }
  }, [soloMode])
  useEffect(() => {
    void loadTeamPending()
  }, [loadTeamPending])
  // 处理完一条审批后页面会派发 app:refresh，徽标跟着重算
  useEffect(() => {
    const handler = () => {
      void loadTeamPending()
    }
    window.addEventListener('app:refresh', handler)
    return () => window.removeEventListener('app:refresh', handler)
  }, [loadTeamPending])
  const teamBadge = useMemo<PageBadge>(() => {
    const count = teamPending.shares + teamPending.members
    return count > 0 ? { count, warning: true } : {}
  }, [teamPending])
  useReportBadge('team', teamBadge)

  const menuTheme = resolvedMode === 'dark' ? 'dark' : 'light'
  const healthy = health?.status === 'ok'
  const healthColor = !loaded ? 'default' : healthy ? 'success' : 'error'
  const isLocalModel = Boolean(health?.llm_local)
  // 模型名只在上方选择器显示一次；状态行只说连接结论，避免重复
  const healthText = !loaded ? '检查中…' : healthy ? '已连接' : '后端未连接'
  const healthDetail = healthy
    ? `${isLocalModel ? '本地 · ' : ''}${health?.llm_model || health?.llm_label || '模型'} 已连接。${
        health?.llm_configured ? '模型服务已就绪' : '尚未配置 API Key'
      }`
    : '无法连接后端（请确认 FastAPI 已启动）'

  // 侧栏底部唯一的刷新入口：同时重拉健康状态和当前页数据，
  // 不再在顶栏和状态卡片里各放一个，避免同一个动作出现两处按钮
  const refreshAll = useCallback(() => {
    reload()
    window.dispatchEvent(new CustomEvent('app:refresh'))
  }, [reload])

  // 团队管理 / 接入与自动化既只对管理员开放，也在单人模式下整体隐藏（后端仍会二次校验）。
  // 单一判据 `isPageVisible` 同时供侧栏、顶栏切换器、全局搜索与快捷键使用。
  const isAdmin = currentUser?.role === 'admin'
  const visiblePages = useMemo(
    () => PAGE_META.filter((item) => isPageVisible(item.key, isAdmin, soloMode)),
    [isAdmin, soloMode],
  )
  const visibleKeySet = useMemo(() => new Set(visiblePages.map((item) => item.key)), [visiblePages])
  // 开启单人模式时若正停留在被隐藏的页面（如团队管理），回到工作台；
  // 已挂载的隐藏页面也从渲染集合里剔除，避免继续在后台运行。
  useEffect(() => {
    if (!visibleKeySet.has(page)) navigate('workspace')
  }, [visibleKeySet, page, navigate])
  const activeRenderedPages = useMemo(
    () => renderedPages.filter((key) => visibleKeySet.has(key)),
    [renderedPages, visibleKeySet],
  )
  // 「团队管理 / 接入与自动化 / 模型服务 / 设置」属于配置类页面，整组放在分隔线下方；
  // 非管理员看不到前两个时，线自动上移到「模型服务」之前。
  const configGroupStart = visiblePages.findIndex((item) =>
    ['team', 'integrations', 'providers', 'settings'].includes(item.key),
  )
  const menuItems: MenuProps['items'] = visiblePages.flatMap((item, index) => {
    const badge = badges[item.key]
    const withBadge =
      badge?.count != null && badge.count > 0 ? (
        <Badge
          count={badge.count}
          size="small"
          offset={[2, -2]}
          color={badge.warning ? 'orange' : undefined}
        >
          {item.icon}
        </Badge>
      ) : badge?.dot ? (
        <Badge dot offset={[2, -2]}>
          {item.icon}
        </Badge>
      ) : (
        item.icon
      )
    const entry: NonNullable<MenuProps['items']>[number] = {
      key: item.key,
      label: (
        // 悬停即预热目标页 chunk，点击时通常已经加载完（见 PAGE_IMPORTS）
        <span className="app-menu__label" onPointerEnter={() => prefetchPage(item.key)}>
          {item.label}
        </span>
      ),
      icon: withBadge,
    }
    // 配置类页面整组之前加一条分隔线
    return index === configGroupStart ? [{ type: 'divider' as const }, entry] : [entry]
  })

  const handleNav = useCallback(
    (key: PageKey) => {
      // 从侧栏切页时退出所有叠加视图与页内搜索，回到正常浏览
      closeAll()
      closePageSearch()
      navigate(key)
      setDrawerOpen(false)
    },
    [closeAll, closePageSearch, navigate],
  )

  // 统一快捷键：动作在应用壳注册，HELP 面板与按键提示共用同一份元数据
  useShortcut('help', () => setHelpOpen(true))
  useShortcut('search', triggerPageSearch)
  useShortcut('toggleTheme', () => toggleMode())
  useShortcut('goBack', () => {
    // 搜索面板打开时 Esc 先关它，不误触内容区的「返回上一层」
    if (searchOpen) {
      setSearchOpen(false)
      return
    }
    if (pageSearchOpen) {
      closePageSearch()
      return
    }
    if (!canGoBack) return false
    back()
  })
  // G 序列的动作 id 随可见页面动态生成，用 effect 注册而不是在循环里调 hook
  useEffect(() => {
    const ids = visiblePages.map((item) => {
      const id = `page:${item.key}`
      register(id, () => handleNav(item.key), true)
      return id
    })
    return () => ids.forEach(unregister)
  }, [visiblePages, handleNav, register, unregister])

  // 页面元素按板块缓存；页面组件本身常驻，切走只切换可见性（见下方 app-layer）。
  // 元素引用保持稳定后，外壳的其它状态变化（徽标 / 健康状态等）不会带着所有页面重渲染。
  const pageViews = useMemo<Record<PageKey, ReactNode>>(
    () => ({
      workspace: <TaskPage />,
      knowledge: <KnowledgeBasePage />,
      presets: <PresetsPage />,
      history: <HistoryPage />,
      skills: <SkillsPage />,
      memory: <MemoryPage />,
      team: <TeamPage />,
      integrations: <IntegrationsPage />,
      providers: <ProvidersPage />,
      settings: (
        <SettingsPage
          mode={mode}
          setMode={setMode}
          showPageSwitcher={showPageSwitcher}
          setShowPageSwitcher={setShowPageSwitcher}
        />
      ),
    }),
    [mode, setMode, setShowPageSwitcher, showPageSwitcher],
  )

  const nav = (
    <>
      <div className="brand">
        <div className="brand-logo">AI</div>
        <div className="brand-text">
          <div className="brand-name">{BRAND_NAME}</div>
          <div className="brand-subtitle">{APP_VERSION}</div>
        </div>
      </div>
      <Menu
        className="app-menu"
        theme={menuTheme}
        mode="inline"
        selectedKeys={[page]}
        items={menuItems}
        onClick={(event) => handleNav(event.key as PageKey)}
      />
      <div className="sider-footer">
        {/* 一条：左侧模型（点击切换）+ 右侧连接状态小点，悬停看详情 */}
        <div className="sider-system">
          {healthy ? (
            <ProviderSwitch
              activeProvider={health?.llm_provider ?? ''}
              // 任一任务在跑时禁止切换模型：避免同一次运行混用两个 Provider
              running={running || runningTasks.length > 0}
              onSwitched={reload}
            />
          ) : (
            <span className="sider-system__offline">{healthText}</span>
          )}
          <Tooltip title={healthDetail} placement="topLeft">
            <span className="sider-system__dot" aria-label={healthDetail}>
              <Badge status={healthColor} />
            </span>
          </Tooltip>
        </div>
        <div className="sider-account">
          <UserAvatar user={currentUser} size={28} className="sider-account-avatar" />
          <div className="sider-account-meta">
            <span className="sider-account-name">{currentUser?.display_name || '成员'}</span>
            <span className="sider-account-role">
              {currentUser?.role === 'admin' ? '管理员' : '成员'}
            </span>
          </div>
          <Tooltip title="刷新（状态与当前页数据）">
            <Button
              type="text"
              size="small"
              aria-label="刷新"
              icon={<ReloadOutlined />}
              onClick={refreshAll}
            />
          </Tooltip>
          <Tooltip title="退出登录">
            <Button
              type="text"
              size="small"
              aria-label="退出登录"
              icon={<LogoutOutlined />}
              onClick={onLogout}
            />
          </Tooltip>
        </div>
      </div>
    </>
  )

  return (
    <Layout className="app-shell">
      {narrow ? (
        <Drawer
          placement="left"
          width={LAYOUT.drawerWidth}
          open={drawerOpen}
          onClose={() => setDrawerOpen(false)}
          closable={false}
          styles={{ body: { padding: 0 } }}
        >
          <div className="app-sider app-sider--drawer">{nav}</div>
        </Drawer>
      ) : (
        <Sider
          className="app-sider"
          theme={menuTheme}
          width={LAYOUT.sidebarWidth}
          collapsedWidth={LAYOUT.sidebarCollapsedWidth}
          collapsed={collapsed}
          trigger={null}
        >
          {nav}
        </Sider>
      )}

      <Layout>
        <div className="app-header">
          {narrow ? (
            <Button
              type="text"
              aria-label="打开导航"
              icon={<MenuOutlined />}
              onClick={() => setDrawerOpen(true)}
            />
          ) : (
            <Button
              type="text"
              aria-label={collapsed ? '展开侧边栏' : '折叠侧边栏'}
              icon={collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
              onClick={() => setCollapsed((prev) => !prev)}
            />
          )}
          <div className="app-header-title">
            <span className="app-header-title__name">
              {PAGE_META.find((item) => item.key === page)?.title}
            </span>
            <span className="app-header-title__desc">
              {PAGE_META.find((item) => item.key === page)?.description}
            </span>
          </div>
          <PageSearchBar />
          <div className="app-header-right">
            {showPageSwitcher ? (
              <PageSwitcher
                page={page}
                pages={visiblePages.map((item) => ({
                  key: item.key,
                  label: item.label,
                  icon: item.icon,
                }))}
                badges={badges}
                onNavigate={handleNav}
              />
            ) : null}
          </div>
        </div>

        <Content className="app-content" ref={contentRef}>
          <ErrorBoundary>
            {/* 访问过的页面常驻；当前板块（无叠加视图时）可见，其余只隐藏不卸载 */}
            {activeRenderedPages.map((key) => {
              const visible = key === page && overlays.length === 0
              return (
                <div key={key} className={visible ? 'app-layer' : 'app-layer is-hidden'}>
                  <PageActivity active={key === page}>
                    <Suspense fallback={<PageSkeleton page={key} />}>{pageViews[key]}</Suspense>
                  </PageActivity>
                </div>
              )
            })}
            {/* 叠加视图（任务详情 / 文档阅读），可嵌套返回 */}
            {overlays.map((entry, index) => (
              <div
                key={entry.id}
                className={index === overlays.length - 1 ? 'app-layer' : 'app-layer is-hidden'}
              >
                <Suspense fallback={<PageSkeleton />}>
                  {entry.view.kind === 'document' ? (
                    <DocumentView
                      documentId={entry.view.documentId}
                      filename={entry.view.filename}
                    />
                  ) : entry.view.kind === 'skill' ? (
                    <SkillView skill={entry.view.skill} />
                  ) : (
                    <TaskDetailView taskId={entry.view.taskId} />
                  )}
                </Suspense>
              </div>
            ))}
          </ErrorBoundary>
        </Content>
      </Layout>
      {/* 底部浮动操作坞：当前页操作 / 全局操作 / 任务胶囊（搜索只在顶栏，§17） */}
      <AppDock
        onHelp={() => setHelpOpen(true)}
        onToggleTheme={toggleMode}
        resolvedMode={resolvedMode}
        onBack={back}
        canBack={canGoBack}
      />
      <ShortcutHelp />
      <QuickSearch />
    </Layout>
  )
}
