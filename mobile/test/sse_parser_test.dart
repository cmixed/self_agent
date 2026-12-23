import 'package:flutter_test/flutter_test.dart';
import 'package:team_kb_mobile/core/sse_parser.dart';

void main() {
  test('解析 data 帧', () {
    final parser = SseParser();
    final frames = parser.feed('data: {"event":"task_started"}\n\n');
    expect(frames, hasLength(1));
    expect(frames.first.event, '');
    expect(frames.first.data, '{"event":"task_started"}');
  });

  test('跨 chunk 拆分的数据与多帧一次到达都能拼回', () {
    final parser = SseParser();
    expect(parser.feed('data: {"event":"writer_'), isEmpty);
    final first = parser.feed('token"}\n\ndata: {"event":"task_completed"}\n');
    expect(first, hasLength(1));
    expect(first.first.data, '{"event":"writer_token"}');
    final second = parser.feed('\n');
    expect(second, hasLength(1));
    expect(second.first.data, '{"event":"task_completed"}');
  });

  test('支持 CRLF 与单独的 CR 行尾，且 CRLF 被拆开不会多出空行', () {
    final parser = SseParser();
    expect(parser.feed('data: a\r'), isEmpty);
    final a = parser.feed('\n\r\n');
    expect(a, hasLength(1));
    expect(a.first.data, 'a');
    expect(parser.feed('data: b\r\n\r'), isEmpty);
    final b = parser.feed('\n');
    expect(b, hasLength(1));
    expect(b.first.data, 'b');
  });

  test('多行 data 以换行连接，注释行与 event 字段按规范处理', () {
    final parser = SseParser();
    final frames = parser.feed(
      ': keep-alive\nevent: progress\ndata: line-1\ndata: line-2\n\n',
    );
    expect(frames, hasLength(1));
    expect(frames.first.event, 'progress');
    expect(frames.first.data, 'line-1\nline-2');
  });

  test('流结束时 flush 最后一帧', () {
    final parser = SseParser();
    expect(parser.feed('data: {"event":"task_failed"}'), isEmpty);
    final frames = parser.flush();
    expect(frames, hasLength(1));
    expect(frames.first.data, '{"event":"task_failed"}');
    expect(parser.flush(), isEmpty);
  });
}
