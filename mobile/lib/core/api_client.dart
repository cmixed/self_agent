import 'dart:async';
import 'dart:convert';

import 'package:dio/dio.dart';

import 'models.dart';
import 'sse_parser.dart';

class ApiException implements Exception {
  const ApiException({
    required this.status,
    required this.detail,
    this.errorType,
    this.taskId,
  });

  final int status;
  final String detail;
  final String? errorType;
  final String? taskId;

  @override
  String toString() => detail;
}

/// 把异常转成可以展示给用户的一句话，不暴露 traceback / 内部地址。
String describeError(Object error) {
  if (error is ApiException) return error.detail;
  if (error is DioException) {
    if (error.type == DioExceptionType.cancel) return '请求已取消';
    return '网络连接异常，请稍后重试';
  }
  return '请求失败，请稍后重试';
}

class ApiClient {
  ApiClient({
    required this.baseUrl,
    required this.token,
    required this.onUnauthorized,
  }) : _dio = Dio(
         BaseOptions(
           connectTimeout: const Duration(seconds: 20),
           receiveTimeout: const Duration(seconds: 90),
           sendTimeout: const Duration(seconds: 60),
         ),
       );

  final String Function() baseUrl;
  final String Function() token;
  final void Function() onUnauthorized;
  final Dio _dio;

  String _url(String path) =>
      '${baseUrl()}${path.startsWith('/') ? path : '/$path'}';

  Map<String, dynamic> _headers() {
    final headers = <String, dynamic>{};
    final currentToken = token();
    if (currentToken.isNotEmpty) {
      headers['Authorization'] = 'Bearer $currentToken';
    }
    return headers;
  }

  Map<String, dynamic> _requireMap(dynamic data) {
    if (data is Map) return Map<String, dynamic>.from(data);
    throw const ApiException(
      status: 0,
      detail: '服务器返回了无法识别的内容',
      errorType: 'invalid_response',
    );
  }

  Future<dynamic> _send(
    String method,
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
  }) async {
    try {
      final response = await _dio.request<dynamic>(
        _url(path),
        data: data,
        queryParameters: queryParameters,
        options: Options(
          method: method,
          headers: _headers(),
          contentType: data == null ? null : Headers.jsonContentType,
        ),
      );
      final status = response.statusCode ?? 0;
      if (status >= 200 && status < 300) return response.data;
      throw _apiError(status, response.data);
    } on DioException catch (error) {
      throw _fromDioException(error);
    }
  }

  ApiException _apiError(int status, dynamic data) {
    Map<String, dynamic>? body;
    if (data is Map) {
      body = Map<String, dynamic>.from(data);
    } else if (data is String && data.isNotEmpty) {
      try {
        final decoded = jsonDecode(data);
        if (decoded is Map) body = Map<String, dynamic>.from(decoded);
      } catch (_) {
        // 非 JSON 错误页，按状态码给通用文案
      }
    }
    final detail =
        _nonEmpty(body?['detail']) ??
        _nonEmpty(body?['error']) ??
        '请求失败（HTTP $status）';
    if (status == 401 && token().isNotEmpty) {
      onUnauthorized();
    }
    return ApiException(
      status: status,
      detail: detail,
      errorType: _nonEmpty(body?['error_type']),
      taskId: _nonEmpty(body?['task_id']),
    );
  }

  String? _nonEmpty(dynamic value) {
    if (value is String && value.isNotEmpty) return value;
    return null;
  }

  ApiException _fromDioException(DioException error) {
    final response = error.response;
    if (response != null) {
      return _apiError(response.statusCode ?? 0, response.data);
    }
    switch (error.type) {
      case DioExceptionType.cancel:
        return const ApiException(
          status: 0,
          detail: '请求已取消',
          errorType: 'cancelled',
        );
      case DioExceptionType.connectionTimeout:
      case DioExceptionType.sendTimeout:
      case DioExceptionType.receiveTimeout:
        return const ApiException(
          status: 0,
          detail: '请求超时，请检查网络和服务器地址',
          errorType: 'timeout',
        );
      default:
        return const ApiException(
          status: 0,
          detail: '无法连接服务器，请检查地址与网络',
          errorType: 'network_error',
        );
    }
  }

  // ---------- 鉴权 ----------

  Future<AuthConfig> fetchAuthConfig() async {
    final data = await _send('GET', '/auth/config');
    return AuthConfig.fromJson(_requireMap(data));
  }

  Future<LoginResponse> login({
    required String account,
    required String password,
  }) async {
    final data = await _send(
      'POST',
      '/auth/login',
      data: {'account': account, 'password': password},
    );
    return LoginResponse.fromJson(_requireMap(data));
  }

  Future<LoginResponse> register({
    required String username,
    required String password,
    String? displayName,
    String? email,
  }) async {
    final data = await _send(
      'POST',
      '/auth/register',
      data: {
        'username': username,
        'password': password,
        if (displayName != null && displayName.isNotEmpty)
          'display_name': displayName,
        if (email != null && email.isNotEmpty) 'email': email,
      },
    );
    return LoginResponse.fromJson(_requireMap(data));
  }

  Future<Member> me() async {
    final data = await _send('GET', '/auth/me');
    return Member.fromJson(_requireMap(data));
  }

  Future<void> logout() async {
    await _send('POST', '/auth/logout');
  }

  // ---------- 知识库 / 文档 / 技能（手机端只读） ----------

  Future<List<KnowledgeBase>> listKnowledgeBases() async {
    final data = await _send('GET', '/kb');
    final raw = _requireMap(data)['items'];
    if (raw is! List) return const [];
    return raw
        .whereType<Map>()
        .map((item) => KnowledgeBase.fromJson(Map<String, dynamic>.from(item)))
        .toList();
  }

  Future<List<CategoryInfo>> listCategories() async {
    final data = await _send('GET', '/categories');
    final raw = _requireMap(data)['categories'];
    if (raw is! List) return const [];
    return raw
        .whereType<Map>()
        .map((item) => CategoryInfo.fromJson(Map<String, dynamic>.from(item)))
        .toList();
  }

  Future<List<DocumentInfo>> listDocuments({String? kbId}) async {
    final data = await _send(
      'GET',
      '/documents',
      queryParameters: kbId == null ? null : {'kb_id': kbId},
    );
    final raw = _requireMap(data)['documents'];
    if (raw is! List) return const [];
    return raw
        .whereType<Map>()
        .map((item) => DocumentInfo.fromJson(Map<String, dynamic>.from(item)))
        .toList();
  }

  Future<List<SkillInfo>> listSkills() async {
    final data = await _send('GET', '/skills');
    final raw = _requireMap(data)['skills'];
    if (raw is! List) return const [];
    return raw
        .whereType<Map>()
        .map((item) => SkillInfo.fromJson(Map<String, dynamic>.from(item)))
        .toList();
  }

  Future<List<SkillResourceInfo>> listSkillResources(String skillId) async {
    final data = await _send(
      'GET',
      '/skills/${Uri.encodeComponent(skillId)}/resources',
    );
    final raw = _requireMap(data)['resources'];
    if (raw is! List) return const [];
    return raw
        .whereType<Map>()
        .map(
          (item) => SkillResourceInfo.fromJson(Map<String, dynamic>.from(item)),
        )
        .toList();
  }

  // ---------- 任务 ----------

  Future<List<TaskSummary>> listTasks({int limit = 50}) async {
    final data = await _send(
      'GET',
      '/tasks',
      queryParameters: {'limit': limit},
    );
    final map = _requireMap(data);
    final raw = map['tasks'];
    if (raw is! List) return const [];
    return raw
        .whereType<Map>()
        .map((item) => TaskSummary.fromJson(Map<String, dynamic>.from(item)))
        .toList();
  }

  Future<TaskDetail> getTask(String taskId) async {
    final data = await _send('GET', '/tasks/${Uri.encodeComponent(taskId)}');
    return TaskDetail.fromJson(_requireMap(data));
  }

  Future<void> cancelTask(String taskId) async {
    await _send('POST', '/tasks/${Uri.encodeComponent(taskId)}/cancel');
  }

  Stream<TaskEvent> streamNewTask({
    required String query,
    required String depth,
    required String retrievalMode,
    required String outputMode,
    required CancelToken cancelToken,
  }) {
    return _streamEvents(
      '/tasks/stream',
      method: 'POST',
      data: {
        'query': query,
        'depth': depth,
        'use_skills': false,
        'retrieval_mode': retrievalMode,
        'output_mode': outputMode,
      },
      cancelToken: cancelToken,
    );
  }

  Stream<TaskEvent> streamObserve(
    String taskId, {
    required CancelToken cancelToken,
  }) {
    return _streamEvents(
      '/tasks/${Uri.encodeComponent(taskId)}/stream',
      method: 'GET',
      cancelToken: cancelToken,
    );
  }

  Stream<TaskEvent> streamResume(
    String taskId, {
    required CancelToken cancelToken,
  }) {
    return _streamEvents(
      '/tasks/${Uri.encodeComponent(taskId)}/resume',
      method: 'POST',
      cancelToken: cancelToken,
    );
  }

  Stream<TaskEvent> streamRerun(
    String taskId, {
    required CancelToken cancelToken,
  }) {
    return _streamEvents(
      '/tasks/${Uri.encodeComponent(taskId)}/rerun',
      method: 'POST',
      cancelToken: cancelToken,
    );
  }

  Stream<TaskEvent> _streamEvents(
    String path, {
    String method = 'GET',
    Object? data,
    required CancelToken cancelToken,
  }) async* {
    Response<ResponseBody> response;
    try {
      response = await _dio.request<ResponseBody>(
        _url(path),
        data: data,
        cancelToken: cancelToken,
        options: Options(
          method: method,
          responseType: ResponseType.stream,
          contentType: data == null ? null : Headers.jsonContentType,
          headers: {..._headers(), 'Accept': 'text/event-stream'},
          receiveTimeout: const Duration(hours: 3),
          validateStatus: (_) => true,
        ),
      );
    } on DioException catch (error) {
      throw _fromDioException(error);
    }

    final status = response.statusCode ?? 0;
    final body = response.data;
    if (body == null) {
      throw const ApiException(
        status: 500,
        detail: '服务器未返回事件流',
        errorType: 'no_stream',
      );
    }
    if (status < 200 || status >= 300) {
      final text = await utf8.decoder.bind(body.stream).join();
      throw _apiError(status, text);
    }

    final parser = SseParser();
    await for (final chunk in utf8.decoder.bind(body.stream)) {
      for (final frame in parser.feed(chunk)) {
        final event = _decodeFrame(frame.data);
        if (event != null) yield event;
      }
    }
    for (final frame in parser.flush()) {
      final event = _decodeFrame(frame.data);
      if (event != null) yield event;
    }
  }

  TaskEvent? _decodeFrame(String data) {
    if (data.isEmpty) return null;
    try {
      final decoded = jsonDecode(data);
      if (decoded is Map) {
        return TaskEvent.fromJson(Map<String, dynamic>.from(decoded));
      }
    } catch (_) {
      // 忽略无法解析的帧，不让单条坏数据终止整个进度流
    }
    return null;
  }
}
