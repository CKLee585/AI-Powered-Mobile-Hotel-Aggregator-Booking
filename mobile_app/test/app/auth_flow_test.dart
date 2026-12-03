import 'package:cp2/app/app.dart';
import 'package:cp2/app/app_shell.dart';
import 'package:cp2/core/session/app_session.dart';
import 'package:cp2/core/storage/user_library.dart';
import 'package:cp2/features/auth/presentation/auth_pages.dart';
import 'package:cp2/features/search/data/mock_hotel_repository.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  final session = AppSession.instance;

  setUp(() async {
    SharedPreferences.setMockInitialValues({});
    UserLibrary.instance.resetForTest();
    await session.load();
    await session.signOut();
  });

  for (final skip in [true, false]) {
    final finish = skip ? 'Skip' : 'Get Started';
    testWidgets('onboarding completes via $finish', (tester) async {
      await tester.pumpWidget(const MaterialApp(home: OnboardingPage()));
      expect(find.text('Identify Hotels Instantly'), findsOneWidget);

      if (!skip) {
        await _tap(tester, find.text('Next'));
        expect(find.text('Compare Providers'), findsOneWidget);
        await _tap(tester, find.text('Next'));
        expect(find.text('Understand Reviews'), findsOneWidget);
      }

      await _tap(tester, find.text(finish));
      expect(session.onboardingDone, isTrue);
      await _expectPreferences({'session.onboarded': true});
    });
  }

  testWidgets('login validates credentials and saves only the local profile',
      (tester) async {
    await _openLogin(tester);
    expect(find.text('Login with Google'), findsNothing);
    expect(find.text('Or continue with'), findsNothing);
    final signIn = find.byKey(const Key('signInButton'));
    final email = find.byKey(const Key('loginEmail'));
    final password = find.byKey(const Key('loginPassword'));

    await tester.enterText(email, 'invalid-email');
    await _tap(tester, signIn);
    expect(find.text('Enter a valid email address.'), findsOneWidget);
    expect(find.text('Enter your password.'), findsOneWidget);
    expect(session.signedIn, isFalse);
    await _expectPreferences({'session.onboarded': true});

    await tester.enterText(email, 'lee@example.com');
    await tester.enterText(password, 'login-test-secret');
    await _tap(tester, signIn);
    expect(find.byType(AppShell), findsOneWidget);
    expect(session.signedIn, isTrue);
    await _expectPreferences({
      'session.onboarded': true,
      'session.email': 'lee@example.com',
      'session.name': 'lee',
    });

    await _tap(tester, find.text('Settings'));
    await _tap(tester, find.byKey(const Key('signOutButton')));
    expect(find.byType(LoginPage), findsOneWidget);
    expect(session.signedIn, isFalse);
    await _expectPreferences({'session.onboarded': true});
  });

  testWidgets('continue as guest opens the shell with a local guest session',
      (tester) async {
    await _openLogin(tester);
    await _tap(tester, find.text('Continue as guest'));

    expect(find.byType(AppShell), findsOneWidget);
    expect(session.signedIn, isTrue);
    await _expectPreferences({
      'session.onboarded': true,
      'session.email': 'guest@local',
      'session.name': 'Guest',
    });
  });

  testWidgets('sign-up validates fields and never persists either password',
      (tester) async {
    await _openLogin(tester);
    await _tap(tester, find.text('Sign Up'));
    expect(find.text('Sign up with Google'), findsNothing);
    final fields = find.byType(TextFormField);
    final createAccount = find.text('Create Account');

    await _tap(tester, createAccount);
    expect(find.text('Enter your name.'), findsOneWidget);
    expect(find.text('Enter a valid email address.'), findsOneWidget);
    expect(find.text('Use at least 8 characters.'), findsOneWidget);

    await tester.enterText(fields.at(0), 'Alex Walker');
    await tester.enterText(fields.at(1), 'alex@example.com');
    await tester.enterText(fields.at(2), 'signup-test-secret');
    await tester.enterText(fields.at(3), 'different-test-secret');
    await _tap(tester, createAccount);
    expect(find.text('Passwords do not match.'), findsOneWidget);
    expect(session.signedIn, isFalse);
    await _expectPreferences({'session.onboarded': true});

    await tester.enterText(fields.at(3), 'signup-test-secret');
    await _tap(tester, createAccount);
    expect(find.byType(AppShell), findsOneWidget);
    expect(session.signedIn, isTrue);
    await _expectPreferences({
      'session.onboarded': true,
      'session.email': 'alex@example.com',
      'session.name': 'Alex Walker',
    });
  });
}

Future<void> _openLogin(WidgetTester tester) async {
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = const Size(560, 950);
  addTearDown(tester.view.resetDevicePixelRatio);
  addTearDown(tester.view.resetPhysicalSize);
  await AppSession.instance.completeOnboarding();
  await tester.pumpWidget(HereWeGoApp(
    repository: MockHotelRepository(),
    showEntryFlow: true,
  ));
  await tester.pumpAndSettle();
  expect(find.byType(LoginPage), findsOneWidget);
}

Future<void> _tap(WidgetTester tester, Finder target) async {
  await tester.ensureVisible(target);
  await tester.pump();
  await tester.tap(target);
  await tester.pumpAndSettle();
}

Future<void> _expectPreferences(Map<String, Object> expected) async {
  final prefs = await SharedPreferences.getInstance();
  await prefs.reload();
  expect({for (final key in prefs.getKeys()) key: prefs.get(key)}, expected);
}
