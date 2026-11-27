import 'dart:convert';

import 'package:cp2/features/hotel/data/provider_repository.dart';
import 'package:cp2/features/hotel/domain/provider_price_ranking.dart';
import 'package:cp2/features/hotel/presentation/provider_comparison.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

Map<String, dynamic> quote({String source = 'cached', DateTime? expiry}) => {
      'provider': 'Agoda',
      'status': 'match',
      'detail': 'Observed price.',
      'rate_source': source,
      'link_kind': 'property',
      'offer': {
        'price_per_night': 320,
        'currency': 'MYR',
        'is_mock': false,
        'retrieved_at': DateTime.now()
            .toUtc()
            .subtract(const Duration(minutes: 2))
            .toIso8601String(),
        'expires_at':
            (expiry ?? DateTime.now().toUtc().add(const Duration(minutes: 13)))
                .toIso8601String(),
        'data_source': 'google_hotels_serpapi',
        'external_url': 'https://www.agoda.com/hotel/test',
        'tax_inclusion': 'included',
        'price_basis': 'all_rooms_per_night',
        'room_name': 'Deluxe Twin',
        'conditions': ['Member rate'],
      }
    };

void main() {
  test('priced row uses its own promotion link rather than another listing URL',
      () {
    final data = quote();
    data['listing_url'] = 'https://www.agoda.com/hotel/another-rate';
    data['offer']['external_url'] =
        'https://www.agoda.com/hotel/test?RatePlan=member%2Bbreakfast&pkgId=promo';
    data['offer']['booking_link_kind'] = 'quote';
    data['offer']['has_discount'] = true;
    final rate = ProviderRate.fromJson(data);
    expect(rate.url.toString(), data['offer']['external_url']);
    expect(rate.hasDiscount, isTrue);
    expect(rate.bookingLinkKind, 'quote');
    expect(rate.bookingLinkNotice, contains('supplied with this quote'));
  });

  test('property fallback does not claim to select the quoted room', () {
    final rate = ProviderRate.fromJson(quote());
    expect(rate.bookingLinkNotice, contains('not preselected'));
  });

  testWidgets(
      'offer click confirms the stay and launches unchanged promotion URL',
      (tester) async {
    tester.view.physicalSize = const Size(360, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    const google = MethodChannel('herewego/external_search');
    const launcher = MethodChannel('plugins.flutter.io/url_launcher');
    final launches = <MethodCall>[];
    tester.binding.defaultBinaryMessenger
        .setMockMethodCallHandler(google, (_) async => false);
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(launcher,
        (call) async {
      launches.add(call);
      return true;
    });
    addTearDown(() {
      tester.binding.defaultBinaryMessenger
          .setMockMethodCallHandler(google, null);
      tester.binding.defaultBinaryMessenger
          .setMockMethodCallHandler(launcher, null);
    });
    final data = quote();
    const url =
        'https://www.agoda.com/hotel/test?RatePlan=member%2Bbreakfast&Currency=MYR';
    data['offer']['external_url'] = url;
    data['offer']['booking_link_kind'] = 'quote';
    data['offer']['has_discount'] = true;
    final repo = ProviderRepository(client: MockClient((request) async {
      expect(request.url.path, contains('provider-offers'));
      return http.Response(jsonEncode([data]), 200);
    }));
    addTearDown(repo.close);
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
      child: ProviderComparison(
          hotelId: 'sunway-resort',
          hotelName: 'Sunway Resort',
          initialFilters: const {},
          repository: repo),
    ))));
    await tester.pumpAndSettle();
    expect(find.text('Promotional rate - check conditions'), findsOneWidget);
    final label = find.descendant(
        of: find.byKey(const ValueKey('rate-Agoda')),
        matching: find.text('Agoda'));
    await tester.ensureVisible(label);
    await tester.tap(label);
    await tester.pumpAndSettle();
    final summary =
        tester.widget<Text>(find.byKey(const ValueKey('redirect-quote'))).data!;
    expect(summary, contains('2 adults, 1 room, 1 night'));
    expect(summary, contains('Deluxe Twin'));
    expect(summary, contains('Member rate'));
    expect(summary, contains('RM 320.00'));
    expect(launches, isEmpty);
    expect(
        find.ancestor(
            of: find.text('Open website'),
            matching:
                find.byWidgetPredicate((widget) => widget is FilledButton)),
        findsOneWidget);
    await tester.tap(find.text('Open website'));
    await tester.pumpAndSettle();
    expect(launches.single.arguments['url'], url);
    expect(tester.takeException(), isNull);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets(
      'current listing name and clear source failure are visible above website links',
      (tester) async {
    tester.view.physicalSize = const Size(320, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final repo = ProviderRepository(
        client: MockClient((_) async => http.Response(
            jsonEncode([
              {
                'provider': 'Agoda',
                'status': 'unmapped',
                'resolved_hotel_name': 'Current Hotel Listing',
                'identity_notice':
                    'Google currently lists this property as Current Hotel Listing.',
                'detail': 'The hotel listing could not be verified.',
                'listing_url': 'https://www.agoda.com/hotel/test',
              }
            ]),
            200)));
    addTearDown(repo.close);
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
      child: ProviderComparison(
          hotelId: 'old-hotel',
          hotelName: 'Old Hotel',
          initialFilters: const {},
          repository: repo),
    ))));
    await tester.pumpAndSettle();
    expect(find.text('Current Hotel Listing'), findsOneWidget);
    expect(find.text('Hotel price listing not matched'), findsOneWidget);
    expect(
        find.text('The hotel listing could not be verified.'), findsOneWidget);
    expect(find.textContaining('Google currently lists'), findsOneWidget);
    expect(find.text('Change dates'), findsOneWidget);
    expect(
        tester
            .getTopLeft(find.text('The hotel listing could not be verified.'))
            .dy,
        lessThan(tester
            .getTopLeft(find.byKey(const ValueKey('website-Booking.com')))
            .dy));
    expect(tester.takeException(), isNull);
  });

  testWidgets(
      'empty upstream availability has a date action without invented rates',
      (tester) async {
    final repo = ProviderRepository(
        client: MockClient((_) async => http.Response(
            jsonEncode([
              {
                'provider': 'Booking.com',
                'status': 'no_match',
                'detail': 'No provider quote returned for these dates.',
                'listing_url': 'https://www.booking.com/hotel/test'
              }
            ]),
            200)));
    addTearDown(repo.close);
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
      child: ProviderComparison(
          hotelId: 'selected-hotel',
          initialFilters: const {},
          repository: repo),
    ))));
    await tester.pumpAndSettle();
    expect(find.text('No matching live rate'), findsOneWidget);
    expect(find.byKey(const ValueKey('rate-Booking.com')), findsNothing);
    expect(find.byKey(const ValueKey('website-Booking.com')), findsOneWidget);
    await tester.tap(find.text('Change dates'));
    await tester.pumpAndSettle();
    expect(find.byType(DateRangePickerDialog), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  test('cached genuine quotes retain source, timestamp and terms', () {
    final data = quote();
    final rate = ProviderRate.fromJson(data);
    expect(rate.source, 'cached');
    expect(rate.price, 320);
    expect(rate.sourceLabel, 'Google Hotels via SerpApi');
    expect(rate.retrieved, DateTime.parse(data['offer']['retrieved_at']));
    expect(rate.roomName, 'Deluxe Twin');
    expect(rate.conditions, ['Member rate']);
    expect(ProviderPriceRanking([rate], rooms: 1, nights: 1).ordered, [rate]);
  });

  for (final source in ['live', 'cached']) {
    test('expired $source SerpApi prices are hidden but links remain', () {
      final rate = ProviderRate.fromJson(quote(
          source: source,
          expiry: DateTime.now().subtract(const Duration(seconds: 1))));
      expect(rate.price, isNull);
      expect(rate.url, isNotNull);
      expect(
          ProviderPriceRanking([rate], rooms: 1, nights: 1).ordered, isEmpty);
    });
  }

  test('SerpApi quotes without expiry cannot bypass freshness checks', () {
    final data = quote();
    (data['offer'] as Map).remove('expires_at');
    expect(ProviderRate.fromJson(data).price, isNull);
  });

  testWidgets('card discloses aggregator, cached status and actual conditions',
      (tester) async {
    final repo = ProviderRepository(
        client:
            MockClient((_) async => http.Response(jsonEncode([quote()]), 200)));
    addTearDown(repo.close);
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: ProviderComparison(
                    hotelId: 'sunway-resort',
                    initialFilters: const {},
                    repository: repo)))));
    await tester.pumpAndSettle();
    expect(find.text('RM 320.00 / night'), findsOneWidget);
    expect(find.text('Google Hotels via SerpApi'), findsOneWidget);
    expect(find.textContaining('Cached price'), findsOneWidget);
    expect(find.text('Member rate'), findsOneWidget);
    expect(find.text('Deluxe Twin'), findsOneWidget);
    expect(find.text('Provider-reported live rate'), findsNothing);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets(
      'quality preferences keep rates visible with explicit warnings and refresh',
      (tester) async {
    tester.view.physicalSize = const Size(320, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    var calls = 0;
    final repo = ProviderRepository(client: MockClient((request) async {
      calls++;
      expect(jsonDecode(request.body)['filters'], ['non_smoking']);
      expect(
          jsonDecode(request.body)['force_refresh'], calls == 2 ? true : null);
      return http.Response(
          jsonEncode([
            {
              ...quote(),
              'unverified_filters': ['non_smoking']
            }
          ]),
          200);
    }));
    addTearDown(repo.close);
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
      child: ProviderComparison(
          hotelId: 'sunway-resort',
          initialFilters: const {'Non-smoking'},
          repository: repo),
    ))));
    await tester.pumpAndSettle();
    expect(find.text('RM 320.00 / night'), findsOneWidget);
    expect(
        find.text('Preferences not confirmed: Non-smoking.'), findsOneWidget);
    expect(find.textContaining('Some stay preferences are not confirmed'),
        findsOneWidget);
    expect(find.byKey(const ValueKey('website-Agoda')), findsNothing);
    expect(find.byKey(const ValueKey('rate-Agoda')), findsOneWidget);
    expect(find.text('Agoda'), findsOneWidget);
    expect(find.byKey(const ValueKey('website-Booking.com')), findsOneWidget);
    expect(find.byKey(const ValueKey('website-Trip.com')), findsOneWidget);
    await tester.tap(find.byTooltip('Refresh hotel prices'));
    await tester.pumpAndSettle();
    expect(calls, 2);
    expect(tester.takeException(), isNull);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('blocked quote URL keeps one provider entry with a safe fallback',
      (tester) async {
    final data = quote();
    data['offer']['external_url'] = 'https://agoda.com.evil.test/offer';
    final repo = ProviderRepository(
        client:
            MockClient((_) async => http.Response(jsonEncode([data]), 200)));
    addTearDown(repo.close);
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
      child: ProviderComparison(
          hotelId: 'sunway-resort',
          hotelName: 'Sunway Resort',
          initialFilters: const {},
          repository: repo),
    ))));
    await tester.pumpAndSettle();
    expect(find.text('Agoda'), findsOneWidget);
    expect(find.byKey(const ValueKey('website-Agoda')), findsNothing);
    expect(find.textContaining('Quote link unavailable'), findsOneWidget);
    final tile = tester.widget<ListTile>(find.descendant(
        of: find.byKey(const ValueKey('rate-Agoda')),
        matching: find.byType(ListTile)));
    expect(tile.onTap, isNotNull);
    expect(tester.takeException(), isNull);
    await tester.pumpWidget(const SizedBox());
  });
}
