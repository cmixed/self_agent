String _two(int value) => value.toString().padLeft(2, '0');

String formatDateTime(String? value) {
  if (value == null || value.isEmpty) return '';
  final time = DateTime.tryParse(value)?.toLocal();
  if (time == null) return value;
  final now = DateTime.now();
  if (time.year == now.year) {
    return '${_two(time.month)}-${_two(time.day)} '
        '${_two(time.hour)}:${_two(time.minute)}';
  }
  return '${time.year}-${_two(time.month)}-${_two(time.day)} '
      '${_two(time.hour)}:${_two(time.minute)}';
}

String formatClock(DateTime time) =>
    '${_two(time.hour)}:${_two(time.minute)}:${_two(time.second)}';

String taskStatusLabel(String status) {
  switch (status) {
    case 'idle':
      return '空闲';
    case 'connecting':
      return '连接中';
    case 'running':
      return '执行中';
    case 'completed':
      return '已完成';
    case 'failed':
      return '失败';
    case 'cancelled':
      return '已终止';
    default:
      return status;
  }
}
