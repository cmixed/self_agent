// ignore_for_file: deprecated_member_use

import 'dart:async';

import 'package:flutter/material.dart' as legacy;
import 'package:flutter/services.dart';
import 'package:flutter_markdown_plus/flutter_markdown_plus.dart';
import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/models.dart';
import '../state/task_runner.dart';
import '../theme.dart';
import '../utils/formatters.dart';
import '../widgets/status_chip.dart';

class TaskScreen extends StatefulWidget {
  const TaskScreen.newTask({
    super.key,
    required this.api,
    required this.request,
  }) : existingTaskId = null;

  const TaskScreen.existing({
    super.key,
    required this.api,
    required String taskId,
  }) : request = null,
       existingTaskId = taskId;

  final ApiClient api;
  final TaskRequest? request;
  final String? existingTaskId;

  @override
  State<TaskScreen> createState() => _TaskScreenState();
}

class _TaskScreenState extends State<TaskScreen> with WidgetsBindingObserver {
  late final TaskRunner _runner;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _runner = TaskRunner(widget.api);
    final request = widget.request;
    if (request != null) {
      _runner.startNew(request);
    } else {
      final taskId = widget.existingTaskId;
      if (taskId != null) unawaited(_runner.openExisting(taskId));
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed) return;
    final current = _runner.state;
    if (!current.terminal && current.taskId != null && !_runner.listening) {
      _runner.reconnect();
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _runner.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('任务')),
      body: AnimatedBuilder(
        animation: _runner,
        builder: (context, _) {
          if (_runner.loading) {
            return const Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  CircularProgressIndicator(),
                  SizedBox(height: 12),
                  Text('正在加载任务…'),
                ],
              ),
            );
          }
          return _buildBody(context);
        },
      ),
    );
  }

  Widget _buildBody(BuildContext context) {
    final state = _runner.state;
    final theme = Theme.of(context);
    final children = <Widget>[
      _StatusCard(state: state),
      if (_runner.actionError != null) ...[
        const SizedBox(height: 12),
        _NoticeBanner(
          icon: Icons.error_outline,
          text: _runner.actionError!,
          background: theme.colorScheme.errorContainer,
          foreground: theme.colorScheme.onErrorContainer,
        ),
      ],
      if (state.connectionError != null) ...[
        const SizedBox(height: 12),
        _NoticeBanner(
          icon: Icons.wifi_off,
          text: state.connectionError!,
          background: theme.colorScheme.errorContainer,
          foreground: theme.colorScheme.onErrorContainer,
          action: state.taskId != null && !state.terminal
              ? TextButton(
                  onPressed: _runner.reconnect,
                  child: const Text('重新连接'),
                )
              : null,
        ),
      ],
      if (state.phaseViews.isNotEmpty) ...[
        const SizedBox(height: 12),
        _PhaseCard(phases: state.phaseViews),
      ],
      if (state.streamingText.isNotEmpty) ...[
        const SizedBox(height: 12),
        _StreamingCard(
          chapter: state.streamingChapter,
          text: state.streamingText,
        ),
      ],
      if (state.errorMessage != null && state.status == 'failed') ...[
        const SizedBox(height: 12),
        _NoticeBanner(
          icon: Icons.error_outline,
          text: state.errorMessage!,
          background: theme.colorScheme.errorContainer,
          foreground: theme.colorScheme.onErrorContainer,
        ),
      ],
      if (state.hasResult) ...[
        const SizedBox(height: 12),
        _ResultCard(result: state.result!),
      ],
      if (state.taskId != null && (state.running || state.terminal)) ...[
        const SizedBox(height: 12),
        _buildActions(context, state),
      ],
      if (state.logs.isNotEmpty) ...[
        const SizedBox(height: 12),
        _LogCard(logs: state.logs),
      ],
      const SizedBox(height: 28),
    ];
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
      children: children,
    );
  }

  Widget _buildActions(BuildContext context, TaskRunState state) {
    final children = <Widget>[];
    if (state.running && state.taskId != null) {
      children.add(
        FilledButton.icon(
          onPressed: () => unawaited(_runner.cancelCurrent()),
          icon: const Icon(Icons.stop_circle_outlined),
          label: const Text('终止任务'),
        ),
      );
    } else if (state.terminal) {
      if (state.resumable) {
        children.add(
          FilledButton.tonalIcon(
            onPressed: _runner.resume,
            icon: const Icon(Icons.play_arrow),
            label: const Text('继续生成'),
          ),
        );
        if (children.isNotEmpty) children.add(const SizedBox(height: 8));
      }
      children.add(
        OutlinedButton.icon(
          onPressed: _runner.rerun,
          icon: const Icon(Icons.replay),
          label: const Text('重新生成'),
        ),
      );
    }
    if (children.isEmpty) return const SizedBox.shrink();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: children,
    );
  }
}

class _StatusCard extends StatelessWidget {
  const _StatusCard({required this.state});

  final TaskRunState state;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final showSpinner = state.running || state.status == 'connecting';
    return Card(
      elevation: 0,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                TaskStatusChip(status: state.status),
                const Spacer(),
                if (showSpinner)
                  const SizedBox(
                    width: 16,
                    height: 16,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  ),
              ],
            ),
            if (state.query.isNotEmpty) ...[
              const SizedBox(height: 12),
              Text(
                state.query,
                style: theme.textTheme.titleMedium?.copyWith(
                  fontWeight: FontWeight.w600,
                  height: 1.4,
                ),
              ),
            ],
            if (state.message.isNotEmpty) ...[
              const SizedBox(height: 8),
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(
                    Icons.bolt_outlined,
                    size: 16,
                    color: scheme.onSurfaceVariant,
                  ),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      state.message,
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: scheme.onSurfaceVariant,
                        height: 1.5,
                      ),
                    ),
                  ),
                ],
              ),
            ],
            if (state.taskId != null) ...[
              const SizedBox(height: 10),
              SelectableText(
                '任务 ID  ${state.taskId}',
                style: theme.textTheme.bodySmall?.copyWith(
                  color: scheme.onSurfaceVariant.withValues(alpha: 0.85),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _PhaseCard extends StatelessWidget {
  const _PhaseCard({required this.phases});

  final List<PhaseView> phases;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      elevation: 0,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
        child: Column(
          children: [
            for (final phase in phases)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 5),
                child: Row(
                  children: [
                    _phaseIcon(phase.status, scheme),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        phase.label,
                        style: TextStyle(
                          fontWeight: phase.status == PhaseStatus.process
                              ? FontWeight.w700
                              : FontWeight.w500,
                        ),
                      ),
                    ),
                    _phaseLabel(phase.status, scheme),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }

  Widget _phaseIcon(PhaseStatus status, ColorScheme scheme) {
    switch (status) {
      case PhaseStatus.process:
        return SizedBox(
          width: 18,
          height: 18,
          child: CircularProgressIndicator(
            strokeWidth: 2,
            color: scheme.primary,
          ),
        );
      case PhaseStatus.finish:
        return Icon(Icons.check_circle, size: 18, color: scheme.primary);
      case PhaseStatus.error:
        return Icon(Icons.error, size: 18, color: scheme.error);
      case PhaseStatus.wait:
        return Icon(
          Icons.radio_button_unchecked,
          size: 18,
          color: scheme.onSurfaceVariant,
        );
    }
  }

  Widget _phaseLabel(PhaseStatus status, ColorScheme scheme) {
    final text = switch (status) {
      PhaseStatus.process => '进行中',
      PhaseStatus.finish => '完成',
      PhaseStatus.error => '异常',
      PhaseStatus.wait => '等待',
    };
    final color = status == PhaseStatus.error
        ? scheme.error
        : scheme.onSurfaceVariant;
    return Text(text, style: TextStyle(fontSize: 11, color: color));
  }
}

class _StreamingCard extends StatelessWidget {
  const _StreamingCard({required this.chapter, required this.text});

  final int? chapter;
  final String text;

  @override
  Widget build(BuildContext context) {
    return Card(
      elevation: 0,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.edit_note, size: 18),
                const SizedBox(width: 8),
                Text(
                  chapter == null ? '正在生成正文' : '正在撰写第 $chapter 章',
                  style: Theme.of(context).textTheme.titleSmall
                      ?.copyWith(fontWeight: FontWeight.w600),
                ),
              ],
            ),
            const SizedBox(height: 10),
            SelectableText(
              text,
              style: Theme.of(context).textTheme.bodyMedium
                  ?.copyWith(height: 1.7),
            ),
          ],
        ),
      ),
    );
  }
}

class _ResultCard extends StatelessWidget {
  const _ResultCard({required this.result});

  final TaskResult result;

  Future<void> _copy(BuildContext context) async {
    await Clipboard.setData(ClipboardData(text: result.finalAnswer));
    if (!context.mounted) return;
    ScaffoldMessenger.of(context)
        .showSnackBar(const SnackBar(content: Text('正文已复制到剪贴板')));
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final validation = result.validation;
    final verbatim = result.verbatim;
    final usage = result.usage;
    return Card(
      elevation: 0,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.article_outlined, size: 20),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    '任务结果',
                    style: theme.textTheme.titleMedium?.copyWith(
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
                if (result.finalAnswer.isNotEmpty)
                  IconButton(
                    tooltip: '复制正文',
                    onPressed: () => unawaited(_copy(context)),
                    icon: const Icon(Icons.copy_outlined),
                  ),
              ],
            ),
            if (verbatim != null) ...[
              const SizedBox(height: 6),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: scheme.secondaryContainer,
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '知识库原文：${verbatim.filename.isEmpty ? (verbatim.title.isEmpty ? verbatim.documentId : verbatim.title) : verbatim.filename}',
                      style: TextStyle(
                        color: scheme.onSecondaryContainer,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    Text(
                      '${verbatim.chars} 字'
                      '${verbatim.reason.isEmpty ? '' : ' · ${verbatim.reason}'}',
                      style: TextStyle(
                        color: scheme.onSecondaryContainer,
                        fontSize: 12,
                      ),
                    ),
                  ],
                ),
              ),
            ],
            if (result.finalAnswer.isNotEmpty) ...[
              const SizedBox(height: 10),
              _buildMarkdown(context, result.finalAnswer),
            ] else ...[
              const SizedBox(height: 8),
              Text(
                '任务已完成，但没有返回正文。',
                style: TextStyle(color: scheme.onSurfaceVariant),
              ),
            ],
            if (result.sources.isNotEmpty) ...[
              const SizedBox(height: 18),
              Text(
                '参考来源（${result.sources.length}）',
                style: theme.textTheme.titleSmall?.copyWith(
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 6),
              for (final source in result.sources)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 3),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '[${source.index}]',
                        style: TextStyle(
                          color: scheme.primary,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          '${source.filename.isEmpty ? source.documentId : source.filename}'
                          '${source.page == null ? '' : ' · 第 ${source.page} 页'}',
                          style: theme.textTheme.bodySmall?.copyWith(
                            height: 1.5,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
            ],
            if (validation != null) ...[
              const SizedBox(height: 16),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: validation.passed
                      ? scheme.tertiaryContainer
                      : scheme.errorContainer,
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Icon(
                          validation.passed
                              ? Icons.verified_outlined
                              : Icons.warning_amber_outlined,
                          size: 18,
                          color: validation.passed
                              ? scheme.onTertiaryContainer
                              : scheme.onErrorContainer,
                        ),
                        const SizedBox(width: 6),
                        Text(
                          validation.passed ? '内容校验通过' : '内容校验有提示',
                          style: TextStyle(
                            fontWeight: FontWeight.w700,
                            color: validation.passed
                                ? scheme.onTertiaryContainer
                                : scheme.onErrorContainer,
                          ),
                        ),
                      ],
                    ),
                    for (final issue in validation.issues)
                      Padding(
                        padding: const EdgeInsets.only(top: 6),
                        child: Text(
                          '• $issue',
                          style: TextStyle(
                            color: validation.passed
                                ? scheme.onTertiaryContainer
                                : scheme.onErrorContainer,
                            height: 1.45,
                          ),
                        ),
                      ),
                  ],
                ),
              ),
            ],
            if (result.failedChapters.isNotEmpty) ...[
              const SizedBox(height: 12),
              Text(
                '未通过校验的章节：${result.failedChapters.join('、')}',
                style: TextStyle(color: scheme.error, fontSize: 12),
              ),
            ],
            if (usage != null) ...[
              const SizedBox(height: 12),
              Text(
                '模型调用 ${usage.calls} 次 · 共 ${usage.totalTokens} tokens',
                style: theme.textTheme.bodySmall?.copyWith(
                  color: scheme.onSurfaceVariant,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  /// flutter_markdown_plus 仍读取旧的 Flutter Material Theme；这里给它在
  /// material_ui 应用中补一个同明暗的旧 Theme，避免暗色模式下回退到浅色样式。
  Widget _buildMarkdown(BuildContext context, String data) {
    final brightness = Theme.of(context).brightness;
    final legacyTheme = legacy.ThemeData(
      brightness: brightness,
      colorScheme: legacy.ColorScheme.fromSeed(
        seedColor: brandSeed,
        brightness: brightness,
      ),
    );
    return legacy.Theme(
      data: legacyTheme,
      child: MarkdownBody(
        data: data,
        selectable: true,
        styleSheet: MarkdownStyleSheet.fromTheme(legacyTheme),
      ),
    );
  }
}

class _LogCard extends StatelessWidget {
  const _LogCard({required this.logs});

  final List<TaskLogEntry> logs;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      elevation: 0,
      clipBehavior: Clip.antiAlias,
      child: ExpansionTile(
        title: Text('执行日志（${logs.length}）'),
        subtitle: const Text('只展示结构化步骤，不包含模型隐藏推理'),
        children: [
          for (final entry in logs)
            ListTile(
              dense: true,
              visualDensity: VisualDensity.compact,
              leading: Text(
                formatClock(entry.at),
                style: TextStyle(
                  fontSize: 10,
                  color: scheme.onSurfaceVariant,
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
              title: Text(
                entry.message,
                style: TextStyle(
                  fontSize: 12,
                  height: 1.4,
                  color: entry.kind == 'error'
                      ? scheme.error
                      : entry.kind == 'warn'
                      ? scheme.tertiary
                      : scheme.onSurface,
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class _NoticeBanner extends StatelessWidget {
  const _NoticeBanner({
    required this.icon,
    required this.text,
    required this.background,
    required this.foreground,
    this.action,
  });

  final IconData icon;
  final String text;
  final Color background;
  final Color foreground;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: background,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 18, color: foreground),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              text,
              style: TextStyle(color: foreground, height: 1.45),
            ),
          ),
          ?action,
        ],
      ),
    );
  }
}
