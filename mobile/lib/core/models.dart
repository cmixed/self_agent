/// 与 `frontend/src/types/api.ts` 对齐的最小 DTO 集合。
///
/// 手机端只解析自己用到的字段；新增字段保持可选，缺省时给默认值。

library;

String _str(dynamic value, [String fallback = '']) =>
    value is String ? value : fallback;

String? _optStr(dynamic value) {
  if (value is String && value.isNotEmpty) return value;
  return null;
}

int _int(dynamic value, [int fallback = 0]) =>
    value is num ? value.toInt() : fallback;

int? _optInt(dynamic value) => value is num ? value.toInt() : null;

double? _optDouble(dynamic value) => value is num ? value.toDouble() : null;

bool _bool(dynamic value, [bool fallback = false]) =>
    value is bool ? value : fallback;

bool? _optBool(dynamic value) => value is bool ? value : null;

List<String> _strList(dynamic value) =>
    value is List ? value.whereType<String>().toList() : const [];

Map<String, dynamic>? _asMap(dynamic value) =>
    value is Map ? Map<String, dynamic>.from(value) : null;

List<Map<String, dynamic>> _mapList(dynamic value) {
  if (value is! List) return const [];
  return value
      .whereType<Map>()
      .map((item) => Map<String, dynamic>.from(item))
      .toList();
}

class Member {
  const Member({
    required this.userId,
    required this.username,
    required this.displayName,
    required this.email,
    required this.role,
    required this.status,
    required this.avatar,
  });

  final String userId;
  final String? username;
  final String displayName;
  final String? email;
  final String role;
  final String status;
  final String? avatar;

  factory Member.fromJson(Map<String, dynamic> json) {
    return Member(
      userId: _str(json['user_id']),
      username: _optStr(json['username']),
      displayName: _str(
        json['display_name'],
        _str(json['username'], _str(json['user_id'])),
      ),
      email: _optStr(json['email']),
      role: _str(json['role'], 'member'),
      status: _str(json['status'], 'active'),
      avatar: _optStr(json['avatar']),
    );
  }
}

class AuthConfig {
  const AuthConfig({
    required this.registrationEnabled,
    required this.emailCodeEnabled,
    required this.minPasswordLength,
  });

  final bool registrationEnabled;
  final bool emailCodeEnabled;
  final int minPasswordLength;

  factory AuthConfig.fromJson(Map<String, dynamic> json) {
    return AuthConfig(
      registrationEnabled: _bool(json['registration_enabled'], true),
      emailCodeEnabled: _bool(json['email_code_enabled'], false),
      minPasswordLength: _int(json['min_password_length'], 8),
    );
  }
}

class LoginResponse {
  const LoginResponse({
    required this.token,
    required this.user,
    required this.expiresAt,
  });

  final String token;
  final Member user;
  final String? expiresAt;

  factory LoginResponse.fromJson(Map<String, dynamic> json) {
    return LoginResponse(
      token: _str(json['token']),
      user: Member.fromJson(_asMap(json['user']) ?? const {}),
      expiresAt: _optStr(json['expires_at']),
    );
  }
}

class Source {
  const Source({
    required this.index,
    required this.documentId,
    required this.filename,
    required this.page,
    required this.chunkId,
    required this.score,
  });

  final int index;
  final String documentId;
  final String filename;
  final int? page;
  final String chunkId;
  final double? score;

  factory Source.fromJson(Map<String, dynamic> json) {
    return Source(
      index: _int(json['index']),
      documentId: _str(json['document_id']),
      filename: _str(json['filename']),
      page: _optInt(json['page']),
      chunkId: _str(json['chunk_id']),
      score: _optDouble(json['score']),
    );
  }
}

class Validation {
  const Validation({
    required this.passed,
    required this.issues,
    required this.suggestedAction,
    required this.target,
  });

  final bool passed;
  final List<String> issues;
  final String suggestedAction;
  final String target;

  factory Validation.fromJson(Map<String, dynamic> json) {
    return Validation(
      passed: _bool(json['passed']),
      issues: _strList(json['issues']),
      suggestedAction: _str(json['suggested_action']),
      target: _str(json['target'], 'document'),
    );
  }
}

class VerbatimInfo {
  const VerbatimInfo({
    required this.documentId,
    required this.filename,
    required this.title,
    required this.chars,
    required this.selection,
    required this.reason,
  });

  final String documentId;
  final String filename;
  final String title;
  final int chars;
  final String selection;
  final String reason;

  factory VerbatimInfo.fromJson(Map<String, dynamic> json) {
    return VerbatimInfo(
      documentId: _str(json['document_id']),
      filename: _str(json['filename']),
      title: _str(json['title']),
      chars: _int(json['chars']),
      selection: _str(json['selection']),
      reason: _str(json['reason']),
    );
  }
}

class TokenUsage {
  const TokenUsage({
    required this.calls,
    required this.promptTokens,
    required this.completionTokens,
    required this.totalTokens,
    required this.cacheReported,
  });

  final int calls;
  final int promptTokens;
  final int completionTokens;
  final int totalTokens;
  final bool cacheReported;

  factory TokenUsage.fromJson(Map<String, dynamic> json) {
    return TokenUsage(
      calls: _int(json['calls']),
      promptTokens: _int(json['prompt_tokens']),
      completionTokens: _int(json['completion_tokens']),
      totalTokens: _int(json['total_tokens']),
      cacheReported: _bool(json['cache_reported']),
    );
  }
}

class TaskResult {
  const TaskResult({
    required this.taskId,
    required this.status,
    required this.mode,
    required this.outputMode,
    required this.finalAnswer,
    required this.outline,
    required this.sources,
    required this.validation,
    required this.failedChapters,
    required this.retryCount,
    required this.verbatim,
    required this.usage,
  });

  final String taskId;
  final String status;
  final String? mode;
  final String? outputMode;
  final String finalAnswer;
  final List<String> outline;
  final List<Source> sources;
  final Validation? validation;
  final List<String> failedChapters;
  final int retryCount;
  final VerbatimInfo? verbatim;
  final TokenUsage? usage;

  factory TaskResult.fromJson(Map<String, dynamic> json) {
    final validation = _asMap(json['validation']);
    final verbatim = _asMap(json['verbatim']);
    final usage = _asMap(json['usage']);
    return TaskResult(
      taskId: _str(json['task_id']),
      status: _str(json['status']),
      mode: _optStr(json['mode']),
      outputMode: _optStr(json['output_mode']),
      finalAnswer: _str(json['final_answer']),
      outline: _strList(json['outline']),
      sources: _mapList(json['sources']).map(Source.fromJson).toList(),
      validation: validation == null ? null : Validation.fromJson(validation),
      failedChapters: _strList(json['failed_chapters']),
      retryCount: _int(json['retry_count']),
      verbatim: verbatim == null ? null : VerbatimInfo.fromJson(verbatim),
      usage: usage == null ? null : TokenUsage.fromJson(usage),
    );
  }
}

class TaskSummary {
  const TaskSummary({
    required this.taskId,
    required this.query,
    required this.status,
    required this.mode,
    required this.outputMode,
    required this.createdAt,
    required this.finishedAt,
    required this.errorType,
    required this.retryCount,
    required this.failedChapters,
    required this.stage,
    required this.message,
  });

  final String taskId;
  final String query;
  final String status;
  final String? mode;
  final String? outputMode;
  final String? createdAt;
  final String? finishedAt;
  final String? errorType;
  final int retryCount;
  final List<String> failedChapters;
  final String? stage;
  final String? message;

  bool get isRunning => status == 'running';

  factory TaskSummary.fromJson(Map<String, dynamic> json) {
    return TaskSummary(
      taskId: _str(json['task_id']),
      query: _str(json['query']),
      status: _str(json['status']),
      mode: _optStr(json['mode']),
      outputMode: _optStr(json['output_mode']),
      createdAt: _optStr(json['created_at']),
      finishedAt: _optStr(json['finished_at']),
      errorType: _optStr(json['error_type']),
      retryCount: _int(json['retry_count']),
      failedChapters: _strList(json['failed_chapters']),
      stage: _optStr(json['stage']),
      message: _optStr(json['message']),
    );
  }
}

class TaskDetail {
  const TaskDetail({
    required this.taskId,
    required this.query,
    required this.status,
    required this.createdAt,
    required this.finishedAt,
    required this.errorType,
    required this.running,
    required this.resumable,
    required this.result,
  });

  final String taskId;
  final String query;
  final String status;
  final String? createdAt;
  final String? finishedAt;
  final String? errorType;
  final bool running;
  final bool resumable;
  final TaskResult result;

  factory TaskDetail.fromJson(Map<String, dynamic> json) {
    return TaskDetail(
      taskId: _str(json['task_id']),
      query: _str(json['query']),
      status: _str(json['status']),
      createdAt: _optStr(json['created_at']),
      finishedAt: _optStr(json['finished_at']),
      errorType: _optStr(json['error_type']),
      running: _bool(json['running']),
      resumable: _bool(json['resumable']),
      result: TaskResult.fromJson(json),
    );
  }
}

class TaskEvent {
  const TaskEvent({
    required this.taskId,
    required this.event,
    required this.message,
    required this.step,
    required this.text,
    required this.target,
    required this.suggestedAction,
    required this.passed,
    required this.issues,
    required this.outline,
    required this.sources,
    required this.retrievedCount,
    required this.result,
    required this.mode,
    required this.outputMode,
    required this.retrievalMode,
    required this.errorType,
    required this.documentId,
    required this.filename,
    required this.title,
    required this.chars,
    required this.selection,
    required this.reason,
  });

  final String taskId;
  final String event;
  final String message;
  final String? step;
  final String? text;
  final String? target;
  final String? suggestedAction;
  final bool? passed;
  final List<String> issues;
  final List<String> outline;
  final List<Source> sources;
  final int retrievedCount;
  final TaskResult? result;
  final String? mode;
  final String? outputMode;
  final String? retrievalMode;
  final String? errorType;
  final String? documentId;
  final String? filename;
  final String? title;
  final int? chars;
  final String? selection;
  final String? reason;

  factory TaskEvent.fromJson(Map<String, dynamic> json) {
    final result = _asMap(json['result']);
    return TaskEvent(
      taskId: _str(json['task_id']),
      event: _str(json['event'], 'unknown'),
      message: _str(json['message']),
      step: _optStr(json['step']),
      text: _optStr(json['text']),
      target: _optStr(json['target']),
      suggestedAction: _optStr(json['suggested_action']),
      passed: _optBool(json['passed']),
      issues: _strList(json['issues']),
      outline: _strList(json['outline']),
      sources: _mapList(json['sources']).map(Source.fromJson).toList(),
      retrievedCount: _int(json['retrieved_count']),
      result: result == null ? null : TaskResult.fromJson(result),
      mode: _optStr(json['mode']),
      outputMode: _optStr(json['output_mode']),
      retrievalMode: _optStr(json['retrieval_mode']),
      errorType: _optStr(json['error_type']),
      documentId: _optStr(json['document_id']),
      filename: _optStr(json['filename']),
      title: _optStr(json['title']),
      chars: _optInt(json['chars']),
      selection: _optStr(json['selection']),
      reason: _optStr(json['reason']),
    );
  }
}

class TaskRequest {
  const TaskRequest({
    required this.query,
    this.depth = 'auto',
    this.outputMode = 'generate',
    this.retrievalMode = 'all',
  });

  final String query;
  final String depth;
  final String outputMode;
  final String retrievalMode;
}
