import 'dart:convert';

import 'package:cp2/features/hotel/data/provider_repository.dart';
import 'package:cp2/features/hotel/presentation/provider_comparison.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  final binding = TestWidgetsFlutterBinding.ensureInitialized();
  const googleChannel = MethodChannel('herewego/external_search');
  setUp(() => binding.defaultBinaryMessenger
      .setMockMethodCallHandler(googleChannel, (_) async => false));
  tearDown(() => binding.defaultBinaryMessenger
      .setMockMethodCallHandler(googleChannel, null));
  testWidgets('direct name search loads all provider actions on opening',
      (tester) async {
    var calls = 0;
    final repo = ProviderRepository(client: MockClient((request) async {
      calls++;
      final body = jsonDecode(request.body);
      expect(request.url.path, '/api/v1/provider-search');
      expect(body['query'], '旅館 & Sea + 2');
      expect(body['source'], 'live');
      expect(body['filters'], ['free_wifi']);
      return http.Response(
          jsonEncode({
            'hotel_id': null,
            'hotel_name': null,
            'providers': [
              for (final provider in ['Booking.com', 'Agoda', 'Trip.com'])
                {
                  'provider': provider,
                  'detail': 'No unique hotel match.',
                  'link_kind': 'provider_search',
                  'listing_url': provider == 'Booking.com'
                      ? 'https://www.booking.com/searchresults.html?ss=hotel'
                      : provider == 'Agoda'
                          ? 'https://www.agoda.com/search?textToSearch=hotel'
                          : 'https://www.trip.com/hotels/list?keyword=hotel',
                }
            ]
          }),
          200);
    }));
    addTearDown(repo.close);
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: ProviderComparison(
                    query: '旅館 & Sea + 2',
                    initialFilters: const {'Free Wi-Fi'},
                    repository: repo)))));
    await tester.pumpAndSettle();
    expect(calls, 1);
    expect(find.textContaining('Search on Booking.com'), findsOneWidget);
    expect(find.textContaining('Search on Agoda'), findsOneWidget);
    expect(find.textContaining('Search on Trip.com'), findsOneWidget);
  });

  test('a web search link must target the specified provider', () {
    final row = {
      'provider': 'Agoda',
      'detail': 'Search',
      'link_kind': 'web_search',
      'listing_url':
          'https://www.google.com/search?q=hotel&as_sitesearch=example.org'
    };
    expect(ProviderRate.fromJson(row).url, isNull);
  });

  testWidgets(
      'initial search preferences reach the provider and edits clear old rates',
      (tester) async {
    Map<String, dynamic>? sent;
    final client = MockClient((request) async {
      expect(request.url.path, '/api/v1/provider-offers/sunway-resort/search');
      sent = jsonDecode(request.body) as Map<String, dynamic>;
      return http.Response(
          jsonEncode([
            {
              'provider': 'Trip.com',
              'status': 'match',
              'detail': 'Provider rate for the selected stay.',
              'rate_source': 'live',
              'offer': {
                'currency': 'MYR',
                'price_per_night': 350,
                'external_url': 'https://www.trip.com/test',
                'is_mock': false,
                'retrieved_at': '2026-11-10T12:00:00Z',
                'fee_note': 'Includes taxes and fees.'
              }
            }
          ]),
          200);
    });
    final repo = ProviderRepository(client: client);
    addTearDown(repo.close);
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: ProviderComparison(
                    hotelId: 'sunway-resort',
                    initialFilters: const {'Non-smoking', 'Budget-friendly'},
                    repository: repo)))));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Check offers'));
    await tester.tap(find.text('Check offers'));
    await tester.pumpAndSettle();
    expect(sent?['source'], 'live');
    expect(sent?['rooms'], 1);
    expect(
        sent?['filters'], unorderedEquals(['non_smoking', 'budget_friendly']));
    expect(sent?['max_nightly_myr'], 500);
    expect(find.text('RM 350.00 / night'), findsOneWidget);
    await tester.ensureVisible(find.text('Free Wi-Fi'));
    await tester.tap(find.text('Free Wi-Fi'));
    await tester.pumpAndSettle();
    expect(find.text('RM 350.00 / night'), findsNothing);
  });

  testWidgets('provider card requires consent before external launch',
      (tester) async {
    const channel = MethodChannel('plugins.flutter.io/url_launcher');
    final launches = <MethodCall>[];
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel,
        (call) async {
      launches.add(call);
      return true;
    });
    addTearDown(() => tester.binding.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, null));
    final repo = ProviderRepository(
        client: MockClient((_) async => http.Response(
            jsonEncode({
              'hotel_name': 'Hilton Kuala Lumpur',
              'providers': [
                {
                  'provider': 'Agoda',
                  'detail': 'Partner access is not configured.',
                  'listing_url':
                      'https://www.agoda.com/hotel/test?adults=2&rooms=1',
                  'link_kind': 'property'
                }
              ]
            }),
            200)));
    addTearDown(repo.close);
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: ProviderComparison(
                    query: 'Hilton KL',
                    initialFilters: const {},
                    repository: repo)))));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('website-Agoda')));
    await tester.tap(find.byKey(const ValueKey('website-Agoda')));
    await tester.pumpAndSettle();
    expect(find.text('Continue to Agoda?'), findsOneWidget);
    expect(find.text('Hilton Kuala Lumpur'), findsNWidgets(2));
    expect(launches, isEmpty);
    await tester.tap(find.text('Open website'));
    await tester.pumpAndSettle();
    expect(launches.single.method, 'launch');
    expect(launches.single.arguments['url'],
        'https://www.agoda.com/hotel/test?adults=2&rooms=1');
    expect(launches.single.arguments['useWebView'], isFalse);
  });

  testWidgets(
      'generic provider link resolves the confirmed hotel before launch',
      (tester) async {
    final calls = <String>[];
    final repo = ProviderRepository(client: MockClient((request) async {
      calls.add(request.url.path);
      if (request.url.path.endsWith('/provider-links/resolve')) {
        final body = jsonDecode(request.body);
        expect(body['hotel_name'], 'Island Shangri-La, Hong Kong');
        expect(body['provider'], 'Agoda');
        return http.Response(
            jsonEncode({
              'url':
                  'https://www.agoda.com/island-shangri-la/hotel/hong-kong.html?adults=2',
              'detail': 'Matched'
            }),
            200);
      }
      return http.Response(
          jsonEncode({
            'hotel_name': 'Island Shangri-La, Hong Kong',
            'providers': [
              {
                'provider': 'Agoda',
                'detail': 'Live quote',
                'link_kind': 'provider_search',
                'listing_url':
                    'https://www.agoda.com/search?textToSearch=Island'
              }
            ]
          }),
          200);
    }));
    addTearDown(repo.close);
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: ProviderComparison(
                    query: 'Island Shangri La',
                    initialFilters: const {},
                    repository: repo)))));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('website-Agoda')));
    await tester.tap(find.byKey(const ValueKey('website-Agoda')));
    await tester.pumpAndSettle();
    expect(calls.last, '/api/v1/provider-links/resolve');
    expect(find.text('Continue to Agoda?'), findsOneWidget);
    expect(
        tester
            .widget<ButtonStyleButton>(find
                .ancestor(
                    of: find.text('Open website'),
                    matching:
                        find.byWidgetPredicate((w) => w is ButtonStyleButton))
                .first)
            .onPressed,
        isNotNull);
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
  });

  testWidgets('confirmed hotel checks prices and keeps links on API failure',
      (tester) async {
    var calls = 0;
    final repo = ProviderRepository(client: MockClient((_) async {
      calls++;
      return http.Response('Unavailable', 503);
    }));
    addTearDown(repo.close);
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: ProviderComparison(
                    hotelId: 'sunway-resort',
                    hotelName: 'Sunway Resort',
                    initialFilters: const {},
                    repository: repo)))));
    await tester.pumpAndSettle();
    for (final name in ['Booking.com', 'Agoda', 'Trip.com']) {
      expect(find.byKey(ValueKey('website-$name')), findsOneWidget);
    }
    expect(find.text('Trivago'), findsNothing);
    expect(find.byKey(const ValueKey('website-Trivago')), findsNothing);
    expect(calls, 1);
    await tester.ensureVisible(find.text('Check offers'));
    await tester.tap(find.text('Check offers'));
    await tester.pumpAndSettle();
    expect(find.text('Offer comparison is unavailable. Please try again.'),
        findsOneWidget);
    expect(find.byKey(const ValueKey('website-Booking.com')), findsOneWidget);
    await tester.ensureVisible(find.byKey(const ValueKey('website-Agoda')));
    await tester.tap(find.byKey(const ValueKey('website-Agoda')));
    await tester.pumpAndSettle();
    expect(find.text('Continue to Agoda?'), findsOneWidget);
    expect(find.textContaining('complete your reservation on Agoda'),
        findsOneWidget);
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
  });

  testWidgets('independent live prices are sorted and no sample switch exists',
      (tester) async {
    final repo = ProviderRepository(client: MockClient((request) async {
      expect(jsonDecode(request.body)['source'], 'live');
      return http.Response(
          jsonEncode([
            for (final (provider, host, price) in [
              ('Booking.com', 'booking.com', 435),
              ('Trip.com', 'trip.com', 440),
              ('Agoda', 'agoda.com', 420),
            ])
              {
                'provider': provider,
                'status': 'match',
                'detail': 'Returned rate.',
                'rate_source': 'live',
                'offer': {
                  'price_per_night': price,
                  'currency': 'MYR',
                  'is_mock': false,
                  'retrieved_at': '2026-11-10T12:00:00Z',
                  'tax_inclusion':
                      provider == 'Agoda' ? 'excluded' : 'included',
                  'external_url': 'https://www.$host/',
                }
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
                    hotelName: 'Sunway Resort',
                    initialFilters: const {},
                    repository: repo)))));
    await tester.pumpAndSettle();
    expect(find.text('Agoda - RM 420.00 / night'), findsOneWidget);
    expect(
        tester.getTopLeft(find.byKey(const ValueKey('rate-Agoda'))).dy,
        lessThan(tester
            .getTopLeft(find.byKey(const ValueKey('rate-Booking.com')))
            .dy));
    expect(find.text('Taxes and fees extra'), findsOneWidget);
    expect(
        find.textContaining('cancellation terms can differ'), findsOneWidget);
    expect(find.text('Sample rates'), findsNothing);
    expect(find.text('Lowest shown rate'), findsNWidgets(2));
    for (final name in ['Booking.com', 'Agoda', 'Trip.com']) {
      expect(find.text(name), findsOneWidget);
      expect(find.byKey(ValueKey('rate-$name')), findsOneWidget);
      expect(find.byKey(ValueKey('website-$name')), findsNothing);
    }
    expect(find.text('Trivago'), findsNothing);
    expect(find.text('Provider websites'), findsNothing);
  });

  testWidgets('old sample response cannot appear as a price on a small screen',
      (tester) async {
    tester.view.physicalSize = const Size(360, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final repo = ProviderRepository(client: MockClient((request) async {
      expect(jsonDecode(request.body)['source'], 'live');
      return http.Response(
          jsonEncode([
            {
              'provider': 'Agoda',
              'status': 'match',
              'detail': 'Generated sample rate.',
              'rate_source': 'sample',
              'offer': {
                'price_per_night': 264,
                'currency': 'MYR',
                'is_mock': true,
                'tax_inclusion': 'included',
                'external_url': 'https://www.agoda.com/',
                'generated_at': '2026-11-10T12:00:00Z',
                'retrieved_at': null,
                'price_breakdown': {
                  'basis': 'all_rooms_per_stay',
                  'base_amount': 240,
                  'taxes_and_fees': 24,
                  'total_amount': 264
                },
              },
            }
          ]),
          200);
    }));
    addTearDown(repo.close);
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: ProviderComparison(
                    hotelId: 'demo-hotel',
                    initialFilters: const {},
                    repository: repo)))));
    await tester.pumpAndSettle();
    expect(find.text('Live prices unavailable'), findsOneWidget);
    expect(find.byKey(const ValueKey('rate-Agoda')), findsNothing);
    expect(find.byKey(const ValueKey('website-Agoda')), findsOneWidget);
    expect(find.textContaining('264.00'), findsNothing);
    expect(find.textContaining('Generated Nov'), findsNothing);
    expect(find.textContaining('Retrieved'), findsNothing);
    expect(tester.takeException(), isNull);
  });
}
