import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// 手机端外观偏好：跟随系统 / 浅色 / 深色，只保存在本机。
class ThemeController extends ChangeNotifier {
  static const storageKey = 'mobile.theme_mode';

  ThemeMode _mode = ThemeMode.system;
  bool _initialized = false;
  bool _disposed = false;

  ThemeMode get mode => _mode;
  bool get initialized => _initialized;

  Future<void> init() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString(storageKey);
      _mode = switch (raw) {
        'light' => ThemeMode.light,
        'dark' => ThemeMode.dark,
        _ => ThemeMode.system,
      };
    } catch (_) {
      // 读取失败保持跟随系统
    }
    _initialized = true;
    _notify();
  }

  Future<void> setMode(ThemeMode mode) async {
    if (_mode == mode) return;
    _mode = mode;
    _notify();
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(storageKey, switch (mode) {
        ThemeMode.light => 'light',
        ThemeMode.dark => 'dark',
        ThemeMode.system => 'system',
      });
    } catch (_) {
      // 写盘失败时本次会话仍然生效
    }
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
