import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../core/api_client.dart';
import '../core/api_config.dart';
import '../core/models.dart';

/// 登录态、服务器地址与当前成员。令牌只进安全存储，不落普通偏好。
class SessionController extends ChangeNotifier {
  SessionController() {
    api = ApiClient(
      baseUrl: () => _baseUrl,
      token: () => _token ?? '',
      onUnauthorized: _handleUnauthorized,
    );
  }

  static const _tokenKey = 'kb_agent.auth.token';

  final FlutterSecureStorage _secure = const FlutterSecureStorage();

  late final ApiClient api;

  String _baseUrl = defaultApiBase;
  String? _token;
  Member? _user;
  AuthConfig _authConfig = const AuthConfig(
    registrationEnabled: true,
    emailCodeEnabled: false,
    minPasswordLength: 8,
  );
  bool _initialized = false;
  bool _busy = false;
  bool _disposed = false;
  String? _error;
  String? _notice;

  bool get initialized => _initialized;
  bool get busy => _busy;
  bool get signedIn => _token != null;
  String get baseUrl => _baseUrl;
  Member? get user => _user;
  AuthConfig get authConfig => _authConfig;
  String? get error => _error;
  String? get notice => _notice;

  Future<void> init() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final savedBase = prefs.getString(apiBasePrefsKey);
      if (savedBase != null && savedBase.isNotEmpty) {
        _baseUrl = normalizeBaseUrl(savedBase);
      }
      final token = await _secure.read(key: _tokenKey);
      if (token != null && token.isNotEmpty) _token = token;
    } catch (_) {
      _token = null;
    }

    if (_token != null) {
      try {
        _user = await api.me();
      } on ApiException catch (error) {
        if (error.status == 401) {
          await _clearToken();
        } else {
          _notice = error.detail;
        }
      } catch (_) {
        _notice = '无法连接服务器，请检查服务器地址与网络';
      }
    }
    _initialized = true;
    _notify();
  }

  Future<void> loadAuthConfig() async {
    try {
      _authConfig = await api.fetchAuthConfig();
      _notify();
    } catch (_) {
      // 配置拉取失败不阻塞登录；服务端仍会逐个端点校验
    }
  }

  Future<void> setBaseUrl(String input) async {
    final normalized = normalizeBaseUrl(input);
    if (normalized == _baseUrl) return;
    _baseUrl = normalized;
    // 切换服务器时清掉旧会话，避免把旧令牌发到新地址
    if (_token != null) await _clearToken(notify: false);
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(apiBasePrefsKey, normalized);
    } catch (_) {
      // 内存里的地址仍然生效，下次启动会回退到默认值
    }
    _error = null;
    _notice = null;
    _notify();
  }

  Future<bool> login({
    required String account,
    required String password,
  }) async {
    _busy = true;
    _error = null;
    _notice = null;
    _notify();
    try {
      final response = await api.login(account: account, password: password);
      await _applyLogin(response);
      return true;
    } on ApiException catch (error) {
      _error = error.detail;
      return false;
    } catch (error) {
      _error = describeError(error);
      return false;
    } finally {
      _busy = false;
      _notify();
    }
  }

  Future<bool> register({
    required String username,
    required String password,
    String? displayName,
    String? email,
  }) async {
    _busy = true;
    _error = null;
    _notice = null;
    _notify();
    try {
      final response = await api.register(
        username: username,
        password: password,
        displayName: displayName,
        email: email,
      );
      await _applyLogin(response);
      return true;
    } on ApiException catch (error) {
      _error = error.detail;
      return false;
    } catch (error) {
      _error = describeError(error);
      return false;
    } finally {
      _busy = false;
      _notify();
    }
  }

  Future<void> _applyLogin(LoginResponse response) async {
    _token = response.token;
    _user = response.user;
    _error = null;
    _notice = null;
    try {
      await _secure.write(key: _tokenKey, value: response.token);
    } catch (_) {
      // 安全存储不可用时，本次会话仍在内存里有效
    }
    _notify();
  }

  Future<void> logout() async {
    try {
      if (_token != null) await api.logout();
    } catch (_) {
      // 退出失败也要清本地态
    }
    await _clearToken();
    _notice = null;
    _notify();
  }

  Future<void> _clearToken({bool notify = true}) async {
    _token = null;
    _user = null;
    try {
      await _secure.delete(key: _tokenKey);
    } catch (_) {
      // ignore
    }
    if (notify) _notify();
  }

  void _handleUnauthorized() {
    if (_token == null) return;
    _token = null;
    _user = null;
    _notice = '登录已过期，请重新登录';
    unawaited(
      _secure.delete(key: _tokenKey).catchError((_) {
        // 删除失败不影响内存态
      }),
    );
    _notify();
  }

  void clearMessages() {
    _error = null;
    _notice = null;
    _notify();
  }

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}
