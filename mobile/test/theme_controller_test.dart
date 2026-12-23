import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:team_kb_mobile/state/theme_controller.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('读取并持久化主题模式', () async {
    SharedPreferences.setMockInitialValues({
      ThemeController.storageKey: 'dark',
    });
    final controller = ThemeController();
    await controller.init();
    expect(controller.mode, ThemeMode.dark);

    await controller.setMode(ThemeMode.light);
    expect(controller.mode, ThemeMode.light);
    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getString(ThemeController.storageKey), 'light');

    await controller.setMode(ThemeMode.system);
    expect(controller.mode, ThemeMode.system);
    expect(prefs.getString(ThemeController.storageKey), 'system');
    controller.dispose();
  });
}
