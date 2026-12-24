import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../features/auth/data/account_repository.dart';

/// A hotel the user saved or recently opened. Only identity fields are kept;
/// prices are never stored because they must always be re-checked live.
class LibraryHotel {
  const LibraryHotel({
    required this.id,
    required this.name,
    required this.address,
    required this.rating,
  });

  final String id;
  final String name;
  final String address;
  final double rating;

  Map<String, dynamic> toJson() =>
      {'id': id, 'name': name, 'address': address, 'rating': rating};

  static LibraryHotel? tryParse(Object? raw) {
    if (raw is! Map) return null;
    final id = raw['id'];
    final name = raw['name'];
    final address = raw['address'];
    final rating = raw['rating'];
    if (id is! String || name is! String || address is! String) return null;
    return LibraryHotel(
      id: id,
      name: name,
      address: address,
      rating: rating is num ? rating.toDouble() : 0,
    );
  }
}

/// One camera or gallery scan and how many candidates it produced.
class ScanRecord {
  const ScanRecord({
    required this.label,
    required this.scannedAt,
    required this.matches,
    required this.source,
    this.hotelId,
  });

  final String label;
  final DateTime scannedAt;
  final int matches;
  final String source;
  final String? hotelId;

  Map<String, dynamic> toJson() => {
        if (hotelId != null) 'id': hotelId,
        'label': label,
        'scannedAt': scannedAt.toIso8601String(),
        'matches': matches,
        'source': source,
      };

  static ScanRecord? tryParse(Object? raw) {
    if (raw is! Map) return null;
    final id = raw['id'];
    final label = raw['label'];
    final at = DateTime.tryParse('${raw['scannedAt']}');
    final matches = raw['matches'];
    if (label is! String || at == null || matches is! int) return null;
    return ScanRecord(
      hotelId: id is String && id.isNotEmpty ? id : null,
      label: label,
      scannedAt: at,
      matches: matches,
      source: '${raw['source'] ?? 'camera'}',
    );
  }
}

/// Per-account saved hotels, recent comparisons and scan history.
///
/// Both registered accounts and remote guest sessions sync with the FastAPI
/// SQLite backend so every account (including guest) keeps its own isolated
/// saved hotels and history. Offline/mock sessions stay scoped per account on
/// the device without sharing legacy unscoped keys.
class UserLibrary extends ChangeNotifier {
  UserLibrary._();

  static final UserLibrary instance = UserLibrary._();

  static const _savedKey = 'library.saved';
  static const _recentKey = 'library.recent';
  static const _scansKey = 'library.scans';
  static const _maxRecent = 10;
  static const _maxScans = 30;

  final _saved = <LibraryHotel>[];
  final _recent = <LibraryHotel>[];
  final _scans = <ScanRecord>[];
  bool _loaded = false;
  String? _accountScope;
  AccountRepository? _remote;
  String? _token;

  List<LibraryHotel> get saved => List.unmodifiable(_saved);
  List<LibraryHotel> get recent => List.unmodifiable(_recent);
  List<ScanRecord> get scans => List.unmodifiable(_scans);

  bool isSaved(String hotelId) => _saved.any((h) => h.id == hotelId);

  String _scopedKey(String base) {
    final scope = _accountScope;
    if (scope == null || scope.isEmpty) {
      return base;
    }
    return '$base.$scope';
  }

  /// Switches the active account, clearing any previous user's in-memory data
  /// and hydrating either from the SQLite backend or from account-scoped local
  /// storage.
  Future<void> switchAccount({
    String? accountEmail,
    AccountRepository? remote,
    String? token,
  }) async {
    final normalized = accountEmail?.trim().toLowerCase();
    _accountScope = (normalized == null || normalized.isEmpty)
        ? null
        : normalized;
    _remote = (token != null && token.isNotEmpty) ? remote : null;
    _token = (token != null && token.isNotEmpty) ? token : null;
    _saved.clear();
    _recent.clear();
    _scans.clear();
    _loaded = false;
    notifyListeners();
    await load();
  }

  /// Clears in-memory items when signing out so the next user starts clean.
  void clearInMemory() {
    _saved.clear();
    _recent.clear();
    _scans.clear();
    _loaded = false;
    _accountScope = null;
    _remote = null;
    _token = null;
    notifyListeners();
  }

  Future<void> load() async {
    if (_loaded) return;
    _loaded = true;
    final remote = _remote;
    final token = _token;
    if (remote != null && token != null) {
      final snapshot = await remote.fetchLibrary(token);
      _saved
        ..clear()
        ..addAll(snapshot.saved);
      _recent
        ..clear()
        ..addAll(snapshot.recent);
      _scans
        ..clear()
        ..addAll(snapshot.scans);
      notifyListeners();
      return;
    }
    try {
      final prefs = await SharedPreferences.getInstance();
      _saved
        ..clear()
        ..addAll(_readList(prefs, _scopedKey(_savedKey), LibraryHotel.tryParse));
      _recent
        ..clear()
        ..addAll(
            _readList(prefs, _scopedKey(_recentKey), LibraryHotel.tryParse));
      _scans
        ..clear()
        ..addAll(_readList(prefs, _scopedKey(_scansKey), ScanRecord.tryParse));
      notifyListeners();
    } catch (_) {
      // Storage unavailable: keep working in memory.
    }
  }

  Future<void> toggleSaved(LibraryHotel hotel) async {
    final index = _saved.indexWhere((h) => h.id == hotel.id);
    final removed = index >= 0;
    if (removed) {
      _saved.removeAt(index);
    } else {
      _saved.insert(0, hotel);
    }
    notifyListeners();
    final remote = _remote;
    final token = _token;
    if (remote != null && token != null) {
      try {
        if (removed) {
          await remote.removeSavedHotel(token, hotel.id);
        } else {
          await remote.saveHotel(token, hotel);
        }
      } catch (_) {
        // Keep UI responsive if backend temporarily fails.
      }
      return;
    }
    await _write(
        _scopedKey(_savedKey), _saved.map((h) => h.toJson()).toList());
  }

  Future<void> addRecent(LibraryHotel hotel) async {
    _recent.removeWhere((h) => h.id == hotel.id);
    _recent.insert(0, hotel);
    if (_recent.length > _maxRecent) {
      _recent.removeRange(_maxRecent, _recent.length);
    }
    notifyListeners();
    final remote = _remote;
    final token = _token;
    if (remote != null && token != null) {
      try {
        await remote.addRecentHotel(token, hotel);
      } catch (_) {
        // Memory copy is already updated.
      }
      return;
    }
    await _write(
        _scopedKey(_recentKey), _recent.map((h) => h.toJson()).toList());
  }

  Future<void> addScan(ScanRecord scan) async {
    _scans.insert(0, scan);
    if (_scans.length > _maxScans) {
      _scans.removeRange(_maxScans, _scans.length);
    }
    notifyListeners();
    final remote = _remote;
    final token = _token;
    if (remote != null && token != null) {
      try {
        await remote.addScan(token, scan);
      } catch (_) {
        // Memory copy is already updated.
      }
      return;
    }
    await _write(
        _scopedKey(_scansKey), _scans.map((s) => s.toJson()).toList());
  }

  Future<void> clearHistory() async {
    _scans.clear();
    _recent.clear();
    notifyListeners();
    final remote = _remote;
    final token = _token;
    if (remote != null && token != null) {
      try {
        await remote.clearHistory(token);
      } catch (_) {
        // Memory copy is already cleared.
      }
      return;
    }
    await _write(_scopedKey(_scansKey), const []);
    await _write(_scopedKey(_recentKey), const []);
  }

  @visibleForTesting
  void resetForTest() {
    _saved.clear();
    _recent.clear();
    _scans.clear();
    _loaded = false;
    _accountScope = null;
    _remote = null;
    _token = null;
  }

  List<T> _readList<T>(
      SharedPreferences prefs, String key, T? Function(Object?) parse) {
    final raw = prefs.getString(key);
    if (raw == null) return const [];
    try {
      final decoded = jsonDecode(raw);
      if (decoded is! List) return const [];
      return decoded.map(parse).whereType<T>().toList();
    } catch (_) {
      return const [];
    }
  }

  Future<void> _write(String key, List<Object?> value) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(key, jsonEncode(value));
    } catch (_) {
      // Memory copy is already updated.
    }
  }
}
