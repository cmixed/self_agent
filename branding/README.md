# 品牌图标

图标源文件只在这里维护；Android 和 Web 使用同一套视觉。

## 文件

| 文件 | 用途 |
| --- | --- |
| `app-icon.svg` | 完整图标：青绿渐变圆角底 + 米白书本 + 薄荷四角星；Web favicon、Android 传统图标、App 内展示都来自它 |
| `app-icon-mark.svg` | 透明背景的书本 / 星星标记，用于 Android Adaptive Icon 前景（青绿底由系统图层提供） |

设计含义：打开的书代表团队知识库，四角星代表 Agent / AI 助手。配色取自
Web 与手机端的唯一青绿强调色：

```text
背景渐变  #128175 → #0F766E → #0B5F59
书本      #F4FAF8
星星      #A7EBDD
```

## 当前使用位置

- Web：`frontend/public/favicon.svg` 是 `app-icon.svg` 的副本。
- Android 传统图标：`mobile/android/app/src/main/res/mipmap-*/ic_launcher.png`。
- Android Adaptive Icon：
  - 前景 `mipmap-*/ic_launcher_foreground.png`（由 `app-icon-mark.svg` 渲染）；
  - 背景 `drawable/ic_launcher_background.xml`；
  - 图标定义 `mipmap-anydpi-v26/ic_launcher.xml`。
- App 内展示：`mobile/assets/brand/app-icon.png`（由 `app-icon.svg` 渲染）。

修改 SVG 后请同步重新生成上述 PNG 与 Web favicon，不要手改 PNG。

## 重新生成

用任意能渲染 SVG 的工具即可，例如 `rsvg-convert`（需本机安装 librsvg）：

```bash
# Android 传统图标
for spec in mdpi:48 hdpi:72 xhdpi:96 xxhdpi:144 xxxhdpi:192; do
  density=${spec%%:*}; size=${spec##*:}
  rsvg-convert -w "$size" -h "$size" branding/app-icon.svg \
    -o "mobile/android/app/src/main/res/mipmap-$density/ic_launcher.png"
done

# Android Adaptive Icon 前景（108dp 基础尺寸）
for spec in mdpi:108 hdpi:162 xhdpi:216 xxhdpi:324 xxxhdpi:432; do
  density=${spec%%:*}; size=${spec##*:}
  rsvg-convert -w "$size" -h "$size" branding/app-icon-mark.svg \
    -o "mobile/android/app/src/main/res/mipmap-$density/ic_launcher_foreground.png"
done

# App 内资源 + Web favicon
rsvg-convert -w 512 -h 512 branding/app-icon.svg \
  -o mobile/assets/brand/app-icon.png
cp branding/app-icon.svg frontend/public/favicon.svg
```

`app-icon-mark.svg` 是给青绿 / 深色背景用的，不要直接放在浅色页面做 logo；
浅色页面请使用完整图标，或先给标记增加深色单色版本。
