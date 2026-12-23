import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../state/session_controller.dart';

enum _AuthMode { login, register }

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key, required this.session});

  final SessionController session;

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _formKey = GlobalKey<FormState>();
  final _serverController = TextEditingController();
  final _accountController = TextEditingController();
  final _usernameController = TextEditingController();
  final _displayNameController = TextEditingController();
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();

  _AuthMode _mode = _AuthMode.login;
  bool _obscure = true;

  @override
  void initState() {
    super.initState();
    _serverController.text = widget.session.baseUrl;
    unawaited(widget.session.loadAuthConfig());
  }

  @override
  void dispose() {
    _serverController.dispose();
    _accountController.dispose();
    _usernameController.dispose();
    _displayNameController.dispose();
    _emailController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!(_formKey.currentState?.validate() ?? false)) return;
    if (_mode == _AuthMode.register &&
        !widget.session.authConfig.registrationEnabled) {
      return;
    }
    FocusScope.of(context).unfocus();
    final session = widget.session;
    try {
      await session.setBaseUrl(_serverController.text);
    } on FormatException catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(error.message.toString())));
      return;
    }
    await session.loadAuthConfig();
    if (!mounted) return;

    if (_mode == _AuthMode.login) {
      await session.login(
        account: _accountController.text.trim(),
        password: _passwordController.text,
      );
      return;
    }
    await session.register(
      username: _usernameController.text.trim(),
      password: _passwordController.text,
      displayName: _displayNameController.text.trim(),
      email: _emailController.text.trim(),
    );
  }

  @override
  Widget build(BuildContext context) {
    final session = widget.session;
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(20, 28, 20, 32),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 460),
              child: Form(
                key: _formKey,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Center(
                      child: Image.asset(
                        'assets/brand/app-icon.png',
                        width: 72,
                        height: 72,
                        semanticLabel: '团队知识库助手',
                      ),
                    ),
                    const SizedBox(height: 14),
                    Text(
                      '团队知识库助手',
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.headlineSmall
                          ?.copyWith(fontWeight: FontWeight.w700),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      '精简手机版 · 手机上看任务进度与结果',
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.bodyMedium
                          ?.copyWith(color: scheme.onSurfaceVariant),
                    ),
                    const SizedBox(height: 24),
                    if (session.error != null)
                      _MessageBanner(
                        text: session.error!,
                        icon: Icons.error_outline,
                        background: scheme.errorContainer,
                        foreground: scheme.onErrorContainer,
                      ),
                    if (session.notice != null)
                      _MessageBanner(
                        text: session.notice!,
                        icon: Icons.info_outline,
                        background: scheme.secondaryContainer,
                        foreground: scheme.onSecondaryContainer,
                      ),
                    Card(
                      elevation: 0,
                      child: Padding(
                        padding: const EdgeInsets.all(18),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            SegmentedButton<_AuthMode>(
                              segments: const [
                                ButtonSegment(
                                  value: _AuthMode.login,
                                  label: Text('登录'),
                                  icon: Icon(Icons.login),
                                ),
                                ButtonSegment(
                                  value: _AuthMode.register,
                                  label: Text('注册'),
                                  icon: Icon(Icons.person_add_alt),
                                ),
                              ],
                              selected: {_mode},
                              onSelectionChanged: (value) {
                                setState(() => _mode = value.first);
                                session.clearMessages();
                              },
                            ),
                            const SizedBox(height: 18),
                            TextFormField(
                              controller: _serverController,
                              keyboardType: TextInputType.url,
                              autocorrect: false,
                              textInputAction: TextInputAction.next,
                              decoration: const InputDecoration(
                                labelText: '服务器地址',
                                prefixIcon: Icon(Icons.dns_outlined),
                                helperText: '模拟器默认 10.0.2.2；真机填电脑局域网 IP',
                                helperMaxLines: 2,
                              ),
                              validator: (value) {
                                if (value == null || value.trim().isEmpty) {
                                  return '请填写服务器地址';
                                }
                                return null;
                              },
                            ),
                            const SizedBox(height: 16),
                            if (_mode == _AuthMode.login) ...[
                              TextFormField(
                                controller: _accountController,
                                textInputAction: TextInputAction.next,
                                autocorrect: false,
                                decoration: const InputDecoration(
                                  labelText: '账号',
                                  prefixIcon: Icon(Icons.person_outline),
                                  helperText: '用户名或邮箱',
                                ),
                                validator: (value) {
                                  if (value == null || value.trim().isEmpty) {
                                    return '请填写账号';
                                  }
                                  return null;
                                },
                              ),
                            ] else ...[
                              if (!session.authConfig.registrationEnabled)
                                _MessageBanner(
                                  text: '当前服务器未开放注册，请联系管理员',
                                  icon: Icons.lock_outline,
                                  background: scheme.tertiaryContainer,
                                  foreground: scheme.onTertiaryContainer,
                                ),
                              TextFormField(
                                controller: _usernameController,
                                textInputAction: TextInputAction.next,
                                autocorrect: false,
                                decoration: const InputDecoration(
                                  labelText: '用户名',
                                  prefixIcon: Icon(Icons.alternate_email),
                                  helperText: '不含空格，用于登录',
                                ),
                                validator: (value) {
                                  final text = value?.trim() ?? '';
                                  if (text.isEmpty) return '请填写用户名';
                                  if (text.contains(RegExp(r'\s'))) {
                                    return '用户名不能包含空格';
                                  }
                                  return null;
                                },
                              ),
                              const SizedBox(height: 16),
                              TextFormField(
                                controller: _displayNameController,
                                textInputAction: TextInputAction.next,
                                decoration: const InputDecoration(
                                  labelText: '显示名称（可选）',
                                  prefixIcon: Icon(Icons.badge_outlined),
                                ),
                              ),
                              const SizedBox(height: 16),
                              TextFormField(
                                controller: _emailController,
                                keyboardType: TextInputType.emailAddress,
                                textInputAction: TextInputAction.next,
                                autocorrect: false,
                                decoration: const InputDecoration(
                                  labelText: '邮箱（可选）',
                                  prefixIcon: Icon(Icons.mail_outline),
                                  helperText: '绑定邮箱后可使用验证码找回密码 / 登录',
                                ),
                                validator: (value) {
                                  final text = value?.trim() ?? '';
                                  if (text.isEmpty) return null;
                                  if (!RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
                                      .hasMatch(text)) {
                                    return '邮箱格式不正确';
                                  }
                                  return null;
                                },
                              ),
                            ],
                            const SizedBox(height: 16),
                            TextFormField(
                              controller: _passwordController,
                              obscureText: _obscure,
                              textInputAction: TextInputAction.done,
                              onFieldSubmitted: (_) => _submit(),
                              decoration: InputDecoration(
                                labelText: '密码',
                                prefixIcon: const Icon(Icons.lock_outline),
                                suffixIcon: IconButton(
                                  tooltip: _obscure ? '显示密码' : '隐藏密码',
                                  onPressed: () {
                                    setState(() => _obscure = !_obscure);
                                  },
                                  icon: Icon(
                                    _obscure
                                        ? Icons.visibility_outlined
                                        : Icons.visibility_off_outlined,
                                  ),
                                ),
                              ),
                              validator: (value) {
                                final text = value ?? '';
                                if (text.isEmpty) return '请填写密码';
                                if (_mode == _AuthMode.register &&
                                    text.length <
                                        session.authConfig.minPasswordLength) {
                                  return '密码至少 ${session.authConfig.minPasswordLength} 位';
                                }
                                return null;
                              },
                            ),
                            const SizedBox(height: 20),
                            FilledButton.icon(
                              onPressed:
                                  session.busy ||
                                      (_mode == _AuthMode.register &&
                                          !session
                                              .authConfig
                                              .registrationEnabled)
                                  ? null
                                  : _submit,
                              icon: session.busy
                                  ? const SizedBox(
                                      width: 18,
                                      height: 18,
                                      child: CircularProgressIndicator(
                                        strokeWidth: 2,
                                      ),
                                    )
                                  : Icon(
                                      _mode == _AuthMode.login
                                          ? Icons.login
                                          : Icons.person_add_alt,
                                    ),
                              label: Text(
                                _mode == _AuthMode.login ? '登录' : '注册并登录',
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 14),
                    Text(
                      '当前为精简手机端：支持登录、提交任务、任务进度、结果和历史。'
                      '知识库管理、团队管理等完整功能请使用 Web 端。',
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: scheme.onSurfaceVariant,
                        height: 1.5,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _MessageBanner extends StatelessWidget {
  const _MessageBanner({
    required this.text,
    required this.icon,
    required this.background,
    required this.foreground,
  });

  final String text;
  final IconData icon;
  final Color background;
  final Color foreground;

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: background,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 18, color: foreground),
          const SizedBox(width: 8),
          Expanded(
            child: Text(text, style: TextStyle(color: foreground)),
          ),
        ],
      ),
    );
  }
}
