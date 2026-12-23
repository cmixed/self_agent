# 团队知识库助手 · 精简手机版

这是与 Web 前端并行的 **Flutter 手机端伴侣 App**（Android 优先），不是 Web 的
重写。它复用同一套 FastAPI 后端与 [客户端协议契约](../docs/client-contract.md)，
覆盖最常用的任务闭环，以及技能、知识库的只读浏览。

桌面图标、启动页 / 登录页图标统一来自仓库根目录的
[`branding/app-icon.svg`](../branding/app-icon.svg)，生成方式见
[`branding/README.md`](../branding/README.md)。

## 当前覆盖范围

已实现：

- 密码登录 / 注册（注册开关、密码最小长度读取 `/api/auth/config`）
- 提交任务：执行深度（自动 / 简洁 / 长文）、输出方式（生成内容 / 知识库原文）、
  是否检索知识库
- 通过 `POST /api/tasks/stream` 订阅 SSE，展示阶段进度、章节流式正文与执行日志
- 终止任务、继续生成（有检查点时）、重新生成
- 结果展示：Markdown 正文、参考来源、校验提示、失败章节、模型用量
- 任务历史：最近任务列表、打开历史结果、下拉刷新
- 技能只读：技能列表、指令正文、附件内容查看
- 知识库只读：知识库列表、文档列表、分类与当前权限标签
- 外观：跟随系统 / 浅色 / 深色，选择结果保存在本机
- 退出登录；服务器地址在登录页配置并持久化

暂不包含（继续留在 Web 端）：

- 知识库上传、类别管理、共享 / 审批、权限矩阵（仅提供只读浏览）
- 技能新建 / 编辑 / 导入 / 删除（仅提供只读浏览）
- 预设任务、长期记忆管理
- 团队管理、MCP 令牌、对外接口密钥、AI 助理
- 模型服务 / Provider 管理、邮箱验证码登录与找回密码
- iOS / Windows 端、推送通知、本地离线缓存

## 目录

```text
mobile/
├── lib/
│   ├── core/              # API 客户端、SSE 解析、DTO、服务器地址规范化
│   ├── screens/           # 登录、首页（5 个标签）、任务页、只读详情
│   ├── state/             # Session / 任务 / 历史 / 知识库 / 技能 / 主题
│   ├── widgets/           # 状态胶囊、Markdown、只读提示等共享组件
│   ├── utils/             # 时间与状态格式化
│   └── theme.dart         # Material 3 主题（青绿品牌色）
├── assets/brand/          # 由 branding/app-icon.svg 渲染的 App 内图标
├── test/                  # SSE、地址、任务状态、主题、只读页面
└── android/               # Android 工程（compileSdk / targetSdk = 36）
```

## 环境

- Flutter 3.50.x（Dart 3.14.x）
- JDK 17 以上（本机用 Corretto 21）
- Android SDK：Platform 36、Build-Tools 36.0.0、Platform-Tools

当前开发环境的 Flutter / JDK / Android SDK 装在仓库根目录的 `.tools/`（已在
`.gitignore` 中忽略），通过 `.tools/env.sh` 注入 `PATH`、`ANDROID_HOME` 等变量。
`.tools/` 不可移植，换机器时按 Flutter 官方文档重新安装即可。

```bash
source ../.tools/env.sh   # 仅当前机器需要；标准环境可跳过
cd mobile
flutter pub get
flutter analyze
flutter test
```

## 运行与构建

### 1. 让后端可被手机访问

手机不能访问 `127.0.0.1`。在仓库根目录用 `run-backend.sh` 启动后端（默认监听
`0.0.0.0:8000`）：

```bash
./run-backend.sh
```

脚本会忽略 shell 里可能残留的旧 `VIRTUAL_ENV`，并检查 `backend/.venv` 的脚本
是否仍指向已失效的旧仓库路径。Web 前端需要时另开终端运行
`cd frontend && npm run dev`；不要同时运行 `./run.sh`，否则会争用 8000 端口。

登录页的服务器地址填 `http://<电脑局域网 IP>:8000/api`。Android 模拟器可用
`http://10.0.2.2:8000/api`（默认值）。

也可以构建时用 `dart-define` 指定默认地址：

```bash
flutter run --dart-define=API_BASE_URL=http://192.168.1.10:8000/api
```

### 2. 真机运行 / 构建 APK

```bash
flutter devices                      # 确认 adb 能看到手机
flutter run -d <device-id>
flutter build apk --debug            # 产物在 build/app/outputs/flutter-apk/
flutter build apk --release          # 需先配置正式签名；当前模板为 debug 签名
```

> App 当前允许明文 HTTP（`android:usesCleartextTraffic="true"`）只为了本地演示。
> 部署到非本机环境前请改用 HTTPS，并移除该开关。
>
> 当前模板的 release 构建仍用 debug 签名（只适合演示）；正式分发前需要配置
> keystore 并通过 `key.properties` 注入签名信息。
>
> Gradle wrapper 使用腾讯云镜像下载 9.5.0 发行包（GitHub 在部分网络不可达）。
> 在能访问官方源的地区可把
> `android/gradle/wrapper/gradle-wrapper.properties` 改回
> `https://services.gradle.org/distributions/...`。

## 关键行为

- **任务在服务端执行**：离开任务页、切后台或断网只取消本地订阅，不会取消任务。
  回到前台且连接已断开时，重新订阅 `GET /api/tasks/{id}/stream`；也可以从历史页
  打开任务详情。
- **终止必须显式调用** `POST /api/tasks/{id}/cancel`，UI 等 `task_cancelled` 终态后再收尾。
- **SSE 断线不等于失败**：连接中断只显示重连提示；任务状态以服务端事件/详情为准。
- **令牌只存安全存储**（`flutter_secure_storage`），普通偏好用 `shared_preferences`；
  不保存密码，不保存 API Key。
- **不展示隐藏推理**：只展示阶段、事件消息与正文增量。

## 测试

```text
flutter analyze       0 issues
flutter test          15 passed
flutter build apk --debug    成功（约 190MB）
flutter build apk --release  成功（约 54MB，模板使用 debug 签名）
```

测试覆盖：

- `core/sse_parser.dart`：跨 chunk、CRLF / CR、多行 data、注释行、flush；
- `core/api_config.dart`：服务器地址规范化；
- `state/task_runner.dart` 的 `TaskRunState`：章节流式文本、终态结果、失败与续跑、
  历史详情展示。
- `widgets/markdown_view.dart`：结果 Markdown 在 `material_ui` 主题下可渲染
  （防止旧 `ThemeData` 缺字号导致结果区空白）。
- `state/theme_controller.dart`：外观模式的读取与持久化。
- `screens/knowledge_page.dart` / `screens/skills_page.dart`：只读列表到详情页的
  导航与渲染。

CI 的 Quality workflow 在 `mobile/**` 变更时运行 `flutter analyze` 与 `flutter test`；
APK 构建留在本地或发布流水线完成。

产物在 `build/app/outputs/flutter-apk/`。已在 Android 模拟器（`emulator-5554`）
安装 release APK，验证任务结果渲染、深色模式切换与持久化、知识库 / 技能只读界面；
实体真机上的 SSE 逐段刷新、断线重连与 APK 安装仍待完成。

## 常见问题

### `Failed to spawn: uvicorn` / `VIRTUAL_ENV` 不匹配

仓库曾从 `self_agent` 改名为 `team-kb-agent`。如果旧终端里还激活着旧虚拟环境，
会看到类似：

```text
warning: `VIRTUAL_ENV=/home/.../self_agent/backend/.venv` does not match ...
error: Failed to spawn: uvicorn
```

原因通常是 `backend/.venv` 中 `uvicorn` 等控制台脚本的 shebang 仍指向旧仓库路径。
请在仓库根目录执行：

```bash
deactivate 2>/dev/null || unset VIRTUAL_ENV
rm -rf backend/.venv
cd backend && uv sync
cd ..
./run-backend.sh
```

之后用 `./run-backend.sh` 启动即可；它会忽略残留的旧 `VIRTUAL_ENV`，并在 venv
仍指向失效路径时给出重建提示。
