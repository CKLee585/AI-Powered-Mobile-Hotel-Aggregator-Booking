import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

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

/// Device-local saved hotels, recent comparisons and scan history.
///
/// Falls back to memory when platform storage is unavailable (for example in
/// widget tests), so no caller ever has to handle storage failures.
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

  List<LibraryHotel> get saved => List.unmodifiable(_saved);
  List<LibraryHotel> get recent => List.unmodifiable(_recent);
  List<ScanRecord> get scans => List.unmodifiable(_scans);

  bool isSaved(String hotelId) => _saved.any((h) => h.id == hotelId);

  Future<void> load() async {
    if (_loaded) return;
    _loaded = true;
    try {
      final prefs = await SharedPreferences.getInstance();
      _saved
        ..clear()
        ..addAll(_readList(prefs, _savedKey, LibraryHotel.tryParse));
      _recent
        ..clear()
        ..addAll(_readList(prefs, _recentKey, LibraryHotel.tryParse));
      _scans
        ..clear()
        ..addAll(_readList(prefs, _scansKey, ScanRecord.tryParse));
      notifyListeners();
    } catch (_) {
      // Storage unavailable: keep working in memory.
    }
  }

  Future<void> toggleSaved(LibraryHotel hotel) async {
    final index = _saved.indexWhere((h) => h.id == hotel.id);
    if (index >= 0) {
      _saved.removeAt(index);
    } else {
      _saved.insert(0, hotel);
    }
    notifyListeners();
    await _write(_savedKey, _saved.map((h) => h.toJson()).toList());
  }

  Future<void> addRecent(LibraryHotel hotel) async {
    _recent.removeWhere((h) => h.id == hotel.id);
    _recent.insert(0, hotel);
    if (_recent.length > _maxRecent) {
      _recent.removeRange(_maxRecent, _recent.length);
    }
    notifyListeners();
    await _write(_recentKey, _recent.map((h) => h.toJson()).toList());
  }

  Future<void> addScan(ScanRecord scan) async {
    _scans.insert(0, scan);
    if (_scans.length > _maxScans) {
      _scans.removeRange(_maxScans, _scans.length);
    }
    notifyListeners();
    await _write(_scansKey, _scans.map((s) => s.toJson()).toList());
  }

  Future<void> clearHistory() async {
    _scans.clear();
    _recent.clear();
    notifyListeners();
    await _write(_scansKey, const []);
    await _write(_recentKey, const []);
  }

  @visibleForTesting
  void resetForTest() {
    _saved.clear();
    _recent.clear();
    _scans.clear();
    _loaded = false;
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
