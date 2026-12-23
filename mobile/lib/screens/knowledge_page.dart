import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/models.dart';
import '../state/knowledge_controller.dart';
import '../widgets/info_chip.dart';
import '../widgets/read_only_notice.dart';
import '../widgets/state_views.dart';

class KnowledgePage extends StatelessWidget {
  const KnowledgePage({super.key, required this.controller, required this.api});

  final KnowledgeController controller;
  final ApiClient api;

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: controller,
      builder: (context, _) {
        if (controller.bases.isEmpty) {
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
                  icon: Icons.folder_outlined,
                  title: '还没有可访问的知识库',
                  message: '请先到 Web 端创建知识库并上传文档。',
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
              const ReadOnlyNotice(),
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
                    '知识库（${controller.bases.length}）',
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
              for (final base in controller.bases) ...[
                _KnowledgeBaseCard(
                  base: base,
                  onTap: base.myCaps.read || base.myCaps.list
                      ? () => Navigator.of(context).push(
                          MaterialPageRoute<void>(
                            builder: (_) =>
                                KnowledgeDetailPage(api: api, base: base),
                          ),
                        )
                      : null,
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

class _KnowledgeBaseCard extends StatelessWidget {
  const _KnowledgeBaseCard({required this.base, required this.onTap});

  final KnowledgeBase base;
  final VoidCallback? onTap;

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
                      base.name,
                      style: Theme.of(context).textTheme.titleSmall
                          ?.copyWith(fontWeight: FontWeight.w700),
                    ),
                  ),
                  Icon(
                    onTap == null ? Icons.lock_outline : Icons.chevron_right,
                    color: scheme.onSurfaceVariant,
                    size: onTap == null ? 18 : 20,
                  ),
                ],
              ),
              if (base.description.isNotEmpty) ...[
                const SizedBox(height: 6),
                Text(
                  base.description,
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
                    icon: base.kind == 'personal'
                        ? Icons.person_outline
                        : Icons.groups_outlined,
                    label: base.kindLabel,
                  ),
                  InfoChip(
                    icon: Icons.description_outlined,
                    label: '${base.documentCount} 篇',
                  ),
                  if (base.ownerName.isNotEmpty)
                    InfoChip(
                      icon: Icons.person_pin_outlined,
                      label: base.ownerName,
                    ),
                  if (base.shareCount > 0)
                    InfoChip(
                      icon: Icons.share_outlined,
                      label: '共享 ${base.shareCount}',
                    ),
                  if (base.pendingCount > 0)
                    InfoChip(
                      icon: Icons.pending_actions_outlined,
                      label: '待审批 ${base.pendingCount}',
                    ),
                  if (base.myCapsLabel.isNotEmpty)
                    InfoChip(
                      icon: Icons.visibility_outlined,
                      label: base.myCapsLabel,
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

class KnowledgeDetailPage extends StatefulWidget {
  const KnowledgeDetailPage({super.key, required this.api, required this.base});

  final ApiClient api;
  final KnowledgeBase base;

  @override
  State<KnowledgeDetailPage> createState() => _KnowledgeDetailPageState();
}

class _KnowledgeDetailPageState extends State<KnowledgeDetailPage> {
  List<DocumentInfo> _documents = [];
  Map<String, String> _categoryNames = {};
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
      final documents = await widget.api.listDocuments(kbId: widget.base.kbId);
      Map<String, String> names = {};
      try {
        final categories = await widget.api.listCategories();
        names = {
          for (final category in categories) category.categoryId: category.name,
        };
      } catch (_) {
        // 分类只是附加信息；取不到不影响文档列表
      }
      if (!mounted) return;
      setState(() {
        _documents = documents;
        _categoryNames = names;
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
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.base.name),
        actions: [
          IconButton(
            tooltip: '刷新',
            onPressed: _loading ? null : () => unawaited(_load()),
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: _buildBody(context, scheme),
    );
  }

  Widget _buildBody(BuildContext context, ColorScheme scheme) {
    if (_loading && _documents.isEmpty) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_error != null && _documents.isEmpty) {
      return Center(
        child: ErrorView(message: _error!, onRetry: () => unawaited(_load())),
      );
    }
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
        children: [
          if (_loading) const LinearProgressIndicator(minHeight: 2),
          const ReadOnlyNotice(),
          if (_error != null) ...[
            const SizedBox(height: 10),
            InlineError(message: _error!, onRetry: () => unawaited(_load())),
          ],
          const SizedBox(height: 12),
          _DetailHeader(base: widget.base),
          const SizedBox(height: 16),
          Text(
            '文档（${_documents.length}）',
            style: Theme.of(context).textTheme.titleSmall
                ?.copyWith(fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 8),
          if (_documents.isEmpty)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 32),
              child: Text(
                '这个知识库还没有文档。上传与管理请在 Web 端操作。',
                textAlign: TextAlign.center,
                style: TextStyle(color: scheme.onSurfaceVariant, height: 1.5),
              ),
            )
          else
            for (final document in _documents) ...[
              _DocumentCard(document: document, categoryNames: _categoryNames),
              const SizedBox(height: 10),
            ],
        ],
      ),
    );
  }
}

class _DetailHeader extends StatelessWidget {
  const _DetailHeader({required this.base});

  final KnowledgeBase base;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      elevation: 0,
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              base.name,
              style: Theme.of(context).textTheme.titleMedium
                  ?.copyWith(fontWeight: FontWeight.w700),
            ),
            if (base.description.isNotEmpty) ...[
              const SizedBox(height: 6),
              Text(
                base.description,
                style: TextStyle(color: scheme.onSurfaceVariant, height: 1.5),
              ),
            ],
            const SizedBox(height: 10),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                InfoChip(
                  icon: base.kind == 'personal'
                      ? Icons.person_outline
                      : Icons.groups_outlined,
                  label: base.kindLabel,
                ),
                if (base.ownerName.isNotEmpty)
                  InfoChip(
                    icon: Icons.person_pin_outlined,
                    label: base.ownerName,
                  ),
                InfoChip(
                  icon: Icons.description_outlined,
                  label: '${base.documentCount} 篇文档',
                ),
                if (base.shareCount > 0)
                  InfoChip(
                    icon: Icons.share_outlined,
                    label: '共享 ${base.shareCount}',
                  ),
                if (base.pendingCount > 0)
                  InfoChip(
                    icon: Icons.pending_actions_outlined,
                    label: '待审批 ${base.pendingCount}',
                  ),
                if (base.myCapsLabel.isNotEmpty)
                  InfoChip(
                    icon: Icons.visibility_outlined,
                    label: base.myCapsLabel,
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _DocumentCard extends StatelessWidget {
  const _DocumentCard({required this.document, required this.categoryNames});

  final DocumentInfo document;
  final Map<String, String> categoryNames;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final categories = [
      for (final id in document.categoryIds) categoryNames[id] ?? id,
    ];
    final title = document.title.trim();
    return Card(
      elevation: 0,
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(
                  Icons.insert_drive_file_outlined,
                  size: 18,
                  color: scheme.onSurfaceVariant,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    document.filename.isEmpty
                        ? (title.isEmpty ? document.documentId : title)
                        : document.filename,
                    style: Theme.of(context).textTheme.titleSmall
                        ?.copyWith(fontWeight: FontWeight.w600),
                  ),
                ),
              ],
            ),
            if (title.isNotEmpty && title != document.filename) ...[
              const SizedBox(height: 4),
              Text(
                title,
                style: Theme.of(context).textTheme.bodySmall
                    ?.copyWith(color: scheme.onSurfaceVariant, height: 1.45),
              ),
            ],
            const SizedBox(height: 9),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                InfoChip(
                  icon: Icons.view_module_outlined,
                  label: '${document.chunks} 块',
                ),
                InfoChip(
                  icon: Icons.visibility_outlined,
                  label: document.capsLabel,
                ),
                for (final category in categories)
                  InfoChip(icon: Icons.label_outline, label: category),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
