import 'package:flutter/foundation.dart';

import '../core/api_client.dart';
import '../core/models.dart';

class HistoryController extends ChangeNotifier {
  HistoryController(this.api);

  final ApiClient api;

  List<TaskSummary> tasks = [];
  bool loading = false;
  String? error;
  bool _disposed = false;

  Future<void> refresh() async {
    if (_disposed) return;
    loading = true;
    error = null;
    _notify();
    try {
      tasks = await api.listTasks(limit: 50);
    } catch (err) {
      if (_disposed) return;
      error = describeError(err);
    } finally {
      loading = false;
      _notify();
    }
  }

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}
