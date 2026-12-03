/**
 * 登录态校验阶段的占位：渲染与真实外壳同形的骨架（侧栏 + 顶栏 + 内容块），
 * 校验完成后直接换成内容，而不是「全屏转圈 → 整块壳」的跳动。
 */
export default function AppBootSkeleton() {
  return (
    <div className="boot-shell" aria-hidden="true">
      <div className="boot-shell__sider" />
      <div className="boot-shell__main">
        <div className="boot-shell__header" />
        <div className="boot-shell__content">
          <div className="boot-shell__bar" />
          <div className="boot-shell__card" />
        </div>
      </div>
    </div>
  )
}
