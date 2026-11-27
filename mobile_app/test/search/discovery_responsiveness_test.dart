import 'dart:async';

import 'package:cp2/features/search/domain/hotel_candidate.dart';
import 'package:cp2/features/search/domain/hotel_repository.dart';
import 'package:cp2/features/search/presentation/discovery_page.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets(
      'camera entry keeps the selected filters in the single search flow',
      (tester) async {
    Set<String>? filters;
    await tester.pumpWidget(
        MaterialApp(home: DiscoveryPage(repository: _PendingSearch()), routes: {
      '/camera-search': (context) {
        filters = ModalRoute.of(context)!.settings.arguments as Set<String>;
        return const Scaffold(body: Text('Camera search'));
      },
    }));
    await tester.tap(find.text('Clean rooms'));
    await tester.tap(find.byTooltip('Open camera-assisted search'));
    await tester.pumpAndSettle();
    expect(find.text('Camera search'), findsOneWidget);
    expect(filters, {'Clean rooms'});
    expect(tester.takeException(), isNull);
  });

  testWidgets('a pending search leaves input and filters responsive',
      (tester) async {
    tester.view.physicalSize = const Size(400, 1000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final repository = _PendingSearch();
    await tester
        .pumpWidget(MaterialApp(home: DiscoveryPage(repository: repository)));
    final field = find.byKey(const Key('hotelSearchField'));
    final button = find.byKey(const Key('searchHotelsButton'));
    await tester.enterText(field, 'Sunway');
    await tester.tap(button);
    await tester.pump();
    expect(find.text('Searching...'), findsOneWidget);
    await tester.tap(button);
    await tester.tap(find.text('Clean rooms'));
    await tester.pump(const Duration(milliseconds: 100));
    expect(
        tester
            .widget<FilterChip>(find.widgetWithText(FilterChip, 'Clean rooms'))
            .selected,
        isTrue);
    await tester.enterText(field, 'Grand Hyatt');
    expect(find.text('Grand Hyatt'), findsOneWidget);
    expect(repository.calls, 1);
    repository.result.complete([]);
    await tester.pumpAndSettle();
    expect(find.text('Search hotels'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}

class _PendingSearch implements HotelRepository {
  int calls = 0;
  final result = Completer<List<HotelCandidate>>();

  @override
  Future<List<HotelCandidate>> searchHotels(String query,
      {Set<String> requiredTags = const {}}) {
    calls++;
    return result.future;
  }
}
