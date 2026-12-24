import 'dart:convert';

import 'package:cp2/app/app.dart';
import 'package:cp2/app/app_shell.dart';
import 'package:cp2/core/session/app_session.dart';
import 'package:cp2/core/storage/user_library.dart';
import 'package:cp2/features/auth/data/account_repository.dart';
import 'package:cp2/features/auth/presentation/auth_pages.dart';
import 'package:cp2/features/search/data/mock_hotel_repository.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

class _InMemoryAccountDatabase implements AccountRepository {
  int _nextId = 1;
  final _users = <String, ({int id, String name, String password, bool isGuest})>{};
  final _guestKeys = <String, String>{};
  final _tokens = <String, String>{};
  final _saved = <String, List<LibraryHotel>>{};
  final _recent = <String, List<LibraryHotel>>{};
  final _scans = <String, List<ScanRecord>>{};

  String _emailFor(String token) {
    final email = _tokens[token];
    if (email == null) {
      throw const AccountApiException('Invalid session.', statusCode: 401);
    }
    return email;
  }

  @override
  Future<AccountSessionResult> signUp({
    required String name,
    required String email,
    required String password,
  }) async {
    final normalized = email.trim().toLowerCase();
    if (_users.containsKey(normalized)) {
      throw const AccountApiException(
        'An account with this email address already exists.',
        statusCode: 409,
      );
    }
    final id = _nextId++;
    _users[normalized] = (
      id: id,
      name: name.trim(),
      password: password,
      isGuest: false,
    );
    final token = 'tok-$id-${_tokens.length + 1}';
    _tokens[token] = normalized;
    return AccountSessionResult(
      id: id,
      name: name.trim(),
      email: normalized,
      token: token,
    );
  }

  @override
  Future<AccountSessionResult> login({
    required String email,
    required String password,
  }) async {
    final normalized = email.trim().toLowerCase();
    final user = _users[normalized];
    if (user == null || user.isGuest || user.password != password) {
      throw const AccountApiException(
        'Invalid email address or password.',
        statusCode: 401,
      );
    }
    final token = 'tok-${user.id}-${_tokens.length + 1}';
    _tokens[token] = normalized;
    return AccountSessionResult(
      id: user.id,
      name: user.name,
      email: normalized,
      token: token,
    );
  }

  @override
  Future<AccountSessionResult> continueAsGuest({String? guestKey}) async {
    final existingEmail = guestKey != null ? _guestKeys[guestKey] : null;
    if (existingEmail != null) {
      final existing = _users[existingEmail]!;
      final token = 'tok-guest-${existing.id}-${_tokens.length + 1}';
      _tokens[token] = existingEmail;
      return AccountSessionResult(
        id: existing.id,
        name: existing.name,
        email: existingEmail,
        token: token,
        isGuest: true,
        guestKey: guestKey,
      );
    }
    final id = _nextId++;
    final email = 'guest-$id@guest.local';
    final newKey = 'guest-key-secret-$id-abcdef';
    _users[email] = (id: id, name: 'Guest', password: '', isGuest: true);
    _guestKeys[newKey] = email;
    final token = 'tok-guest-$id-${_tokens.length + 1}';
    _tokens[token] = email;
    return AccountSessionResult(
      id: id,
      name: 'Guest',
      email: email,
      token: token,
      isGuest: true,
      guestKey: newKey,
    );
  }

  @override
  Future<void> logout(String token) async {
    _tokens.remove(token);
  }

  @override
  Future<AccountLibrarySnapshot> fetchLibrary(String token) async {
    final email = _emailFor(token);
    return AccountLibrarySnapshot(
      saved: List.of(_saved[email] ?? const []),
      recent: List.of(_recent[email] ?? const []),
      scans: List.of(_scans[email] ?? const []),
    );
  }

  @override
  Future<void> saveHotel(String token, LibraryHotel hotel) async {
    final list = _saved.putIfAbsent(_emailFor(token), () => []);
    list.removeWhere((h) => h.id == hotel.id);
    list.insert(0, hotel);
  }

  @override
  Future<void> removeSavedHotel(String token, String hotelId) async {
    _saved[_emailFor(token)]?.removeWhere((h) => h.id == hotelId);
  }

  @override
  Future<void> addRecentHotel(String token, LibraryHotel hotel) async {
    final list = _recent.putIfAbsent(_emailFor(token), () => []);
    list.removeWhere((h) => h.id == hotel.id);
    list.insert(0, hotel);
  }

  @override
  Future<void> addScan(String token, ScanRecord scan) async {
    _scans.putIfAbsent(_emailFor(token), () => []).insert(0, scan);
  }

  @override
  Future<void> clearHistory(String token) async {
    final email = _emailFor(token);
    _recent[email]?.clear();
    _scans[email]?.clear();
  }
}

void main() {
  final session = AppSession.instance;
  final library = UserLibrary.instance;

  setUp(() async {
    SharedPreferences.setMockInitialValues({});
    library.resetForTest();
    await session.load();
    await session.signOut();
    await session.completeOnboarding();
  });

  testWidgets(
      'separate accounts isolate saved hotels, recent comparisons and scans via backend DB',
      (tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(560, 950);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);

    final db = _InMemoryAccountDatabase();
    await tester.pumpWidget(HereWeGoApp(
      repository: MockHotelRepository(),
      accountRepository: db,
      showEntryFlow: true,
    ));
    await tester.pumpAndSettle();
    expect(find.byType(LoginPage), findsOneWidget);

    // Account A signs up.
    await tester.tap(find.text('Sign Up'));
    await tester.pumpAndSettle();
    final fields = find.byType(TextFormField);
    await tester.enterText(fields.at(0), 'Alice');
    await tester.enterText(fields.at(1), 'alice@example.com');
    await tester.enterText(fields.at(2), 'alice-secret-1');
    await tester.enterText(fields.at(3), 'alice-secret-1');
    await tester.ensureVisible(find.text('Create Account'));
    await tester.tap(find.text('Create Account'));
    await tester.pumpAndSettle();
    expect(find.byType(AppShell), findsOneWidget);

    // Account A saves Sunway and records a scan.
    const sunway = LibraryHotel(
      id: 'sunway-resort',
      name: 'Sunway Resort Hotel',
      address: 'Bandar Sunway',
      rating: 4.8,
    );
    await library.toggleSaved(sunway);
    await library.addRecent(sunway);
    await library.addScan(ScanRecord(
      hotelId: 'sunway-resort',
      label: 'Sunway Resort Hotel',
      scannedAt: DateTime.utc(2026, 12, 5),
      matches: 2,
      source: 'camera',
    ));
    expect(library.saved.map((h) => h.id), ['sunway-resort']);
    expect(library.scans.length, 1);

    // Account A signs out.
    await tester.tap(find.text('Settings'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('signOutButton')));
    await tester.tap(find.byKey(const Key('signOutButton')));
    await tester.pumpAndSettle();
    expect(find.byType(LoginPage), findsOneWidget);
    expect(library.saved, isEmpty);
    expect(library.recent, isEmpty);
    expect(library.scans, isEmpty);

    // Account B signs up and starts with an empty library.
    await tester.tap(find.text('Sign Up'));
    await tester.pumpAndSettle();
    final fieldsB = find.byType(TextFormField);
    await tester.enterText(fieldsB.at(0), 'Bob');
    await tester.enterText(fieldsB.at(1), 'bob@example.com');
    await tester.enterText(fieldsB.at(2), 'bob-secret-1');
    await tester.enterText(fieldsB.at(3), 'bob-secret-1');
    await tester.ensureVisible(find.text('Create Account'));
    await tester.tap(find.text('Create Account'));
    await tester.pumpAndSettle();
    expect(find.byType(AppShell), findsOneWidget);
    expect(library.saved, isEmpty);
    expect(library.recent, isEmpty);
    expect(library.scans, isEmpty);

    // Account B saves Hilton only.
    const hilton = LibraryHotel(
      id: 'hilton-kl',
      name: 'Hilton Kuala Lumpur',
      address: 'KL Sentral',
      rating: 4.7,
    );
    await library.toggleSaved(hilton);
    expect(library.saved.map((h) => h.id), ['hilton-kl']);

    // Account B signs out.
    await tester.tap(find.text('Settings'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('signOutButton')));
    await tester.tap(find.byKey(const Key('signOutButton')));
    await tester.pumpAndSettle();
    expect(find.byType(LoginPage), findsOneWidget);

    // Wrong password for Account A shows error and stays on LoginPage.
    await tester.enterText(
        find.byKey(const Key('loginEmail')), 'alice@example.com');
    await tester.enterText(
        find.byKey(const Key('loginPassword')), 'wrong-password');
    await tester.ensureVisible(find.byKey(const Key('signInButton')));
    await tester.tap(find.byKey(const Key('signInButton')));
    await tester.pumpAndSettle();
    expect(find.text('Invalid email address or password.'), findsOneWidget);
    expect(find.byType(LoginPage), findsOneWidget);

    // Correct password for Account A restores ONLY Account A's data.
    await tester.enterText(
        find.byKey(const Key('loginPassword')), 'alice-secret-1');
    await tester.tap(find.byKey(const Key('signInButton')));
    await tester.pumpAndSettle();
    expect(find.byType(AppShell), findsOneWidget);
    expect(library.saved.map((h) => h.id), ['sunway-resort']);
    expect(library.recent.map((h) => h.id), ['sunway-resort']);
    expect(library.scans.length, 1);
  });

  testWidgets(
      'guest account is independent in backend DB from registered users and legacy local keys',
      (tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(560, 950);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);

    // Seed old pre-SQLite unscoped keys to confirm Guest does NOT inherit them.
    const legacy = LibraryHotel(
      id: 'legacy-hotel',
      name: 'Legacy Pre-Account Hotel',
      address: 'Old Storage',
      rating: 4.0,
    );
    SharedPreferences.setMockInitialValues({
      'session.onboarded': true,
      'library.saved': jsonEncode([legacy.toJson()]),
      'library.recent': jsonEncode([legacy.toJson()]),
    });

    final db = _InMemoryAccountDatabase();
    await tester.pumpWidget(HereWeGoApp(
      repository: MockHotelRepository(),
      accountRepository: db,
      showEntryFlow: true,
    ));
    await tester.pumpAndSettle();
    expect(find.byType(LoginPage), findsOneWidget);

    // Enter as Guest -> starts empty with its own isolated backend DB account.
    await tester.tap(find.text('Continue as guest'));
    await tester.pumpAndSettle();
    expect(find.byType(AppShell), findsOneWidget);
    expect(session.isGuest, isTrue);
    expect(library.saved, isEmpty);
    expect(library.recent, isEmpty);
    expect(library.scans, isEmpty);

    // Guest saves Grand Hyatt and records a scan.
    const hyatt = LibraryHotel(
      id: 'grand-hyatt-kl',
      name: 'Grand Hyatt Kuala Lumpur',
      address: '12 Jalan Pinang',
      rating: 4.7,
    );
    await library.toggleSaved(hyatt);
    await library.addRecent(hyatt);
    await library.addScan(ScanRecord(
      hotelId: 'grand-hyatt-kl',
      label: 'Grand Hyatt Kuala Lumpur',
      scannedAt: DateTime.utc(2026, 12, 7),
      matches: 1,
      source: 'camera',
    ));

    // Settings displays independent guest subtitle, then sign out.
    await tester.tap(find.text('Settings'));
    await tester.pumpAndSettle();
    expect(find.text('Guest account (independent)'), findsOneWidget);
    await tester.ensureVisible(find.byKey(const Key('signOutButton')));
    await tester.tap(find.byKey(const Key('signOutButton')));
    await tester.pumpAndSettle();
    expect(find.byType(LoginPage), findsOneWidget);
    expect(library.saved, isEmpty);

    // Registered user Alice signs up -> sees neither Guest's nor legacy hotels.
    await tester.tap(find.text('Sign Up'));
    await tester.pumpAndSettle();
    final fields = find.byType(TextFormField);
    await tester.enterText(fields.at(0), 'Alice');
    await tester.enterText(fields.at(1), 'alice@example.com');
    await tester.enterText(fields.at(2), 'alice-secret-1');
    await tester.enterText(fields.at(3), 'alice-secret-1');
    await tester.ensureVisible(find.text('Create Account'));
    await tester.tap(find.text('Create Account'));
    await tester.pumpAndSettle();
    expect(library.saved, isEmpty);
    expect(library.recent, isEmpty);
    expect(library.scans, isEmpty);

    const sunway = LibraryHotel(
      id: 'sunway-resort',
      name: 'Sunway Resort Hotel',
      address: 'Bandar Sunway',
      rating: 4.8,
    );
    await library.toggleSaved(sunway);

    // Alice signs out.
    await tester.tap(find.text('Settings'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('signOutButton')));
    await tester.tap(find.byKey(const Key('signOutButton')));
    await tester.pumpAndSettle();

    // Return as Guest on same device -> restores ONLY Guest's Grand Hyatt.
    await tester.tap(find.text('Continue as guest'));
    await tester.pumpAndSettle();
    expect(library.saved.map((h) => h.id), ['grand-hyatt-kl']);
    expect(library.recent.map((h) => h.id), ['grand-hyatt-kl']);
    expect(library.scans.length, 1);
  });

  test('offline guest mode uses scoped guest@local keys separate from legacy keys',
      () async {
    const legacy = LibraryHotel(
      id: 'legacy-hotel',
      name: 'Legacy Hotel',
      address: 'Kuala Lumpur',
      rating: 4.0,
    );
    const guestHotel = LibraryHotel(
      id: 'hilton-kl',
      name: 'Hilton Kuala Lumpur',
      address: 'KL Sentral',
      rating: 4.7,
    );
    SharedPreferences.setMockInitialValues({
      'library.saved': jsonEncode([legacy.toJson()]),
    });

    await library.switchAccount(accountEmail: 'guest@local');
    expect(library.saved, isEmpty);

    await library.toggleSaved(guestHotel);
    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getString('library.saved.guest@local'), contains('hilton-kl'));
    expect(prefs.getString('library.saved'), contains('legacy-hotel'));
    expect(prefs.getString('library.saved'), isNot(contains('hilton-kl')));
  });
}
