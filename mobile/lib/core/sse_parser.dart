/// 服务端事件流（SSE）的增量帧解析。
///
/// 与 `frontend/src/client/sse.ts` 同语义：支持跨 chunk 拆分、CRLF / CR / LF、
/// 多行 `data:`、注释行与 `event:` 字段。后端固定输出 `data: <json>\n\n`。
class SseFrame {
  const SseFrame({required this.event, required this.data});

  /// `event:` 字段；后端未使用，保留给通用 SSE 端点。
  final String event;

  /// 多行 `data:` 以换行拼接后的载荷。
  final String data;
}

class SseParser {
  String _buffer = '';
  String _eventName = '';
  final List<String> _dataLines = [];

  /// 喂入一段文本，返回本次完整收到的帧（可能为空）。
  List<SseFrame> feed(String chunk) {
    if (chunk.isEmpty) return const [];
    _buffer += chunk;
    final frames = <SseFrame>[];
    var start = 0;
    for (var i = 0; i < _buffer.length; i += 1) {
      final char = _buffer[i];
      if (char == '\n') {
        _handleLine(_buffer.substring(start, i), frames);
        start = i + 1;
      } else if (char == '\r') {
        // 缓冲区末尾的单独 CR 可能是被拆开的 CRLF，留给下一块判断
        if (i == _buffer.length - 1) break;
        _handleLine(_buffer.substring(start, i), frames);
        if (_buffer[i + 1] == '\n') i += 1;
        start = i + 1;
      }
    }
    _buffer = _buffer.substring(start);
    return frames;
  }

  /// 流结束时调用：处理没有换行结尾的最后一帧。
  List<SseFrame> flush() {
    final frames = <SseFrame>[];
    if (_buffer.isNotEmpty) {
      final line = _buffer.endsWith('\r')
          ? _buffer.substring(0, _buffer.length - 1)
          : _buffer;
      _buffer = '';
      _handleLine(line, frames);
    }
    _dispatch(frames);
    return frames;
  }

  void _handleLine(String line, List<SseFrame> frames) {
    if (line.isEmpty) {
      _dispatch(frames);
      return;
    }
    if (line.startsWith(':')) return;
    final colon = line.indexOf(':');
    final field = colon == -1 ? line : line.substring(0, colon);
    var value = colon == -1 ? '' : line.substring(colon + 1);
    // SSE 规范：字段值开头的单个空格不属于值
    if (value.startsWith(' ')) value = value.substring(1);
    if (field == 'event') {
      _eventName = value;
    } else if (field == 'data') {
      _dataLines.add(value);
    }
  }

  void _dispatch(List<SseFrame> frames) {
    if (_dataLines.isNotEmpty) {
      frames.add(SseFrame(event: _eventName, data: _dataLines.join('\n')));
    }
    _eventName = '';
    _dataLines.clear();
  }
}
