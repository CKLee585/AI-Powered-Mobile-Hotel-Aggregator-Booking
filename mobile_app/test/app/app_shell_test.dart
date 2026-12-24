import 'dart:convert';

import 'package:cp2/app/app_shell.dart';
import 'package:cp2/core/storage/user_library.dart';
import 'package:cp2/features/candidates/domain/hotel_photo.dart';
import 'package:cp2/features/candidates/domain/hotel_photo_repository.dart';
import 'package:cp2/features/library/presentation/saved_history_page.dart';
import 'package:cp2/features/search/data/mock_hotel_repository.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  final library = UserLibrary.instance;
  const hotel = LibraryHotel(
    id: 'saved-hotel',
    name: 'Saved Test Hotel',
    address: 'Kuala Lumpur',
    rating: 4.5,
  );
  final scan = ScanRecord(
    label: 'Hotel signboard',
    scannedAt: DateTime(2026, 1, 1),
    matches: 2,
    source: 'camera',
  );

  setUp(() {
    library.resetForTest();
    SharedPreferences.setMockInitialValues({
      'library.saved': jsonEncode([hotel.toJson()]),
      'library.recent': jsonEncode([hotel.toJson()]),
      'library.scans': jsonEncode([scan.toJson()]),
    });
  });

  testWidgets('direct AppShell entry hydrates Home, Saved, and History',
      (tester) async {
    await _openShell(tester);
    expect(find.byKey(const Key('hotelSearchField')), findsOneWidget);
    expect(find.text('Recent Comparisons'), findsOneWidget);

    await _selectTab(tester, 'Saved');
    expect(find.text(hotel.name), findsOneWidget);
    expect(find.text('Check live offers'), findsOneWidget);
    await tester.tap(find.byTooltip('Remove from saved'));
    await tester.pumpAndSettle();
    expect(find.text('Saved Hotels (0)'), findsOneWidget);
    expect(library.isSaved(hotel.id), isFalse);

    await _selectTab(tester, 'History');
    expect(find.text(scan.label), findsOneWidget);
    expect(find.text('Matches Found: 2'), findsOneWidget);

    await _selectTab(tester, 'Home');
    expect(find.byKey(const Key('hotelSearchField')), findsOneWidget);
  });

  testWidgets('Settings opens notices and confirms before clearing history',
      (tester) async {
    await _openShell(tester);
    await _selectTab(tester, 'Settings');
    expect(find.text('Privacy & Security'), findsOneWidget);

    final dialog = find.byType(AlertDialog);
    const notices = {
      'Data Sharing':
          'Signed-in accounts store saved hotels, recent comparisons and scan history separately per account in the herewego backend database',
      'External Provider Notices': 'happen on the provider website you open.',
      'Terms of Service': 'Always confirm details with the provider.',
    };
    for (final notice in notices.entries) {
      await tester.tap(find.text(notice.key));
      await tester.pumpAndSettle();
      expect(find.descendant(of: dialog, matching: find.text(notice.key)),
          findsOneWidget);
      expect(
          find.descendant(
              of: dialog, matching: find.textContaining(notice.value)),
          findsOneWidget);
      await tester.tap(find.text('Close'));
      await tester.pumpAndSettle();
    }

    final clearHistory = find.text('Clear scan & recent history');
    await tester.tap(clearHistory);
    await tester.pumpAndSettle();
    expect(find.text('Clear scan and recent history?'), findsOneWidget);
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(library.scans, hasLength(1));
    expect(library.recent, hasLength(1));

    await tester.tap(clearHistory);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Clear'));
    await tester.pumpAndSettle();
    expect(library.scans, isEmpty);
    expect(library.recent, isEmpty);

    await _selectTab(tester, 'History');
    expect(find.text('Scan History (0)'), findsOneWidget);
    await _selectTab(tester, 'Saved');
    expect(find.text(hotel.name), findsOneWidget);
  });

  testWidgets(
      'Recent Comparisons, Saved Hotels, and Scan History reuse cached photos',
      (tester) async {
    SharedPreferences.setMockInitialValues({
      'library.saved': jsonEncode([hotel.toJson()]),
      'library.recent': jsonEncode([hotel.toJson()]),
      'library.scans': jsonEncode([
        ScanRecord(
          label: hotel.name,
          scannedAt: DateTime(2026, 1, 1),
          matches: 2,
          source: 'camera',
        ).toJson(),
      ]),
    });
    final photos = _CountingPhotoRepository();
    await _openShell(tester, photoRepository: photos);
    expect(find.byKey(const Key('appBarLogo')), findsOneWidget);
    expect(
      find.descendant(
        of: find.byType(HotelPhotoThumbnail),
        matching: find.byType(Image),
      ),
      findsOneWidget,
    );
    expect(photos.requestedIds, [hotel.id]);

    await _selectTab(tester, 'Saved');
    expect(find.byType(Image), findsOneWidget);
    expect(photos.requestedIds, [hotel.id]);

    await _selectTab(tester, 'History');
    expect(find.byType(Image), findsOneWidget);
    expect(photos.requestedIds, [hotel.id]);
  });
}

class _CountingPhotoRepository implements HotelPhotoRepository {
  final requestedIds = <String>[];

  @override
  Future<HotelPhoto?> findPhoto(String hotelId) async {
    requestedIds.add(hotelId);
    return HotelPhoto(
      imageUrl: Uri.parse('https://lh3.googleusercontent.com/test-hotel.jpg'),
      source: 'Google Places',
      attributions: const [],
    );
  }
}

Future<void> _openShell(
  WidgetTester tester, {
  HotelPhotoRepository? photoRepository,
}) async {
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = const Size(480, 950);
  addTearDown(tester.view.resetDevicePixelRatio);
  addTearDown(tester.view.resetPhysicalSize);
  await tester.pumpWidget(
    MaterialApp(
      home: AppShell(
        repository: MockHotelRepository(),
        photoRepository: photoRepository,
      ),
    ),
  );
  await tester.pumpAndSettle();
}

Future<void> _selectTab(WidgetTester tester, String label) async {
  await tester.tap(
    find.descendant(of: find.byType(NavigationBar), matching: find.text(label)),
  );
  await tester.pumpAndSettle();
}
