import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../../../core/storage/user_library.dart';

class AccountApiException implements Exception {
  const AccountApiException(this.message, {this.statusCode});

  final String message;
  final int? statusCode;

  @override
  String toString() => message;
}

class AccountSessionResult {
  const AccountSessionResult({
    required this.id,
    required this.name,
    required this.email,
    required this.token,
    this.isGuest = false,
    this.guestKey,
  });

  final int id;
  final String name;
  final String email;
  final String token;
  final bool isGuest;
  final String? guestKey;
}

class AccountLibrarySnapshot {
  const AccountLibrarySnapshot({
    required this.saved,
    required this.recent,
    required this.scans,
  });

  final List<LibraryHotel> saved;
  final List<LibraryHotel> recent;
  final List<ScanRecord> scans;
}

/// Persists only opaque backend tokens (never passwords).
abstract final class AccountTokenStore {
  static const _tokenKey = 'auth.session_token';
  static const _guestKey = 'auth.guest_key';

  static Future<String?> read() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final token = prefs.getString(_tokenKey);
      return (token != null && token.isNotEmpty) ? token : null;
    } catch (_) {
      return null;
    }
  }

  static Future<void> write(String token) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(_tokenKey, token);
    } catch (_) {
      // Storage unavailable in constrained test environments.
    }
  }

  static Future<void> clear() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.remove(_tokenKey);
    } catch (_) {
      // Storage unavailable in constrained test environments.
    }
  }

  static Future<String?> readGuestKey() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final key = prefs.getString(_guestKey);
      return (key != null && key.isNotEmpty) ? key : null;
    } catch (_) {
      return null;
    }
  }

  static Future<void> writeGuestKey(String key) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(_guestKey, key);
    } catch (_) {
      // Storage unavailable in constrained test environments.
    }
  }

  static Future<void> clearGuestKey() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.remove(_guestKey);
    } catch (_) {
      // Storage unavailable in constrained test environments.
    }
  }
}

abstract class AccountRepository {
  Future<AccountSessionResult> signUp({
    required String name,
    required String email,
    required String password,
  });

  Future<AccountSessionResult> login({
    required String email,
    required String password,
  });

  Future<AccountSessionResult> continueAsGuest({String? guestKey});

  Future<void> logout(String token);

  Future<AccountLibrarySnapshot> fetchLibrary(String token);

  Future<void> saveHotel(String token, LibraryHotel hotel);

  Future<void> removeSavedHotel(String token, String hotelId);

  Future<void> addRecentHotel(String token, LibraryHotel hotel);

  Future<void> addScan(String token, ScanRecord scan);

  Future<void> clearHistory(String token);
}

class RemoteAccountRepository implements AccountRepository {
  RemoteAccountRepository({required String baseUrl, http.Client? client})
      : _baseUrl = baseUrl.endsWith('/')
            ? baseUrl.substring(0, baseUrl.length - 1)
            : baseUrl,
        _client = client ?? http.Client();

  final String _baseUrl;
  final http.Client _client;

  static const _timeout = Duration(seconds: 8);

  Uri _uri(String path) => Uri.parse('$_baseUrl$path');

  Map<String, String> _headers([String? token]) => {
        'Content-Type': 'application/json',
        if (token != null) 'Authorization': 'Bearer $token',
      };

  @override
  Future<AccountSessionResult> signUp({
    required String name,
    required String email,
    required String password,
  }) async {
    final response = await _send(
      () => _client.post(
        _uri('/api/v1/auth/signup'),
        headers: _headers(),
        body: jsonEncode({
          'name': name.trim(),
          'email': email.trim(),
          'password': password,
        }),
      ),
    );
    return _parseAuthSession(response);
  }

  @override
  Future<AccountSessionResult> login({
    required String email,
    required String password,
  }) async {
    final response = await _send(
      () => _client.post(
        _uri('/api/v1/auth/login'),
        headers: _headers(),
        body: jsonEncode({
          'email': email.trim(),
          'password': password,
        }),
      ),
    );
    return _parseAuthSession(response);
  }

  @override
  Future<AccountSessionResult> continueAsGuest({String? guestKey}) async {
    final cleaned = guestKey?.trim();
    final response = await _send(
      () => _client.post(
        _uri('/api/v1/auth/guest'),
        headers: _headers(),
        body: jsonEncode({
          if (cleaned != null && cleaned.isNotEmpty) 'guest_key': cleaned,
        }),
      ),
    );
    return _parseAuthSession(response);
  }

  @override
  Future<void> logout(String token) async {
    try {
      await _client
          .post(_uri('/api/v1/auth/logout'), headers: _headers(token))
          .timeout(_timeout);
    } catch (_) {
      // Best-effort server revocation; local token is always cleared.
    }
  }

  @override
  Future<AccountLibrarySnapshot> fetchLibrary(String token) async {
    final response = await _send(
      () => _client.get(_uri('/api/v1/library'), headers: _headers(token)),
    );
    return _parseLibrary(response);
  }

  @override
  Future<void> saveHotel(String token, LibraryHotel hotel) async {
    await _send(
      () => _client.put(
        _uri('/api/v1/library/saved/${Uri.encodeComponent(hotel.id)}'),
        headers: _headers(token),
        body: jsonEncode(hotel.toJson()),
      ),
    );
  }

  @override
  Future<void> removeSavedHotel(String token, String hotelId) async {
    await _send(
      () => _client.delete(
        _uri('/api/v1/library/saved/${Uri.encodeComponent(hotelId)}'),
        headers: _headers(token),
      ),
    );
  }

  @override
  Future<void> addRecentHotel(String token, LibraryHotel hotel) async {
    await _send(
      () => _client.post(
        _uri('/api/v1/library/recent'),
        headers: _headers(token),
        body: jsonEncode(hotel.toJson()),
      ),
    );
  }

  @override
  Future<void> addScan(String token, ScanRecord scan) async {
    await _send(
      () => _client.post(
        _uri('/api/v1/library/scans'),
        headers: _headers(token),
        body: jsonEncode(scan.toJson()),
      ),
    );
  }

  @override
  Future<void> clearHistory(String token) async {
    await _send(
      () => _client.delete(
        _uri('/api/v1/library/history'),
        headers: _headers(token),
      ),
    );
  }

  Future<http.Response> _send(Future<http.Response> Function() request) async {
    try {
      final response = await request().timeout(_timeout);
      if (response.statusCode >= 200 && response.statusCode < 300) {
        return response;
      }
      throw AccountApiException(
        _extractError(response),
        statusCode: response.statusCode,
      );
    } on AccountApiException {
      rethrow;
    } catch (_) {
      throw const AccountApiException(
        'Cannot reach the herewego server. Check that the backend is running.',
      );
    }
  }

  AccountSessionResult _parseAuthSession(http.Response response) {
    final decoded = jsonDecode(response.body);
    if (decoded is! Map) {
      throw const AccountApiException('Unexpected response from account server.');
    }
    final user = decoded['user'];
    final token = decoded['token'];
    if (user is! Map || token is! String || token.isEmpty) {
      throw const AccountApiException('Invalid session payload.');
    }
    final id = user['id'];
    final name = user['name'];
    final email = user['email'];
    if (id is! int || name is! String || email is! String) {
      throw const AccountApiException('Invalid user profile payload.');
    }
    final isGuest = user['is_guest'] == true;
    final guestKey = decoded['guest_key'];
    return AccountSessionResult(
      id: id,
      name: name,
      email: email,
      token: token,
      isGuest: isGuest,
      guestKey: guestKey is String && guestKey.isNotEmpty ? guestKey : null,
    );
  }

  AccountLibrarySnapshot _parseLibrary(http.Response response) {
    final decoded = jsonDecode(response.body);
    if (decoded is! Map) {
      throw const AccountApiException('Invalid library response.');
    }
    List<T> parseList<T>(Object? raw, T? Function(Object?) parse) {
      if (raw is! List) return const [];
      return raw.map(parse).whereType<T>().toList();
    }

    return AccountLibrarySnapshot(
      saved: parseList(decoded['saved'], LibraryHotel.tryParse),
      recent: parseList(decoded['recent'], LibraryHotel.tryParse),
      scans: parseList(decoded['scans'], ScanRecord.tryParse),
    );
  }

  String _extractError(http.Response response) {
    try {
      final decoded = jsonDecode(response.body);
      if (decoded is Map) {
        final detail = decoded['detail'];
        if (detail is String && detail.trim().isNotEmpty) return detail.trim();
        if (detail is List && detail.isNotEmpty) {
          final first = detail.first;
          if (first is Map && first['msg'] is String) {
            return (first['msg'] as String).replaceFirst('Value error, ', '');
          }
        }
      }
    } catch (_) {
      // Fall through to status-based message.
    }
    if (response.statusCode == 401) return 'Invalid email address or password.';
    if (response.statusCode == 409) {
      return 'An account with this email address already exists.';
    }
    return 'Request failed (${response.statusCode}). Please try again.';
  }
}
