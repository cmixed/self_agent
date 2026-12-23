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

class DocumentCaps {
  const DocumentCaps({
    required this.search,
    required this.list,
    required this.read,
    required this.write,
  });

  final bool search;
  final bool list;
  final bool read;
  final bool write;

  factory DocumentCaps.fromJson(Map<String, dynamic> json) {
    return DocumentCaps(
      search: _bool(json['search']),
      list: _bool(json['list']),
      read: _bool(json['read']),
      write: _bool(json['write']),
    );
  }
}

class KnowledgeBase {
  const KnowledgeBase({
    required this.kbId,
    required this.name,
    required this.description,
    required this.kind,
    required this.ownerId,
    required this.ownerName,
    required this.documentCount,
    required this.shareCount,
    required this.pendingCount,
    required this.myCaps,
    required this.myCapsLabel,
    required this.canManage,
  });

  final String kbId;
  final String name;
  final String description;
  final String kind;
  final String ownerId;
  final String ownerName;
  final int documentCount;
  final int shareCount;
  final int pendingCount;
  final DocumentCaps myCaps;
  final String myCapsLabel;
  final bool canManage;

  String get kindLabel => kind == 'personal' ? '个人知识库' : '团队知识库';

  factory KnowledgeBase.fromJson(Map<String, dynamic> json) {
    return KnowledgeBase(
      kbId: _str(json['kb_id']),
      name: _str(json['name']),
      description: _str(json['description']),
      kind: _str(json['kind'], 'team'),
      ownerId: _str(json['owner_id']),
      ownerName: _str(json['owner_name']),
      documentCount: _int(json['document_count']),
      shareCount: _int(json['share_count']),
      pendingCount: _int(json['pending_count']),
      myCaps: DocumentCaps.fromJson(_asMap(json['my_caps']) ?? const {}),
      myCapsLabel: _str(json['my_caps_label']),
      canManage: _bool(json['can_manage']),
    );
  }
}

class DocumentInfo {
  const DocumentInfo({
    required this.documentId,
    required this.filename,
    required this.title,
    required this.chunks,
    required this.categoryIds,
    required this.kbId,
    required this.canManage,
    required this.caps,
  });

  final String documentId;
  final String filename;
  final String title;
  final int chunks;
  final List<String> categoryIds;
  final String kbId;
  final bool? canManage;
  final DocumentCaps caps;

  String get capsLabel {
    if (caps.write) return '可写';
    if (caps.read) return '只读';
    return '不可见';
  }

  factory DocumentInfo.fromJson(Map<String, dynamic> json) {
    return DocumentInfo(
      documentId: _str(json['document_id']),
      filename: _str(json['filename']),
      title: _str(json['title']),
      chunks: _int(json['chunks']),
      categoryIds: _strList(json['category_ids']),
      kbId: _str(json['kb_id']),
      canManage: _optBool(json['can_manage']),
      caps: DocumentCaps.fromJson(_asMap(json['caps']) ?? const {}),
    );
  }
}

class CategoryInfo {
  const CategoryInfo({
    required this.categoryId,
    required this.name,
    required this.description,
    required this.documentCount,
  });

  final String categoryId;
  final String name;
  final String description;
  final int documentCount;

  factory CategoryInfo.fromJson(Map<String, dynamic> json) {
    return CategoryInfo(
      categoryId: _str(json['category_id']),
      name: _str(json['name']),
      description: _str(json['description']),
      documentCount: _int(json['document_count']),
    );
  }
}

class SkillInfo {
  const SkillInfo({
    required this.skillId,
    required this.name,
    required this.description,
    required this.content,
    required this.enabled,
    required this.builtin,
    required this.sourceFilename,
    required this.resourceCount,
    required this.scriptCount,
  });

  final String skillId;
  final String name;
  final String description;
  final String content;
  final bool enabled;
  final bool builtin;
  final String? sourceFilename;
  final int resourceCount;
  final int scriptCount;

  factory SkillInfo.fromJson(Map<String, dynamic> json) {
    return SkillInfo(
      skillId: _str(json['skill_id']),
      name: _str(json['name']),
      description: _str(json['description']),
      content: _str(json['content']),
      enabled: _bool(json['enabled']),
      builtin: _bool(json['builtin']),
      sourceFilename: _optStr(json['source_filename']),
      resourceCount: _int(json['resource_count']),
      scriptCount: _int(json['script_count']),
    );
  }
}

class SkillResourceInfo {
  const SkillResourceInfo({
    required this.resourceId,
    required this.skillId,
    required this.name,
    required this.content,
  });

  final String resourceId;
  final String skillId;
  final String name;
  final String content;

  factory SkillResourceInfo.fromJson(Map<String, dynamic> json) {
    return SkillResourceInfo(
      resourceId: _str(json['resource_id']),
      skillId: _str(json['skill_id']),
      name: _str(json['name']),
      content: _str(json['content']),
    );
  }
}
