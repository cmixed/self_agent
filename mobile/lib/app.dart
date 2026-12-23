import 'package:material_ui/material_ui.dart';

import 'screens/home_screen.dart';
import 'screens/login_screen.dart';
import 'state/session_controller.dart';
import 'state/theme_controller.dart';
import 'theme.dart';

class TeamKbApp extends StatefulWidget {
  const TeamKbApp({super.key});

  @override
  State<TeamKbApp> createState() => _TeamKbAppState();
}

class _TeamKbAppState extends State<TeamKbApp> {
  final SessionController _session = SessionController();
  final ThemeController _themeController = ThemeController();
  final GlobalKey<NavigatorState> _navigatorKey = GlobalKey<NavigatorState>();
  bool _wasSignedIn = false;

  @override
  void initState() {
    super.initState();
    _session.addListener(_onSessionChanged);
    _session.init();
    _themeController.init();
  }

  void _onSessionChanged() {
    final signedIn = _session.signedIn;
    if (_wasSignedIn && !signedIn) {
      // 令牌失效 / 退出时，把仍在栈上的任务页一起清掉，回到登录页
      _navigatorKey.currentState?.popUntil((route) => route.isFirst);
    }
    _wasSignedIn = signedIn;
  }

  @override
  void dispose() {
    _session.removeListener(_onSessionChanged);
    _session.dispose();
    _themeController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _themeController,
      builder: (context, _) => MaterialApp(
        title: '团队知识库助手',
        debugShowCheckedModeBanner: false,
        navigatorKey: _navigatorKey,
        theme: buildAppTheme(Brightness.light),
        darkTheme: buildAppTheme(Brightness.dark),
        themeMode: _themeController.mode,
        locale: const Locale('zh', 'CN'),
        supportedLocales: const [Locale('zh', 'CN'), Locale('en')],
        localizationsDelegates: GlobalMaterialLocalizations.delegates,
        home: AnimatedBuilder(
          animation: _session,
          builder: (context, _) => _buildHome(),
        ),
      ),
    );
  }

  Widget _buildHome() {
    if (!_session.initialized || !_themeController.initialized) {
      return const _SplashScreen();
    }
    if (!_session.signedIn) return LoginScreen(session: _session);
    return HomeScreen(session: _session, theme: _themeController);
  }
}

class _SplashScreen extends StatelessWidget {
  const _SplashScreen();

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Image.asset(
              'assets/brand/app-icon.png',
              width: 72,
              height: 72,
              semanticLabel: '团队知识库助手',
            ),
            const SizedBox(height: 18),
            Text(
              '团队知识库助手',
              style: Theme.of(context).textTheme.titleLarge
                  ?.copyWith(fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 24),
            const SizedBox(
              width: 22,
              height: 22,
              child: CircularProgressIndicator(strokeWidth: 2.4),
            ),
          ],
        ),
      ),
    );
  }
}
