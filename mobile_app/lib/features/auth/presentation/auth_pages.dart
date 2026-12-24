import 'package:flutter/material.dart';

import '../../../core/session/app_session.dart';
import '../../../core/storage/user_library.dart';
import '../../../core/theme/app_theme.dart';
import '../data/account_repository.dart';

final _emailPattern = RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$');

class _BrandMark extends StatelessWidget {
  const _BrandMark();

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Image.asset(
          'assets/images/herewego_logo.png',
          height: 62,
          fit: BoxFit.contain,
          semanticLabel: 'herewego logo',
        ),
      );
}

class _AuthCard extends StatelessWidget {
  const _AuthCard({required this.children});
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.all(20),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(20),
          boxShadow: const [
            BoxShadow(
              color: Color(0x14102A43),
              blurRadius: 24,
              offset: Offset(0, 8),
            ),
          ],
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: children,
        ),
      );
}

class _FieldLabel extends StatelessWidget {
  const _FieldLabel(this.text, {this.trailing});
  final String text;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(top: 14, bottom: 6),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(text,
                style: const TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 12,
                    color: AppTheme.navy)),
            if (trailing != null) trailing!,
          ],
        ),
      );
}

class LoginPage extends StatefulWidget {
  const LoginPage({super.key, this.accountRepository});

  final AccountRepository? accountRepository;

  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final _formKey = GlobalKey<FormState>();
  final _email = TextEditingController();
  final _password = TextEditingController();
  bool _hidden = true;
  bool _submitting = false;
  String? _error;

  @override
  void dispose() {
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_submitting || !_formKey.currentState!.validate()) return;
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      final repo = widget.accountRepository;
      if (repo != null) {
        final result = await repo.login(
          email: _email.text,
          password: _password.text,
        );
        await AccountTokenStore.write(result.token);
        await UserLibrary.instance.switchAccount(
          accountEmail: result.email,
          remote: repo,
          token: result.token,
        );
        await AppSession.instance.signIn(
          email: result.email,
          name: result.name,
        );
      } else {
        await UserLibrary.instance.switchAccount(accountEmail: _email.text);
        await AppSession.instance.signIn(email: _email.text);
      }
    } on AccountApiException catch (exc) {
      if (mounted) {
        setState(() => _error = exc.message);
      }
    } finally {
      if (mounted) {
        setState(() => _submitting = false);
      }
    }
  }

  Future<void> _continueAsGuest() async {
    if (_submitting) return;
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      final repo = widget.accountRepository;
      if (repo != null) {
        final guestKey = await AccountTokenStore.readGuestKey();
        final result = await repo.continueAsGuest(guestKey: guestKey);
        if (result.guestKey != null && result.guestKey!.isNotEmpty) {
          await AccountTokenStore.writeGuestKey(result.guestKey!);
        }
        await AccountTokenStore.write(result.token);
        await UserLibrary.instance.switchAccount(
          accountEmail: result.email,
          remote: repo,
          token: result.token,
        );
        await AppSession.instance.continueAsGuest(email: result.email);
      } else {
        await AccountTokenStore.clear();
        await UserLibrary.instance.switchAccount(accountEmail: 'guest@local');
        await AppSession.instance.continueAsGuest();
      }
    } on AccountApiException catch (exc) {
      if (mounted) {
        setState(() => _error = exc.message);
      }
    } finally {
      if (mounted) {
        setState(() => _submitting = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(20),
            child: Form(
              key: _formKey,
              child: _AuthCard(children: [
                const Center(child: _BrandMark()),
                const SizedBox(height: 16),
                Text('Welcome Back',
                    textAlign: TextAlign.center,
                    style: Theme.of(context).textTheme.headlineSmall),
                const SizedBox(height: 6),
                const Text(
                  'Enter your credentials to access your insights.',
                  textAlign: TextAlign.center,
                ),
                const _FieldLabel('Email Address'),
                TextFormField(
                  key: const Key('loginEmail'),
                  controller: _email,
                  keyboardType: TextInputType.emailAddress,
                  autofillHints: const [AutofillHints.email],
                  decoration: const InputDecoration(
                    hintText: 'user@domain.com',
                    prefixIcon: Icon(Icons.mail_outline),
                  ),
                  validator: (v) => _emailPattern.hasMatch((v ?? '').trim())
                      ? null
                      : 'Enter a valid email address.',
                ),
                _FieldLabel(
                  'Password',
                  trailing: GestureDetector(
                    onTap: () => ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(
                        content: Text(
                            'Password reset is not available in this prototype.'),
                      ),
                    ),
                    child: const Text('Forgot Password?',
                        style: TextStyle(
                            color: AppTheme.brandBlue,
                            fontSize: 12,
                            fontWeight: FontWeight.w600)),
                  ),
                ),
                TextFormField(
                  key: const Key('loginPassword'),
                  controller: _password,
                  obscureText: _hidden,
                  autofillHints: const [AutofillHints.password],
                  decoration: InputDecoration(
                    hintText: 'Password',
                    prefixIcon: const Icon(Icons.lock_outline),
                    suffixIcon: IconButton(
                      tooltip: _hidden ? 'Show password' : 'Hide password',
                      onPressed: () => setState(() => _hidden = !_hidden),
                      icon: Icon(_hidden
                          ? Icons.visibility_off_outlined
                          : Icons.visibility_outlined),
                    ),
                  ),
                  validator: (v) =>
                      (v == null || v.isEmpty) ? 'Enter your password.' : null,
                ),
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: const Color(0xFFFEE2E2),
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Text(
                      _error!,
                      style: const TextStyle(
                        color: Color(0xFF991B1B),
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ],
                const SizedBox(height: 20),
                FilledButton(
                  key: const Key('signInButton'),
                  style: FilledButton.styleFrom(backgroundColor: AppTheme.navy),
                  onPressed: _submitting ? null : _submit,
                  child: _submitting
                      ? const SizedBox(
                          width: 18,
                          height: 18,
                          child: CircularProgressIndicator(
                            strokeWidth: 2,
                            color: Colors.white,
                          ),
                        )
                      : const Text('Sign In'),
                ),
                const SizedBox(height: 12),
                TextButton(
                  onPressed: _submitting ? null : _continueAsGuest,
                  child: const Text('Continue as guest'),
                ),
                Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    const Text("Don't have an account? "),
                    GestureDetector(
                      onTap: () => Navigator.of(context).push(
                        MaterialPageRoute<void>(
                            builder: (_) => SignUpPage(
                                accountRepository: widget.accountRepository)),
                      ),
                      child: const Text('Sign Up',
                          style: TextStyle(
                              color: AppTheme.brandBlue,
                              fontWeight: FontWeight.w600)),
                    ),
                  ],
                ),
              ]),
            ),
          ),
        ),
      ),
    );
  }
}

class SignUpPage extends StatefulWidget {
  const SignUpPage({super.key, this.accountRepository});

  final AccountRepository? accountRepository;

  @override
  State<SignUpPage> createState() => _SignUpPageState();
}

class _SignUpPageState extends State<SignUpPage> {
  final _formKey = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _email = TextEditingController();
  final _password = TextEditingController();
  final _confirm = TextEditingController();
  bool _submitting = false;
  String? _error;

  @override
  void dispose() {
    _name.dispose();
    _email.dispose();
    _password.dispose();
    _confirm.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_submitting || !_formKey.currentState!.validate()) return;
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      final repo = widget.accountRepository;
      if (repo != null) {
        final result = await repo.signUp(
          name: _name.text,
          email: _email.text,
          password: _password.text,
        );
        await AccountTokenStore.write(result.token);
        await UserLibrary.instance.switchAccount(
          accountEmail: result.email,
          remote: repo,
          token: result.token,
        );
        await AppSession.instance.signIn(
          email: result.email,
          name: result.name,
        );
      } else {
        await UserLibrary.instance.switchAccount(accountEmail: _email.text);
        await AppSession.instance.signIn(
          email: _email.text,
          name: _name.text,
        );
      }
      if (mounted) Navigator.of(context).popUntil((r) => r.isFirst);
    } on AccountApiException catch (exc) {
      if (mounted) {
        setState(() => _error = exc.message);
      }
    } finally {
      if (mounted) {
        setState(() => _submitting = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(20),
            child: Form(
              key: _formKey,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Center(child: _BrandMark()),
                  const SizedBox(height: 16),
                  Text('Join Here We Go',
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.headlineSmall),
                  const SizedBox(height: 6),
                  const Text(
                    'Create an account to start exploring and comparing hotels.',
                    textAlign: TextAlign.center,
                  ),
                  const SizedBox(height: 16),
                  _AuthCard(children: [
                    const _FieldLabel('Full Name'),
                    TextFormField(
                      controller: _name,
                      textCapitalization: TextCapitalization.words,
                      decoration: const InputDecoration(
                        hintText: 'e.g. Alex Walker',
                        prefixIcon: Icon(Icons.person_outline),
                      ),
                      validator: (v) =>
                          (v ?? '').trim().isEmpty ? 'Enter your name.' : null,
                    ),
                    const _FieldLabel('Email Address'),
                    TextFormField(
                      controller: _email,
                      keyboardType: TextInputType.emailAddress,
                      decoration: const InputDecoration(
                        hintText: 'name@example.com',
                        prefixIcon: Icon(Icons.mail_outline),
                      ),
                      validator: (v) => _emailPattern.hasMatch((v ?? '').trim())
                          ? null
                          : 'Enter a valid email address.',
                    ),
                    const _FieldLabel('Password'),
                    TextFormField(
                      controller: _password,
                      obscureText: true,
                      decoration: const InputDecoration(
                        hintText: 'Min. 8 characters',
                        prefixIcon: Icon(Icons.lock_outline),
                      ),
                      validator: (v) => (v ?? '').length < 8
                          ? 'Use at least 8 characters.'
                          : null,
                    ),
                    const _FieldLabel('Confirm Password'),
                    TextFormField(
                      controller: _confirm,
                      obscureText: true,
                      decoration: const InputDecoration(
                        hintText: 'Repeat password',
                        prefixIcon: Icon(Icons.lock_reset),
                      ),
                      validator: (v) => v != _password.text
                          ? 'Passwords do not match.'
                          : null,
                    ),
                    if (_error != null) ...[
                      const SizedBox(height: 12),
                      Container(
                        padding: const EdgeInsets.all(10),
                        decoration: BoxDecoration(
                          color: const Color(0xFFFEE2E2),
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: Text(
                          _error!,
                          style: const TextStyle(
                            color: Color(0xFF991B1B),
                            fontSize: 13,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                    ],
                    const SizedBox(height: 20),
                    FilledButton(
                      onPressed: _submitting ? null : _submit,
                      child: _submitting
                          ? const SizedBox(
                              width: 18,
                              height: 18,
                              child: CircularProgressIndicator(
                                strokeWidth: 2,
                                color: Colors.white,
                              ),
                            )
                          : const Text('Create Account'),
                    ),
                  ]),
                  const SizedBox(height: 16),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      const Text('Already have an account? '),
                      GestureDetector(
                        onTap: () => Navigator.of(context).pop(),
                        child: const Text('Log In',
                            style: TextStyle(
                                color: AppTheme.brandBlue,
                                fontWeight: FontWeight.w600)),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  const Text(
                    'Each account stores its own saved hotels and history in the herewego backend database. No payment or travel documents are requested.',
                    textAlign: TextAlign.center,
                    style: TextStyle(fontSize: 12),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class OnboardingPage extends StatefulWidget {
  const OnboardingPage({super.key});

  @override
  State<OnboardingPage> createState() => _OnboardingPageState();
}

class _OnboardingPageState extends State<OnboardingPage> {
  final _controller = PageController();
  int _page = 0;

  static const _slides = [
    (
      Icons.photo_camera_outlined,
      'Identify Hotels Instantly',
      'Use our AI-powered visual search to find matching properties just by pointing your camera at any building.'
    ),
    (
      Icons.compare_arrows,
      'Compare Providers',
      'See prices from several providers with the retrieval time, then continue on the provider site. Booking and payment stay outside this app.'
    ),
    (
      Icons.fact_check_outlined,
      'Understand Reviews',
      'AI turns many reviews into pros and cons, and every point links back to the review evidence.'
    ),
  ];

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _finish() => AppSession.instance.completeOnboarding();

  @override
  Widget build(BuildContext context) {
    final last = _page == _slides.length - 1;
    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 8),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Image.asset(
                    'assets/images/herewego_logo.png',
                    height: 30,
                    fit: BoxFit.contain,
                    semanticLabel: 'herewego logo',
                  ),
                  TextButton(onPressed: _finish, child: const Text('Skip')),
                ],
              ),
            ),
            Expanded(
              child: PageView.builder(
                controller: _controller,
                itemCount: _slides.length,
                onPageChanged: (i) => setState(() => _page = i),
                itemBuilder: (context, i) {
                  final (icon, title, body) = _slides[i];
                  return Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 28),
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Container(
                          width: double.infinity,
                          height: 240,
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(24),
                            gradient: const LinearGradient(
                              colors: [Color(0xFFDDE6FF), Color(0xFFB9CCFF)],
                              begin: Alignment.topLeft,
                              end: Alignment.bottomRight,
                            ),
                          ),
                          child:
                              Icon(icon, size: 96, color: AppTheme.brandBlue),
                        ),
                        const SizedBox(height: 32),
                        Text(title,
                            textAlign: TextAlign.center,
                            style: Theme.of(context).textTheme.headlineSmall),
                        const SizedBox(height: 12),
                        Text(body,
                            textAlign: TextAlign.center,
                            style: Theme.of(context).textTheme.bodyLarge),
                      ],
                    ),
                  );
                },
              ),
            ),
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                for (var i = 0; i < _slides.length; i++)
                  AnimatedContainer(
                    duration: const Duration(milliseconds: 200),
                    margin: const EdgeInsets.all(4),
                    width: i == _page ? 22 : 8,
                    height: 8,
                    decoration: BoxDecoration(
                      color: i == _page
                          ? AppTheme.brandBlue
                          : const Color(0xFFD6DAEE),
                      borderRadius: BorderRadius.circular(8),
                    ),
                  ),
              ],
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(24, 16, 24, 24),
              child: SizedBox(
                width: double.infinity,
                child: FilledButton(
                  onPressed: last
                      ? _finish
                      : () => _controller.nextPage(
                            duration: const Duration(milliseconds: 250),
                            curve: Curves.easeOut,
                          ),
                  child: Text(last ? 'Get Started' : 'Next'),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
