import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:team_kb_mobile/theme.dart';
import 'package:team_kb_mobile/widgets/markdown_view.dart';

void main() {
  testWidgets('任务结果 Markdown 在 material_ui 主题下可渲染', (tester) async {
    tester.view.physicalSize = const Size(412, 915);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    const sample = '''
# 任务结果

> ⚠️ 本章未通过校验的提示。

正文含 **加粗**、引用 [1] 与列表：

- 第一条
- 第二条

## 小节

更多正文。
''';

    for (final brightness in [Brightness.light, Brightness.dark]) {
      await tester.pumpWidget(
        MaterialApp(
          theme: buildAppTheme(brightness),
          home: const Scaffold(
            body: SingleChildScrollView(
              padding: EdgeInsets.all(16),
              child: AppMarkdown(data: sample),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(find.byType(AppMarkdown), findsOneWidget);
    }
  });
}
