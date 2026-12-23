import 'package:flutter_test/flutter_test.dart';
import 'package:team_kb_mobile/core/api_config.dart';

void main() {
  test('规范化服务器地址', () {
    expect(normalizeBaseUrl('192.168.1.8:8000'), 'http://192.168.1.8:8000/api');
    expect(
      normalizeBaseUrl(' https://kb.example.com/api/ '),
      'https://kb.example.com/api',
    );
    expect(
      normalizeBaseUrl('http://10.0.2.2:8000/api'),
      'http://10.0.2.2:8000/api',
    );
  });

  test('拒绝空地址与缺少 host 的地址', () {
    expect(() => normalizeBaseUrl('   '), throwsFormatException);
    expect(() => normalizeBaseUrl('http://'), throwsFormatException);
  });
}
