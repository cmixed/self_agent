// ignore_for_file: deprecated_member_use

import 'package:flutter/material.dart' as legacy;
import 'package:flutter_markdown_plus/flutter_markdown_plus.dart';
import 'package:material_ui/material_ui.dart';

import '../theme.dart';

/// 渲染任务结果 Markdown。
///
/// flutter_markdown_plus 仍读取旧 Material 的 `ThemeData`；Flutter 3.50 的
/// 旧 `ThemeData.textTheme` 默认没有字号，会让它的 `fromTheme` 触发断言、
/// 结果区变成空白 / 错误块。这里显式补齐正文与标题字号，再包一层旧 Theme。
class AppMarkdown extends StatelessWidget {
  const AppMarkdown({super.key, required this.data});

  final String data;

  @override
  Widget build(BuildContext context) {
    final markdownTheme = buildLegacyMarkdownTheme(
      Theme.of(context).brightness,
    );
    return legacy.Theme(
      data: markdownTheme,
      child: MarkdownBody(
        data: data,
        selectable: true,
        styleSheet: MarkdownStyleSheet.fromTheme(markdownTheme),
      ),
    );
  }
}

legacy.ThemeData buildLegacyMarkdownTheme(legacy.Brightness brightness) {
  final scheme = legacy.ColorScheme.fromSeed(
    seedColor: brandSeed,
    brightness: brightness,
  );
  final base = legacy.ThemeData(brightness: brightness, colorScheme: scheme);
  final text = base.textTheme;
  final markdownText = text.copyWith(
    headlineSmall: text.headlineSmall?.copyWith(
      fontSize: 24,
      height: 1.3,
      fontWeight: FontWeight.w600,
      color: scheme.onSurface,
    ),
    titleLarge: text.titleLarge?.copyWith(
      fontSize: 20,
      height: 1.3,
      fontWeight: FontWeight.w600,
      color: scheme.onSurface,
    ),
    titleMedium: text.titleMedium?.copyWith(
      fontSize: 16,
      height: 1.35,
      fontWeight: FontWeight.w600,
      color: scheme.onSurface,
    ),
    bodyLarge: text.bodyLarge?.copyWith(
      fontSize: 16,
      height: 1.75,
      color: scheme.onSurface,
    ),
    bodyMedium: text.bodyMedium?.copyWith(
      fontSize: 14,
      height: 1.75,
      color: scheme.onSurface,
    ),
    bodySmall: text.bodySmall?.copyWith(
      fontSize: 12,
      height: 1.5,
      color: scheme.onSurfaceVariant,
    ),
  );
  return base.copyWith(
    textTheme: markdownText,
    cardTheme: legacy.CardThemeData(color: scheme.surfaceContainerHighest),
  );
}
