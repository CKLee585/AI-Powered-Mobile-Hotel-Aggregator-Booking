import 'dart:convert';

import 'package:cp2/core/storage/user_library.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final library = UserLibrary.instance;
  const hotelIdentity = {
    'id': 'hotel-1',
    'name': 'Test Hotel',
    'address': 'Kuala Lumpur',
    'rating': 4.5,
  };
  final hotel = LibraryHotel.tryParse({
    ...hotelIdentity,
    'price': 420.50,
    'currency': 'MYR',
  })!;

  setUp(() async {
    SharedPreferences.setMockInitialValues({});
    library.resetForTest();
    await library.load();
  });

  test('saved and recent hotels persist only identity fields', () async {
    await library.toggleSaved(hotel);
    await library.addRecent(hotel);
    await library.addRecent(hotel);
    expect(library.isSaved(hotel.id), isTrue);
    expect(library.recent.map((hotel) => hotel.id), [hotel.id]);

    final prefs = await SharedPreferences.getInstance();
    await prefs.reload();
    expect(prefs.getKeys(), {'library.saved', 'library.recent'});
    expect(jsonDecode(prefs.getString('library.saved')!), [hotelIdentity]);
    expect(jsonDecode(prefs.getString('library.recent')!), [hotelIdentity]);

    await library.toggleSaved(hotel);
    expect(library.isSaved(hotel.id), isFalse);
    await prefs.reload();
    expect(jsonDecode(prefs.getString('library.saved')!), isEmpty);
    expect(jsonDecode(prefs.getString('library.recent')!), [hotelIdentity]);
  });

  test('cleared scans and recent comparisons stay cleared after reloading',
      () async {
    final scan = ScanRecord(
      label: 'Gallery photo',
      scannedAt: DateTime.utc(2026, 1, 1),
      matches: 3,
      source: 'gallery',
    );
    await library.toggleSaved(hotel);
    await library.addRecent(hotel);
    await library.addScan(scan);

    library.resetForTest();
    await library.load();
    expect(library.scans.single.toJson(), scan.toJson());
    expect(library.recent.single.toJson(), hotelIdentity);
    expect(library.saved.single.toJson(), hotelIdentity);

    await library.clearHistory();
    library.resetForTest();
    await library.load();
    expect(library.scans, isEmpty);
    expect(library.recent, isEmpty);
    expect(library.saved.single.toJson(), hotelIdentity);
  });
}
