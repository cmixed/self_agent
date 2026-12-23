import 'package:flutter_test/flutter_test.dart';
import 'package:team_kb_mobile/core/models.dart';
import 'package:team_kb_mobile/state/task_runner.dart';

TaskEvent event(String name, [Map<String, dynamic> extra = const {}]) {
  return TaskEvent.fromJson({
    'task_id': 'task-1',
    'event': name,
    'status': 'running',
    'message': name,
    ...extra,
  });
}

void main() {
  test('章节流式文本在 writer_completed 后清空，终态用 result 覆盖', () {
    final state = TaskRunState()
      ..resetForNew(
        query: '写一篇文章',
        depth: 'longform',
        outputMode: 'generate',
        retrievalMode: 'all',
      );
    expect(state.status, 'connecting');

    state.applyEvent(event('task_started'));
    state.applyEvent(event('writer_started', {'step': 'chapter_1'}));
    state.applyEvent(
      event('writer_token', {'step': 'chapter_1', 'text': '你好'}),
    );
    state.applyEvent(
      event('writer_token', {'step': 'chapter_1', 'text': '世界'}),
    );
    expect(state.streamingText, '你好世界');
    expect(state.streamingChapter, 1);
    state.applyEvent(event('writer_completed', {'step': 'chapter_1'}));
    expect(state.streamingText, isEmpty);
    expect(state.streamingChapter, isNull);

    state.applyEvent(
      event('task_completed', {
        'result': {
          'task_id': 'task-1',
          'status': 'completed',
          'final_answer': '# 标题\n\n正文',
          'outline': ['标题'],
          'sources': [
            {
              'index': 1,
              'document_id': 'doc-1',
              'filename': 'paper.pdf',
              'page': 3,
              'chunk_id': 'chunk-1',
            },
          ],
          'validation': {
            'passed': false,
            'issues': ['第 2 章缺少引用'],
            'suggested_action': 'retry_writer',
            'target': 'document',
          },
          'failed_chapters': ['chapter_2'],
          'retry_count': 2,
        },
      }),
    );

    expect(state.status, 'completed');
    expect(state.terminal, isTrue);
    expect(state.hasResult, isTrue);
    expect(state.result?.finalAnswer, contains('正文'));
    expect(state.sources, hasLength(1));
    expect(state.sources.first.filename, 'paper.pdf');
    expect(state.validation?.passed, isFalse);
    expect(state.validation?.issues, ['第 2 章缺少引用']);
    expect(state.result?.failedChapters, ['chapter_2']);
    expect(state.phases['writer'], PhaseStatus.finish);
  });

  test('task_failed 标记终态并把进行中的阶段标为异常', () {
    final state = TaskRunState()
      ..resetForNew(
        query: '任务',
        depth: 'auto',
        outputMode: 'generate',
        retrievalMode: 'all',
      );
    state.applyEvent(event('task_started'));
    state.applyEvent(event('planner_started'));
    state.applyEvent(
      event('task_failed', {'message': '额度不足', 'status': 'failed'}),
    );
    expect(state.status, 'failed');
    expect(state.terminal, isTrue);
    expect(state.errorMessage, '额度不足');
    expect(state.phases['planner'], PhaseStatus.error);
  });

  test('task_resumed 回到运行态并恢复大纲与来源', () {
    final state = TaskRunState()
      ..status = 'failed'
      ..terminal = true;
    state.applyEvent(
      event('task_resumed', {
        'outline': ['标题 1', '标题 2'],
        'sources': [
          {
            'index': 1,
            'document_id': 'doc-1',
            'filename': 'paper.pdf',
            'chunk_id': 'chunk-1',
          },
        ],
        'chapters_written': 1,
      }),
    );
    expect(state.status, 'running');
    expect(state.terminal, isFalse);
    expect(state.outline, ['标题 1', '标题 2']);
    expect(state.sources, hasLength(1));
  });

  test('以已有任务详情打开时，终态结果可直接展示', () {
    final state = TaskRunState();
    final detail = TaskDetail.fromJson({
      'task_id': 'task-2',
      'query': '历史任务',
      'status': 'completed',
      'created_at': '2026-12-23T08:00:00+00:00',
      'running': false,
      'resumable': false,
      'final_answer': '历史正文',
      'sources': const [],
      'outline': const [],
      'failed_chapters': const [],
      'retry_count': 0,
    });
    state.applyDetail(detail);
    expect(state.taskId, 'task-2');
    expect(state.status, 'completed');
    expect(state.terminal, isTrue);
    expect(state.hasResult, isTrue);
    expect(state.result?.finalAnswer, '历史正文');
  });
}
