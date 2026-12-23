import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';

import '../core/api_client.dart';
import '../core/models.dart';

enum PhaseStatus { wait, process, finish, error }

const Map<String, String> phaseLabels = {
  'answer': '回答',
  'planner': '规划',
  'researcher': '检索',
  'verbatim': '原文',
  'skills': '技能',
  'outline': '大纲',
  'writer': '撰写',
  'validator': '校验',
  'summarizer': '整合',
};

const List<String> phaseOrder = [
  'answer',
  'planner',
  'researcher',
  'verbatim',
  'skills',
  'outline',
  'writer',
  'validator',
  'summarizer',
];

class PhaseView {
  const PhaseView({
    required this.key,
    required this.label,
    required this.status,
  });

  final String key;
  final String label;
  final PhaseStatus status;
}

class TaskLogEntry {
  const TaskLogEntry({
    required this.message,
    required this.kind,
    required this.at,
    required this.event,
  });

  final String message;
  final String kind;
  final DateTime at;
  final String event;
}

int? _chapterNumber(String? step) {
  if (step == null) return null;
  final match = RegExp(r'^chapter_(\d+)$').firstMatch(step);
  return match == null ? null : int.tryParse(match.group(1)!);
}

final RegExp _nodeEvent = RegExp(
  r'^(answer|planner|researcher|skills|outline|writer|validator|summarizer)_(started|completed)$',
);

/// 把任务事件归并成可渲染的状态；不依赖网络和 Flutter，方便单测。
class TaskRunState {
  static const _maxLogs = 80;

  String? taskId;
  String query = '';
  String depth = 'auto';
  String outputMode = 'generate';
  String retrievalMode = 'all';
  String status = 'idle';
  String message = '';
  String? errorMessage;
  String? connectionError;
  bool terminal = false;
  bool resumable = false;
  String? mode;
  final Map<String, PhaseStatus> phases = {};
  final List<TaskLogEntry> logs = [];
  String streamingText = '';
  int? streamingChapter;
  List<String> outline = [];
  List<Source> sources = [];
  Validation? validation;
  TaskResult? result;
  int? retrievedCount;
  VerbatimInfo? verbatim;

  bool get running => status == 'connecting' || status == 'running';
  bool get hasResult =>
      result != null &&
      (result!.finalAnswer.isNotEmpty || result!.sources.isNotEmpty);

  List<PhaseView> get phaseViews => [
    for (final key in phaseOrder)
      if (phases.containsKey(key))
        PhaseView(
          key: key,
          label: phaseLabels[key] ?? key,
          status: phases[key]!,
        ),
  ];

  void reset() {
    taskId = null;
    query = '';
    depth = 'auto';
    outputMode = 'generate';
    retrievalMode = 'all';
    status = 'idle';
    message = '';
    errorMessage = null;
    connectionError = null;
    terminal = false;
    resumable = false;
    mode = null;
    phases.clear();
    logs.clear();
    streamingText = '';
    streamingChapter = null;
    outline = [];
    sources = [];
    validation = null;
    result = null;
    retrievedCount = null;
    verbatim = null;
  }

  void resetForNew({
    required String query,
    required String depth,
    required String outputMode,
    required String retrievalMode,
  }) {
    reset();
    this.query = query;
    this.depth = depth;
    this.outputMode = outputMode;
    this.retrievalMode = retrievalMode;
    status = 'connecting';
    message = '正在连接服务器…';
  }

  void addLog(String message, {String kind = 'info', String event = 'local'}) {
    final text = message.trim();
    if (text.isEmpty) return;
    logs.add(
      TaskLogEntry(message: text, kind: kind, at: DateTime.now(), event: event),
    );
    if (logs.length > _maxLogs) {
      logs.removeRange(0, logs.length - _maxLogs);
    }
  }

  void _markRunningPhases(PhaseStatus status) {
    for (final key in phases.keys.toList()) {
      if (phases[key] == PhaseStatus.process) phases[key] = status;
    }
  }

  void applyEvent(TaskEvent event) {
    if (event.taskId.isNotEmpty) taskId = event.taskId;
    final name = event.event;
    if (name == 'writer_token') {
      if (event.text != null && event.text!.isNotEmpty) {
        streamingText += event.text!;
        final chapter = _chapterNumber(event.step);
        if (chapter != null) streamingChapter = chapter;
      }
      return;
    }

    switch (name) {
      case 'task_started':
        status = 'running';
        terminal = false;
        errorMessage = null;
        connectionError = null;
        if (event.mode != null) mode = event.mode;
        if (event.outputMode != null) outputMode = event.outputMode!;
        if (event.retrievalMode != null) retrievalMode = event.retrievalMode!;
        message = event.message.isNotEmpty ? event.message : '任务已开始';
        addLog(message, event: name);
        return;
      case 'task_resumed':
        status = 'running';
        terminal = false;
        errorMessage = null;
        connectionError = null;
        if (event.mode != null) mode = event.mode;
        if (event.outline.isNotEmpty) {
          outline = List<String>.from(event.outline);
        }
        if (event.sources.isNotEmpty) {
          sources = List<Source>.from(event.sources);
          retrievedCount = event.retrievedCount;
        }
        message = event.message.isNotEmpty ? event.message : '已从断点继续';
        addLog(message, event: name);
        return;
      case 'task_completed':
        status = 'completed';
        terminal = true;
        errorMessage = null;
        connectionError = null;
        message = '任务完成';
        streamingText = '';
        streamingChapter = null;
        final completed = event.result;
        if (completed != null) {
          result = completed;
          sources = List<Source>.from(completed.sources);
          outline = List<String>.from(completed.outline);
          validation = completed.validation;
          if (completed.mode != null) mode = completed.mode;
          if (completed.outputMode != null) outputMode = completed.outputMode!;
        }
        _markRunningPhases(PhaseStatus.finish);
        addLog('任务完成', event: name);
        return;
      case 'task_failed':
        status = 'failed';
        terminal = true;
        streamingText = '';
        streamingChapter = null;
        message = event.message.isNotEmpty ? event.message : '任务失败';
        errorMessage = message;
        if (event.result != null) result = event.result;
        _markRunningPhases(PhaseStatus.error);
        addLog(message, kind: 'error', event: name);
        return;
      case 'task_cancelled':
        status = 'cancelled';
        terminal = true;
        streamingText = '';
        streamingChapter = null;
        message = event.message.isNotEmpty ? event.message : '任务已终止';
        if (event.result != null) result = event.result;
        _markRunningPhases(PhaseStatus.error);
        addLog(message, kind: 'warn', event: name);
        return;
      case 'retrying':
        if (event.message.isNotEmpty) {
          message = event.message;
          addLog(message, kind: 'warn', event: name);
        }
        phases['validator'] = PhaseStatus.wait;
        return;
      case 'verbatim_started':
        phases['verbatim'] = PhaseStatus.process;
        if (!terminal && event.message.isNotEmpty) message = event.message;
        addLog(event.message, event: name);
        return;
      case 'verbatim_selected':
        phases['verbatim'] = PhaseStatus.process;
        if (event.documentId != null || event.filename != null) {
          verbatim = VerbatimInfo(
            documentId: event.documentId ?? '',
            filename: event.filename ?? '',
            title: event.title ?? '',
            chars: event.chars ?? 0,
            selection: event.selection ?? '',
            reason: event.reason ?? '',
          );
        }
        if (!terminal && event.message.isNotEmpty) message = event.message;
        addLog(event.message, event: name);
        return;
      case 'verbatim_completed':
        phases['verbatim'] = PhaseStatus.finish;
        if (event.documentId != null || event.filename != null) {
          verbatim = VerbatimInfo(
            documentId: event.documentId ?? '',
            filename: event.filename ?? '',
            title: event.title ?? '',
            chars: event.chars ?? 0,
            selection: event.selection ?? '',
            reason: event.reason ?? '',
          );
        }
        if (!terminal && event.message.isNotEmpty) message = event.message;
        addLog(event.message, event: name);
        return;
      case 'memory_started':
      case 'memory_updated':
        addLog(event.message, event: name);
        return;
      case 'skill_started':
      case 'skill_completed':
        phases['skills'] = name == 'skill_started'
            ? PhaseStatus.process
            : PhaseStatus.finish;
        if (!terminal && event.message.isNotEmpty) message = event.message;
        addLog(event.message, event: name);
        return;
      default:
        final match = _nodeEvent.firstMatch(name);
        if (match != null) {
          final node = match.group(1)!;
          final phase = match.group(2)!;
          phases[node] = phase == 'started'
              ? PhaseStatus.process
              : PhaseStatus.finish;
          if (node == 'writer' && phase == 'started') {
            streamingText = '';
            streamingChapter = _chapterNumber(event.step);
          } else if (node == 'writer' && phase == 'completed') {
            streamingText = '';
            streamingChapter = null;
          }
          if (node == 'researcher' && phase == 'completed') {
            sources = List<Source>.from(event.sources);
            retrievedCount = event.retrievedCount;
          }
          if (node == 'outline' && phase == 'completed') {
            outline = List<String>.from(event.outline);
          }
          if (node == 'validator' && phase == 'completed') {
            validation = Validation(
              passed: event.passed ?? false,
              issues: List<String>.from(event.issues),
              suggestedAction: event.suggestedAction ?? '',
              target: event.target ?? 'document',
            );
          }
          if (!terminal && event.message.isNotEmpty) message = event.message;
          if (event.message.isNotEmpty) {
            addLog(
              event.message,
              kind: node == 'validator' && event.passed == false
                  ? 'warn'
                  : 'info',
              event: name,
            );
          }
          return;
        }
        if (!terminal && event.message.isNotEmpty) message = event.message;
        if (event.message.isNotEmpty) addLog(event.message, event: name);
    }
  }

  void applyDetail(TaskDetail detail) {
    taskId = detail.taskId;
    query = detail.query;
    final isRunning = detail.running || detail.status == 'running';
    status = isRunning ? 'running' : detail.status;
    terminal = !isRunning;
    resumable = detail.resumable;
    connectionError = null;
    final finished = detail.result;
    result = finished;
    outline = List<String>.from(finished.outline);
    sources = List<Source>.from(finished.sources);
    validation = finished.validation;
    verbatim = finished.verbatim;
    if (finished.mode != null) mode = finished.mode;
    if (finished.outputMode != null) outputMode = finished.outputMode!;
    if (isRunning) {
      errorMessage = null;
      message = '正在执行…';
    } else if (status == 'completed') {
      errorMessage = null;
      message = '任务完成';
    } else if (status == 'failed') {
      errorMessage = detail.errorType ?? '任务失败';
      message = errorMessage!;
    } else if (status == 'cancelled') {
      errorMessage = null;
      message = '任务已终止';
    }
    if (status == 'completed') {
      _markRunningPhases(PhaseStatus.finish);
    } else if (status == 'failed' || status == 'cancelled') {
      _markRunningPhases(PhaseStatus.error);
    }
  }
}

/// 驱动一次任务的新建 / 观察 / 续跑 / 重跑，并暴露可监听状态。
class TaskRunner extends ChangeNotifier {
  TaskRunner(this.api);

  final ApiClient api;
  final TaskRunState state = TaskRunState();

  StreamSubscription<TaskEvent>? _subscription;
  CancelToken? _cancelToken;
  int _generation = 0;
  bool _disposed = false;
  bool _loading = false;
  String? _actionError;

  bool get loading => _loading;
  bool get listening => _subscription != null;
  String? get actionError => _actionError;

  void clearActionError() {
    if (_actionError == null) return;
    _actionError = null;
    _notify();
  }

  void startNew(TaskRequest request) {
    _loading = false;
    _actionError = null;
    state.resetForNew(
      query: request.query,
      depth: request.depth,
      outputMode: request.outputMode,
      retrievalMode: request.retrievalMode,
    );
    _notify();
    _follow(
      (token) => api.streamNewTask(
        query: request.query,
        depth: request.depth,
        retrievalMode: request.retrievalMode,
        outputMode: request.outputMode,
        cancelToken: token,
      ),
    );
  }

  Future<void> openExisting(String taskId) async {
    _loading = true;
    _actionError = null;
    _stopFollowing();
    state.reset();
    state.taskId = taskId;
    state.status = 'connecting';
    state.message = '正在加载任务…';
    _notify();
    try {
      final detail = await api.getTask(taskId);
      if (_disposed) return;
      state.applyDetail(detail);
      _loading = false;
      _notify();
      if (detail.running) {
        _follow((token) => api.streamObserve(taskId, cancelToken: token));
      }
    } catch (error) {
      if (_disposed) return;
      _loading = false;
      state.status = 'failed';
      state.terminal = true;
      state.errorMessage = describeError(error);
      state.message = state.errorMessage!;
      _notify();
    }
  }

  void resume() {
    final taskId = state.taskId;
    if (taskId == null) return;
    _actionError = null;
    state.connectionError = null;
    state.addLog('继续生成', event: 'resume');
    _notify();
    _follow((token) => api.streamResume(taskId, cancelToken: token));
  }

  void rerun() {
    final taskId = state.taskId;
    if (taskId == null) return;
    final query = state.query;
    final depth = state.depth;
    final outputMode = state.outputMode;
    final retrievalMode = state.retrievalMode;
    state.resetForNew(
      query: query,
      depth: depth,
      outputMode: outputMode,
      retrievalMode: retrievalMode,
    );
    _actionError = null;
    _notify();
    _follow((token) => api.streamRerun(taskId, cancelToken: token));
  }

  Future<void> cancelCurrent() async {
    final taskId = state.taskId;
    if (taskId == null) return;
    _actionError = null;
    _notify();
    try {
      await api.cancelTask(taskId);
      state.addLog('已发送终止请求，等待任务收尾', kind: 'warn');
      _notify();
      if (!listening) await openExisting(taskId);
    } catch (error) {
      _actionError = describeError(error);
      _notify();
    }
  }

  void reconnect() {
    final taskId = state.taskId;
    if (taskId == null || state.terminal) return;
    state.connectionError = null;
    _actionError = null;
    _notify();
    _follow((token) => api.streamObserve(taskId, cancelToken: token));
  }

  void _follow(Stream<TaskEvent> Function(CancelToken) build) {
    _stopFollowing();
    final generation = ++_generation;
    final token = CancelToken();
    _cancelToken = token;
    state.connectionError = null;
    try {
      final subscription = build(token).listen(
        (event) {
          if (generation != _generation || _disposed) return;
          final wasTerminal = state.terminal;
          state.applyEvent(event);
          if (state.terminal && !wasTerminal) {
            unawaited(_refreshResumable(state.taskId ?? event.taskId));
          }
          _notify();
        },
        onError: (Object error, StackTrace stack) {
          if (generation != _generation || _disposed) return;
          if (token.isCancelled) return;
          _subscription = null;
          final message = describeError(error);
          if (state.taskId == null) {
            state.status = 'failed';
            state.terminal = true;
            state.errorMessage = message;
            state.message = message;
          } else {
            state.connectionError = message;
          }
          _notify();
        },
        onDone: () {
          if (generation != _generation || _disposed) return;
          _subscription = null;
          if (!state.terminal) {
            final message = '进度连接已断开，任务可能仍在后台运行';
            if (state.taskId == null) {
              state.status = 'failed';
              state.terminal = true;
              state.errorMessage = message;
              state.message = message;
            } else {
              state.connectionError ??= '$message，可点击重新连接';
            }
          }
          _notify();
        },
        cancelOnError: false,
      );
      _subscription = subscription;
    } catch (error) {
      _subscription = null;
      state.connectionError = describeError(error);
    }
    _notify();
  }

  Future<void> _refreshResumable(String taskId) async {
    if (taskId.isEmpty) return;
    try {
      final detail = await api.getTask(taskId);
      if (_disposed || state.taskId != taskId) return;
      state.resumable = detail.resumable;
      _notify();
    } catch (_) {
      // 终态结果已经在事件里，补查失败不改变任务结果
    }
  }

  void _stopFollowing() {
    _generation += 1;
    final subscription = _subscription;
    _subscription = null;
    if (subscription != null) unawaited(subscription.cancel());
    final token = _cancelToken;
    _cancelToken = null;
    if (token != null && !token.isCancelled) token.cancel();
  }

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    _stopFollowing();
    super.dispose();
  }
}
