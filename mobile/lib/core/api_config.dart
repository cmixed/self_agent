/// 客户端运行配置：服务器地址只在这里规范化，其它模块不各自拼 `/api`。
const String defaultApiBase = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'http://10.0.2.2:8000/api',
);

const String apiBasePrefsKey = 'api_base_url';

/// 规范化用户输入的服务器地址，结果以 `/api` 结尾。
///
/// 例如 `192.168.1.8:8000` → `http://192.168.1.8:8000/api`。
String normalizeBaseUrl(String input) {
  var value = input.trim();
  if (value.isEmpty) {
    throw const FormatException('服务器地址不能为空');
  }
  if (!value.startsWith('http://') && !value.startsWith('https://')) {
    value = 'http://$value';
  }
  final uri = Uri.tryParse(value);
  if (uri == null || !uri.hasAuthority || uri.host.isEmpty) {
    throw const FormatException('服务器地址格式不正确');
  }
  value = value.replaceAll(RegExp(r'/+$'), '');
  if (!value.endsWith('/api')) {
    value = '$value/api';
  }
  return value;
}
