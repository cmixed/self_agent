import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:team_kb_mobile/core/api_client.dart';
import 'package:team_kb_mobile/core/models.dart';
import 'package:team_kb_mobile/screens/knowledge_page.dart';
import 'package:team_kb_mobile/screens/skills_page.dart';
import 'package:team_kb_mobile/state/knowledge_controller.dart';
import 'package:team_kb_mobile/state/skills_controller.dart';
import 'package:team_kb_mobile/theme.dart';

const _caps = DocumentCaps(search: true, list: true, read: true, write: false);

const _base = KnowledgeBase(
  kbId: 'kb-1',
  name: '测试知识库',
  description: '用于验证只读知识库页面',
  kind: 'team',
  ownerId: 'u-1',
  ownerName: '测试成员',
  documentCount: 1,
  shareCount: 0,
  pendingCount: 0,
  myCaps: _caps,
  myCapsLabel: '只读',
  canManage: false,
);

const _document = DocumentInfo(
  documentId: 'doc-1',
  filename: '测试文档.md',
  title: '',
  chunks: 3,
  categoryIds: ['cat-1'],
  kbId: 'kb-1',
  canManage: false,
  caps: _caps,
);

const _category = CategoryInfo(
  categoryId: 'cat-1',
  name: '测试分类',
  description: '',
  documentCount: 1,
);

const _skill = SkillInfo(
  skillId: 'skill-1',
  name: '测试技能',
  description: '用于验证只读技能页面',
  content: '## 指令\n\n先读资料再回答。',
  enabled: true,
  builtin: false,
  sourceFilename: null,
  resourceCount: 0,
  scriptCount: 0,
);

class _FakeApi extends ApiClient {
  _FakeApi()
    : super(
        baseUrl: () => 'http://127.0.0.1:1/api',
        token: () => '',
        onUnauthorized: () {},
      );

  @override
  Future<List<DocumentInfo>> listDocuments({String? kbId}) async => const [
    _document,
  ];

  @override
  Future<List<CategoryInfo>> listCategories() async => const [_category];

  @override
  Future<List<SkillResourceInfo>> listSkillResources(String skillId) async =>
      const [];
}

void main() {
  testWidgets('知识库只读页可进入详情并展示文档', (tester) async {
    tester.view.physicalSize = const Size(412, 915);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final api = _FakeApi();
    final controller = KnowledgeController(api);
    controller.bases = const [_base];
    addTearDown(controller.dispose);

    await tester.pumpWidget(
      MaterialApp(
        theme: buildAppTheme(Brightness.light),
        home: Scaffold(
          body: KnowledgePage(controller: controller, api: api),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('测试知识库'), findsOneWidget);

    await tester.tap(find.text('测试知识库'));
    await tester.pumpAndSettle();
    expect(find.byType(KnowledgeDetailPage), findsOneWidget);
    expect(find.text('文档（1）'), findsOneWidget);
    expect(find.text('测试文档.md'), findsOneWidget);
    expect(find.text('测试分类'), findsOneWidget);
  });

  testWidgets('技能只读页可进入详情并展示指令正文', (tester) async {
    tester.view.physicalSize = const Size(412, 915);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final api = _FakeApi();
    final controller = SkillsController(api);
    controller.skills = const [_skill];
    addTearDown(controller.dispose);

    await tester.pumpWidget(
      MaterialApp(
        theme: buildAppTheme(Brightness.light),
        home: Scaffold(
          body: SkillsPage(controller: controller, api: api),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('测试技能'), findsOneWidget);

    await tester.tap(find.text('测试技能'));
    await tester.pumpAndSettle();
    expect(find.byType(SkillDetailPage), findsOneWidget);
    expect(find.text('指令正文'), findsOneWidget);
    expect(find.text('没有附件。'), findsOneWidget);
  });
}
