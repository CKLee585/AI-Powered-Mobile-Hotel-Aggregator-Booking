import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Device-local prototype session.
///
/// There is no account server. Only a display name, an email and the
/// onboarding flag are stored. Passwords are never stored or transmitted.
class AppSession extends ChangeNotifier {
  AppSession._();

  static final AppSession instance = AppSession._();

  static const _nameKey = 'session.name';
  static const _emailKey = 'session.email';
  static const _onboardedKey = 'session.onboarded';

  bool _loaded = false;
  bool _onboardingDone = false;
  String? _name;
  String? _email;

  bool get loaded => _loaded;
  bool get onboardingDone => _onboardingDone;
  bool get signedIn => _email != null;
  bool get isGuest {
    final current = _email?.toLowerCase();
    return current == 'guest@local' ||
        (current != null && current.endsWith('@guest.local'));
  }
  String get displayName =>
      (_name == null || _name!.isEmpty) ? 'Guest' : _name!;
  String get firstName => displayName.split(' ').first;
  String get email => _email ?? 'Not signed in';

  Future<void> load() async {
    if (_loaded) return;
    try {
      final prefs = await SharedPreferences.getInstance();
      _onboardingDone = prefs.getBool(_onboardedKey) ?? false;
      _name = prefs.getString(_nameKey);
      _email = prefs.getString(_emailKey);
    } catch (_) {
      // Storage unavailable: start a fresh in-memory session.
    }
    _loaded = true;
    notifyListeners();
  }

  Future<void> completeOnboarding() async {
    _onboardingDone = true;
    notifyListeners();
    await _save((p) async {
      await p.setBool(_onboardedKey, true);
    });
  }

  Future<void> signIn({required String email, String? name}) async {
    _email = email.trim();
    _name = (name != null && name.trim().isNotEmpty)
        ? name.trim()
        : _email!.split('@').first;
    notifyListeners();
    await _save((p) async {
      await p.setString(_emailKey, _email!);
      await p.setString(_nameKey, _name!);
    });
  }

  Future<void> continueAsGuest({String? email}) async {
    final cleaned = email?.trim();
    _email = (cleaned != null && cleaned.isNotEmpty) ? cleaned : 'guest@local';
    _name = 'Guest';
    notifyListeners();
    await _save((p) async {
      await p.setString(_emailKey, _email!);
      await p.setString(_nameKey, _name!);
    });
  }

  Future<void> signOut() async {
    _email = null;
    _name = null;
    notifyListeners();
    await _save((p) async {
      await p.remove(_emailKey);
      await p.remove(_nameKey);
    });
  }

  Future<void> _save(Future<void> Function(SharedPreferences) write) async {
    try {
      await write(await SharedPreferences.getInstance());
    } catch (_) {
      // Memory copy is already updated.
    }
  }
}
