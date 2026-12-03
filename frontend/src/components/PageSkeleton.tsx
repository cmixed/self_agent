/**
 * 懒加载 / 首屏占位：与真实页面同构（标题行 + 两张卡），
 * 高度接近正常内容，替换成页面时不会出现「小转圈 → 长页面」的整块跳动。
 */
export default function PageSkeleton() {
  return (
    <div className="page-skeleton" aria-hidden="true">
      <div className="page-skeleton__bar" />
      <div className="page-skeleton__grid">
        <div className="page-skeleton__card" />
        <div className="page-skeleton__card" />
      </div>
    </div>
  )
}
