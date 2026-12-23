import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/models.dart';
import '../state/skills_controller.dart';
import '../widgets/info_chip.dart';
import '../widgets/read_only_notice.dart';
import '../widgets/state_views.dart';

class SkillsPage extends StatelessWidget {
  const SkillsPage({super.key, required this.controller, required this.api});

  final SkillsController controller;
  final ApiClient api;

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: controller,
      builder: (context, _) {
        if (controller.skills.isEmpty) {
          if (controller.loading) {
            return const Center(child: CircularProgressIndicator());
          }
          if (controller.error != null) {
            return Center(
              child: ErrorView(
                message: controller.error!,
                onRetry: () => unawaited(controller.refresh()),
              ),
            );
          }
          return RefreshIndicator(
            onRefresh: controller.refresh,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              children: const [
                SizedBox(height: 100),
                EmptyView(
                  icon: Icons.extension_outlined,
                  title: '还没有技能',
                  message: '请先到 Web 端创建或导入技能。',
                ),
              ],
            ),
          );
        }

        final scheme = Theme.of(context).colorScheme;
        return RefreshIndicator(
          onRefresh: controller.refresh,
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
            children: [
              if (controller.loading)
                const LinearProgressIndicator(minHeight: 2),
              const ReadOnlyNotice(
                text: '只读浏览：手机端暂不支持新建、编辑、导入或删除技能，管理请使用 Web 端。',
              ),
              if (controller.error != null) ...[
                const SizedBox(height: 10),
                InlineError(
                  message: controller.error!,
                  onRetry: () => unawaited(controller.refresh()),
                ),
              ],
              const SizedBox(height: 12),
              Row(
                children: [
                  Text(
                    '技能（${controller.skills.length}）',
                    style: Theme.of(context).textTheme.titleSmall
                        ?.copyWith(fontWeight: FontWeight.w700),
                  ),
                  const Spacer(),
                  if (!controller.loading)
                    Text(
                      '下拉刷新',
                      style: Theme.of(context).textTheme.bodySmall
                          ?.copyWith(color: scheme.onSurfaceVariant),
                    ),
                ],
              ),
              const SizedBox(height: 8),
              for (final skill in controller.skills) ...[
                _SkillCard(
                  skill: skill,
                  onTap: () => Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => SkillDetailPage(api: api, skill: skill),
                    ),
                  ),
                ),
                const SizedBox(height: 10),
              ],
            ],
          ),
        );
      },
    );
  }
}

class _SkillCard extends StatelessWidget {
  const _SkillCard({required this.skill, required this.onTap});

  final SkillInfo skill;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      elevation: 0,
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      skill.name,
                      style: Theme.of(context).textTheme.titleSmall
                          ?.copyWith(fontWeight: FontWeight.w700),
                    ),
                  ),
                  Icon(
                    Icons.chevron_right,
                    color: scheme.onSurfaceVariant,
                    size: 20,
                  ),
                ],
              ),
              if (skill.description.isNotEmpty) ...[
                const SizedBox(height: 6),
                Text(
                  skill.description,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.bodySmall
                      ?.copyWith(color: scheme.onSurfaceVariant, height: 1.5),
                ),
              ],
              const SizedBox(height: 10),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: [
                  InfoChip(
                    icon: skill.enabled
                        ? Icons.check_circle_outline
                        : Icons.pause_circle_outline,
                    label: skill.enabled ? '启用' : '停用',
                  ),
                  InfoChip(
                    icon: skill.builtin
                        ? Icons.verified_outlined
                        : Icons.edit_note_outlined,
                    label: skill.builtin ? '内置' : '自定义',
                  ),
                  if (skill.resourceCount > 0)
                    InfoChip(
                      icon: Icons.attach_file,
                      label: '附件 ${skill.resourceCount}',
                    ),
                  if (skill.scriptCount > 0)
                    InfoChip(
                      icon: Icons.code_outlined,
                      label: '含脚本 ${skill.scriptCount}',
                    ),
                  if (skill.sourceFilename != null &&
                      skill.sourceFilename!.isNotEmpty)
                    InfoChip(
                      icon: Icons.article_outlined,
                      label: skill.sourceFilename!,
                    ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class SkillDetailPage extends StatefulWidget {
  const SkillDetailPage({super.key, required this.api, required this.skill});

  final ApiClient api;
  final SkillInfo skill;

  @override
  State<SkillDetailPage> createState() => _SkillDetailPageState();
}

class _SkillDetailPageState extends State<SkillDetailPage> {
  List<SkillResourceInfo> _resources = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    unawaited(_load());
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final resources = await widget.api.listSkillResources(
        widget.skill.skillId,
      );
      if (!mounted) return;
      setState(() {
        _resources = resources;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _error = describeError(error);
      });
    } finally {
      if (mounted) {
        setState(() {
          _loading = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final skill = widget.skill;
    final codeStyle = Theme.of(context).textTheme.bodySmall?.copyWith(
      fontFamily: 'monospace',
      fontSize: 12.5,
      height: 1.55,
      color: scheme.onSurface,
    );
    return Scaffold(
      appBar: AppBar(
        title: Text(skill.name),
        actions: [
          IconButton(
            tooltip: '刷新附件',
            onPressed: _loading ? null : () => unawaited(_load()),
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
          children: [
            if (_loading) const LinearProgressIndicator(minHeight: 2),
            const ReadOnlyNotice(text: '只读查看：这里仅展示技能说明与附件内容，编辑请使用 Web 端。'),
            const SizedBox(height: 12),
            Card(
              elevation: 0,
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      skill.name,
                      style: Theme.of(context).textTheme.titleMedium
                          ?.copyWith(fontWeight: FontWeight.w700),
                    ),
                    if (skill.description.isNotEmpty) ...[
                      const SizedBox(height: 6),
                      Text(
                        skill.description,
                        style: TextStyle(
                          color: scheme.onSurfaceVariant,
                          height: 1.5,
                        ),
                      ),
                    ],
                    const SizedBox(height: 10),
                    Wrap(
                      spacing: 6,
                      runSpacing: 6,
                      children: [
                        InfoChip(
                          icon: skill.enabled
                              ? Icons.check_circle_outline
                              : Icons.pause_circle_outline,
                          label: skill.enabled ? '启用' : '停用',
                        ),
                        InfoChip(
                          icon: skill.builtin
                              ? Icons.verified_outlined
                              : Icons.edit_note_outlined,
                          label: skill.builtin ? '内置' : '自定义',
                        ),
                        InfoChip(
                          icon: Icons.attach_file,
                          label: '附件 ${skill.resourceCount}',
                        ),
                        if (skill.scriptCount > 0)
                          InfoChip(
                            icon: Icons.code_outlined,
                            label: '含脚本 ${skill.scriptCount}',
                          ),
                        if (skill.sourceFilename != null &&
                            skill.sourceFilename!.isNotEmpty)
                          InfoChip(
                            icon: Icons.article_outlined,
                            label: '来源 ${skill.sourceFilename}',
                          ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 16),
            Text(
              '指令正文',
              style: Theme.of(context).textTheme.titleSmall
                  ?.copyWith(fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 8),
            Card(
              elevation: 0,
              child: Container(
                width: double.infinity,
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: scheme.surfaceContainerHighest,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: SelectableText(
                  skill.content.isEmpty ? '（无正文）' : skill.content,
                  style: codeStyle,
                ),
              ),
            ),
            const SizedBox(height: 16),
            Text(
              '附件（${skill.resourceCount}）',
              style: Theme.of(context).textTheme.titleSmall
                  ?.copyWith(fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 8),
            if (_loading)
              const Padding(
                padding: EdgeInsets.all(20),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (_error != null)
              InlineError(message: _error!, onRetry: () => unawaited(_load()))
            else if (_resources.isEmpty)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 18),
                child: Text(
                  '没有附件。',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: scheme.onSurfaceVariant),
                ),
              )
            else
              Card(
                elevation: 0,
                child: Column(
                  children: [
                    for (final resource in _resources)
                      ExpansionTile(
                        title: Row(
                          children: [
                            Icon(
                              Icons.attach_file,
                              size: 16,
                              color: scheme.onSurfaceVariant,
                            ),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                resource.name,
                                style: Theme.of(context).textTheme.bodyMedium,
                              ),
                            ),
                          ],
                        ),
                        childrenPadding: const EdgeInsets.fromLTRB(
                          14,
                          0,
                          14,
                          14,
                        ),
                        expandedCrossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Container(
                            width: double.infinity,
                            padding: const EdgeInsets.all(12),
                            decoration: BoxDecoration(
                              color: scheme.surfaceContainerHighest,
                              borderRadius: BorderRadius.circular(10),
                            ),
                            child: SelectableText(
                              resource.content,
                              style: codeStyle,
                            ),
                          ),
                        ],
                      ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}
