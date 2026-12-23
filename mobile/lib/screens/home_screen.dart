import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../core/models.dart';
import '../state/history_controller.dart';
import '../state/knowledge_controller.dart';
import '../state/session_controller.dart';
import '../state/skills_controller.dart';
import '../state/theme_controller.dart';
import '../utils/formatters.dart';
import '../widgets/status_chip.dart';
import 'knowledge_page.dart';
import 'skills_page.dart';
import 'task_screen.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.session, required this.theme});

  final SessionController session;
  final ThemeController theme;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> with WidgetsBindingObserver {
  late final HistoryController _history;
  late final KnowledgeController _knowledge;
  late final SkillsController _skills;
  int _tab = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _history = HistoryController(widget.session.api);
    _knowledge = KnowledgeController(widget.session.api);
    _skills = SkillsController(widget.session.api);
    unawaited(_history.refresh());
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _history.dispose();
    _knowledge.dispose();
    _skills.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed) return;
    if (_tab == 1) {
      unawaited(_history.refresh());
    } else if (_tab == 2) {
      unawaited(_knowledge.refresh());
    } else if (_tab == 3) {
      unawaited(_skills.refresh());
    }
  }

  Future<void> _openNewTask(TaskRequest request) async {
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) =>
            TaskScreen.newTask(api: widget.session.api, request: request),
      ),
    );
    if (!mounted) return;
    unawaited(_history.refresh());
  }

  Future<void> _openExistingTask(String taskId) async {
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) =>
            TaskScreen.existing(api: widget.session.api, taskId: taskId),
      ),
    );
    if (!mounted) return;
    unawaited(_history.refresh());
  }

  String get _title {
    switch (_tab) {
      case 1:
        return '任务历史';
      case 2:
        return '知识库';
      case 3:
        return '技能';
      case 4:
        return '我的';
      default:
        return '团队知识库助手';
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(_title),
        actions: [
          if (_tab == 1)
            _refreshAction(
              tooltip: '刷新历史',
              loading: _history.loading,
              onPressed: () => unawaited(_history.refresh()),
            ),
          if (_tab == 2)
            _refreshAction(
              tooltip: '刷新知识库',
              loading: _knowledge.loading,
              onPressed: () => unawaited(_knowledge.refresh()),
            ),
          if (_tab == 3)
            _refreshAction(
              tooltip: '刷新技能',
              loading: _skills.loading,
              onPressed: () => unawaited(_skills.refresh()),
            ),
        ],
      ),
      body: IndexedStack(
        index: _tab,
        children: [
          _WorkspaceTab(session: widget.session, onOpenTask: _openNewTask),
          _HistoryTab(controller: _history, onOpenTask: _openExistingTask),
          KnowledgePage(controller: _knowledge, api: widget.session.api),
          SkillsPage(controller: _skills, api: widget.session.api),
          _MeTab(session: widget.session, theme: widget.theme),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (index) {
          setState(() => _tab = index);
          if (index == 1) {
            unawaited(_history.refresh());
          } else if (index == 2) {
            unawaited(_knowledge.refresh());
          } else if (index == 3) {
            unawaited(_skills.refresh());
          }
        },
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.auto_awesome_outlined),
            selectedIcon: Icon(Icons.auto_awesome),
            label: '任务',
          ),
          NavigationDestination(
            icon: Icon(Icons.history_outlined),
            selectedIcon: Icon(Icons.history),
            label: '历史',
          ),
          NavigationDestination(
            icon: Icon(Icons.folder_outlined),
            selectedIcon: Icon(Icons.folder),
            label: '知识库',
          ),
          NavigationDestination(
            icon: Icon(Icons.extension_outlined),
            selectedIcon: Icon(Icons.extension),
            label: '技能',
          ),
          NavigationDestination(
            icon: Icon(Icons.person_outline),
            selectedIcon: Icon(Icons.person),
            label: '我的',
          ),
        ],
      ),
    );
  }

  Widget _refreshAction({
    required String tooltip,
    required bool loading,
    required VoidCallback onPressed,
  }) {
    return IconButton(
      tooltip: tooltip,
      onPressed: loading ? null : onPressed,
      icon: const Icon(Icons.refresh),
    );
  }
}

class _WorkspaceTab extends StatefulWidget {
  const _WorkspaceTab({required this.session, required this.onOpenTask});

  final SessionController session;
  final Future<void> Function(TaskRequest request) onOpenTask;

  @override
  State<_WorkspaceTab> createState() => _WorkspaceTabState();
}

class _WorkspaceTabState extends State<_WorkspaceTab> {
  final _queryController = TextEditingController();
  String _depth = 'auto';
  String _outputMode = 'generate';
  bool _retrieve = true;

  @override
  void dispose() {
    _queryController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final query = _queryController.text.trim();
    if (query.isEmpty) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('请先写下要交给 Agent 的任务')));
      return;
    }
    FocusScope.of(context).unfocus();
    final request = TaskRequest(
      query: query,
      depth: _depth,
      outputMode: _outputMode,
      retrievalMode: _outputMode == 'verbatim' || _retrieve ? 'all' : 'none',
    );
    await widget.onOpenTask(request);
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final name =
        widget.session.user?.displayName ??
        widget.session.user?.username ??
        '成员';
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
      children: [
        Text(
          '你好，$name',
          style: Theme.of(context).textTheme.titleMedium
              ?.copyWith(fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 4),
        Text(
          '提交后任务在服务端执行，切后台或离开页面都不会中断。',
          style: Theme.of(context).textTheme.bodySmall
              ?.copyWith(color: scheme.onSurfaceVariant, height: 1.5),
        ),
        const SizedBox(height: 16),
        Card(
          elevation: 0,
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                TextField(
                  controller: _queryController,
                  minLines: 3,
                  maxLines: 6,
                  textInputAction: TextInputAction.newline,
                  decoration: const InputDecoration(
                    labelText: '要完成什么任务？',
                    alignLabelWithHint: true,
                    hintText: '例如：根据我的资料写一篇 RAG 技术综述',
                  ),
                ),
                const SizedBox(height: 16),
                DropdownButtonFormField<String>(
                  initialValue: _depth,
                  decoration: const InputDecoration(
                    labelText: '执行深度',
                    prefixIcon: Icon(Icons.tune_outlined),
                  ),
                  items: const [
                    DropdownMenuItem(value: 'auto', child: Text('自动')),
                    DropdownMenuItem(value: 'brief', child: Text('简洁回答')),
                    DropdownMenuItem(value: 'longform', child: Text('长文生成')),
                  ],
                  onChanged: (value) {
                    if (value != null) setState(() => _depth = value);
                  },
                ),
                const SizedBox(height: 12),
                DropdownButtonFormField<String>(
                  initialValue: _outputMode,
                  decoration: const InputDecoration(
                    labelText: '输出方式',
                    prefixIcon: Icon(Icons.description_outlined),
                  ),
                  items: const [
                    DropdownMenuItem(value: 'generate', child: Text('生成内容')),
                    DropdownMenuItem(value: 'verbatim', child: Text('直接输出原文')),
                  ],
                  onChanged: (value) {
                    if (value != null) setState(() => _outputMode = value);
                  },
                ),
                const SizedBox(height: 4),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('检索知识库'),
                  subtitle: Text(
                    _outputMode == 'verbatim'
                        ? '原文模式自动选择文档，使用全库'
                        : '关闭后完全不读取知识库',
                  ),
                  value: _outputMode == 'verbatim' ? true : _retrieve,
                  onChanged: _outputMode == 'verbatim'
                      ? null
                      : (value) => setState(() => _retrieve = value),
                ),
                const SizedBox(height: 8),
                FilledButton.icon(
                  onPressed: _submit,
                  icon: const Icon(Icons.send),
                  label: const Text('开始任务'),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 16),
        Card(
          elevation: 0,
          color: scheme.surfaceContainerHighest.withValues(alpha: 0.5),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Icon(Icons.lightbulb_outline, color: scheme.primary),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    '精简手机版覆盖核心任务闭环，技能与知识库支持只读浏览；'
                    '上传、编辑、团队与模型服务请在 Web 端操作。',
                    style: Theme.of(context).textTheme.bodySmall
                        ?.copyWith(color: scheme.onSurfaceVariant, height: 1.6),
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}

class _HistoryTab extends StatelessWidget {
  const _HistoryTab({required this.controller, required this.onOpenTask});

  final HistoryController controller;
  final Future<void> Function(String taskId) onOpenTask;

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: controller,
      builder: (context, _) {
        if (controller.tasks.isEmpty) {
          if (controller.loading) {
            return const Center(child: CircularProgressIndicator());
          }
          if (controller.error != null) {
            return _HistoryMessage(
              icon: Icons.cloud_off_outlined,
              title: '加载任务历史失败',
              message: controller.error!,
              action: FilledButton.icon(
                onPressed: () => unawaited(controller.refresh()),
                icon: const Icon(Icons.refresh),
                label: const Text('重试'),
              ),
            );
          }
          return RefreshIndicator(
            onRefresh: controller.refresh,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              children: const [
                SizedBox(height: 110),
                _HistoryMessage(
                  icon: Icons.history,
                  title: '还没有任务',
                  message: '去「任务」页提交第一个任务，完成后结果会出现在这里。',
                ),
              ],
            ),
          );
        }

        final scheme = Theme.of(context).colorScheme;
        return RefreshIndicator(
          onRefresh: controller.refresh,
          child: ListView.separated(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
            itemCount: controller.tasks.length + 1,
            separatorBuilder: (_, _) => const SizedBox(height: 10),
            itemBuilder: (context, index) {
              if (index == 0) {
                return Row(
                  children: [
                    Text(
                      '最近 ${controller.tasks.length} 个任务',
                      style: Theme.of(context).textTheme.bodySmall
                          ?.copyWith(color: scheme.onSurfaceVariant),
                    ),
                    const Spacer(),
                    if (controller.loading)
                      const SizedBox(
                        width: 14,
                        height: 14,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      ),
                  ],
                );
              }
              final task = controller.tasks[index - 1];
              return _TaskTile(
                task: task,
                onTap: () => unawaited(onOpenTask(task.taskId)),
              );
            },
          ),
        );
      },
    );
  }
}

class _HistoryMessage extends StatelessWidget {
  const _HistoryMessage({
    required this.icon,
    required this.title,
    required this.message,
    this.action,
  });

  final IconData icon;
  final String title;
  final String message;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 28),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 46, color: scheme.onSurfaceVariant),
          const SizedBox(height: 12),
          Text(
            title,
            style: Theme.of(context).textTheme.titleMedium
                ?.copyWith(fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 6),
          Text(
            message,
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.bodyMedium
                ?.copyWith(color: scheme.onSurfaceVariant, height: 1.5),
          ),
          if (action != null) ...[const SizedBox(height: 16), action!],
        ],
      ),
    );
  }
}

class _TaskTile extends StatelessWidget {
  const _TaskTile({required this.task, required this.onTap});

  final TaskSummary task;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final message = task.message;
    final stage = task.stage;
    return Card(
      elevation: 0,
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  TaskStatusChip(status: task.status),
                  const Spacer(),
                  Text(
                    formatDateTime(task.finishedAt ?? task.createdAt),
                    style: Theme.of(context).textTheme.bodySmall
                        ?.copyWith(color: scheme.onSurfaceVariant),
                  ),
                ],
              ),
              const SizedBox(height: 10),
              Text(
                task.query,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: Theme.of(context).textTheme.titleSmall
                    ?.copyWith(fontWeight: FontWeight.w600),
              ),
              if (task.isRunning && (stage != null || message != null)) ...[
                const SizedBox(height: 8),
                Row(
                  children: [
                    Icon(Icons.sync, size: 14, color: scheme.onSurfaceVariant),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(
                        message ?? stage!,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: Theme.of(context).textTheme.bodySmall
                            ?.copyWith(color: scheme.onSurfaceVariant),
                      ),
                    ),
                  ],
                ),
              ],
              if (task.status == 'failed' && task.errorType != null) ...[
                const SizedBox(height: 6),
                Text(
                  '失败原因：${task.errorType}',
                  style: Theme.of(context).textTheme.bodySmall
                      ?.copyWith(color: scheme.error),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _MeTab extends StatefulWidget {
  const _MeTab({required this.session, required this.theme});

  final SessionController session;
  final ThemeController theme;

  @override
  State<_MeTab> createState() => _MeTabState();
}

class _MeTabState extends State<_MeTab> {
  bool _loggingOut = false;

  String _themeModeLabel(ThemeMode mode) {
    return switch (mode) {
      ThemeMode.light => '浅色',
      ThemeMode.dark => '深色',
      ThemeMode.system => '跟随系统',
    };
  }

  Future<void> _logout() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('退出登录'),
        content: const Text('退出后需要重新输入账号密码，任务会继续在服务端执行。'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('取消'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('退出'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    setState(() => _loggingOut = true);
    await widget.session.logout();
    if (!mounted) return;
    setState(() => _loggingOut = false);
  }

  @override
  Widget build(BuildContext context) {
    final session = widget.session;
    final user = session.user;
    final scheme = Theme.of(context).colorScheme;
    final displayName = user?.displayName ?? '成员';
    final initial = displayName.isNotEmpty
        ? displayName.substring(0, 1).toUpperCase()
        : '?';
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 28),
      children: [
        Card(
          elevation: 0,
          child: Padding(
            padding: const EdgeInsets.all(18),
            child: Row(
              children: [
                CircleAvatar(
                  radius: 28,
                  backgroundColor: scheme.primaryContainer,
                  foregroundColor: scheme.onPrimaryContainer,
                  child: Text(
                    initial,
                    style: const TextStyle(
                      fontSize: 22,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        displayName,
                        style: Theme.of(context).textTheme.titleMedium
                            ?.copyWith(fontWeight: FontWeight.w700),
                      ),
                      if (user?.username != null)
                        Text(
                          '@${user!.username}',
                          style: Theme.of(context).textTheme.bodySmall
                              ?.copyWith(color: scheme.onSurfaceVariant),
                        ),
                      if (user?.email != null)
                        Text(
                          user!.email!,
                          style: Theme.of(context).textTheme.bodySmall
                              ?.copyWith(color: scheme.onSurfaceVariant),
                        ),
                    ],
                  ),
                ),
                if (user?.role == 'admin')
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 8,
                      vertical: 4,
                    ),
                    decoration: BoxDecoration(
                      color: scheme.secondaryContainer,
                      borderRadius: BorderRadius.circular(999),
                    ),
                    child: Text(
                      '管理员',
                      style: TextStyle(
                        fontSize: 11,
                        color: scheme.onSecondaryContainer,
                      ),
                    ),
                  ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        Card(
          elevation: 0,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 14, 16, 16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Icon(
                      Icons.brightness_6_outlined,
                      size: 20,
                      color: scheme.onSurfaceVariant,
                    ),
                    const SizedBox(width: 10),
                    Text(
                      '外观',
                      style: Theme.of(context).textTheme.titleSmall
                          ?.copyWith(fontWeight: FontWeight.w700),
                    ),
                    const Spacer(),
                    Text(
                      _themeModeLabel(widget.theme.mode),
                      style: Theme.of(context).textTheme.bodySmall
                          ?.copyWith(color: scheme.onSurfaceVariant),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                SegmentedButton<ThemeMode>(
                  segments: const [
                    ButtonSegment(value: ThemeMode.system, label: Text('跟随系统')),
                    ButtonSegment(value: ThemeMode.light, label: Text('浅色')),
                    ButtonSegment(value: ThemeMode.dark, label: Text('深色')),
                  ],
                  selected: {widget.theme.mode},
                  showSelectedIcon: false,
                  onSelectionChanged: (values) {
                    if (values.isNotEmpty) {
                      unawaited(widget.theme.setMode(values.first));
                    }
                  },
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        Card(
          elevation: 0,
          child: Column(
            children: [
              ListTile(
                leading: const Icon(Icons.dns_outlined),
                title: const Text('服务器'),
                subtitle: Text(session.baseUrl),
                trailing: const Icon(Icons.lock_outline, size: 18),
              ),
              const Divider(height: 1),
              const ListTile(
                leading: Icon(Icons.info_outline),
                title: Text('版本'),
                subtitle: Text('精简手机版 0.1.0'),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        Text(
          '当前版本覆盖核心任务闭环，并提供技能与知识库只读浏览；'
          '管理操作请在 Web 端完成。切换服务器请退出后在登录页修改地址。'
          '任务与结果不会占用手机存储，数据以服务端为准。',
          style: Theme.of(context).textTheme.bodySmall
              ?.copyWith(color: scheme.onSurfaceVariant, height: 1.6),
        ),
        const SizedBox(height: 20),
        OutlinedButton.icon(
          onPressed: _loggingOut ? null : _logout,
          icon: _loggingOut
              ? const SizedBox(
                  width: 16,
                  height: 16,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : const Icon(Icons.logout),
          label: const Text('退出登录'),
        ),
      ],
    );
  }
}
