import 'dart:convert';
import 'package:cp2/features/hotel/presentation/review_insights_page.dart';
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
  testWidgets('opens source evidence for the selected hotel', (tester) async {
    final client = MockClient((r) async {
      expect(r.url.path, '/api/v1/hotels/h1/review-insights');
      return http.Response(
          jsonEncode({
            'status': 'ready',
            'groups': [
              {
                'aspect': 'noise',
                'polarity': 'negative',
                'count': 1,
                'evidence': [
                  {
                    'quote': 'Traffic at night.',
                    'review_id': 'r1',
                    'author': 'Lee'
                  }
                ]
              }
            ]
          }),
          200);
    });
    await tester.pumpWidget(MaterialApp(
        home: ReviewInsightsPage(
            hotelId: 'h1', hotelName: 'Hotel One', client: client)));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Noise level'));
    await tester.pumpAndSettle();
    expect(find.text('Lee · Google Places'), findsOneWidget);
    expect(find.text('Traffic at night.'), findsOneWidget);
    expect(find.textContaining('Review ID:'), findsNothing);
  });

  testWidgets('filters Pros and Cons and shows traceable quotes in the modal',
      (tester) async {
    final client = MockClient((_) async => http.Response(
          jsonEncode({
            'status': 'ready',
            'groups': [
              {
                'aspect': 'cleanliness',
                'polarity': 'positive',
                'count': 1,
                'evidence': [
                  {
                    'quote': 'The room was spotless.',
                    'review_id': 'clean-review',
                    'author': 'Alex',
                  },
                ],
              },
              {
                'aspect': 'noise',
                'polarity': 'negative',
                'count': 1,
                'evidence': [
                  {
                    'quote': 'Traffic at night.',
                    'review_id': 'noise-review',
                    'author': 'Lee',
                  },
                ],
              },
            ],
          }),
          200,
        ));
    addTearDown(client.close);
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: ListView(children: [
          ReviewInsightsContent(
            hotelId: 'h1',
            hotelName: 'Hotel One',
            client: client,
          ),
        ]),
      ),
    ));
    await tester.pumpAndSettle();

    Finder chip(String label) => find.widgetWithText(ChoiceChip, label);
    Finder group(String label) => find.widgetWithText(ExpansionTile, label);

    expect(group('Cleanliness'), findsOneWidget);
    expect(group('Noise level'), findsOneWidget);

    await tester.tap(chip('Cleanliness'));
    await tester.pumpAndSettle();
    expect(group('Cleanliness'), findsOneWidget);
    expect(group('Noise level'), findsNothing);

    await tester.tap(chip('Noise level'));
    await tester.pumpAndSettle();
    expect(group('Cleanliness'), findsNothing);
    expect(group('Noise level'), findsOneWidget);

    await tester.tap(chip('All'));
    await tester.pumpAndSettle();
    expect(group('Cleanliness'), findsOneWidget);
    expect(group('Noise level'), findsOneWidget);

    await tester.ensureVisible(group('Noise level'));
    await tester.pump();
    await tester.tap(group('Noise level'));
    await tester.pumpAndSettle();
    final openEvidence = find.text('Open evidence sheet');
    await tester.ensureVisible(openEvidence);
    await tester.pump();
    await tester.tap(openEvidence);
    await tester.pumpAndSettle();

    final sheet = find.byType(BottomSheet);
    expect(
        find.descendant(
            of: sheet, matching: find.text('Evidence for: Noise level')),
        findsOneWidget);
    final card = find.descendant(of: sheet, matching: find.byType(Card));
    for (final text in [
      'Lee · Google Places',
      '"Traffic at night."',
    ]) {
      expect(
          find.descendant(of: card, matching: find.text(text)), findsOneWidget);
    }
    expect(find.descendant(of: card, matching: find.textContaining('Review ID:')),
        findsNothing);
  });

  testWidgets(
      'shows Booking.com, Agoda, and Trip.com review links with safe redirect',
      (tester) async {
    final client = MockClient((request) async {
      if (request.url.path == '/api/v1/provider-links/resolve') {
        return http.Response(
          jsonEncode({
            'provider': 'Booking.com',
            'url': 'https://www.booking.com/hotel/my/sunway-resort.html',
            'link_kind': 'property',
          }),
          200,
        );
      }
      return http.Response(
        jsonEncode({'status': 'empty', 'groups': []}),
        200,
      );
    });
    addTearDown(client.close);
    await tester.pumpWidget(MaterialApp(
      home: ReviewInsightsPage(
        hotelId: 'sunway-resort',
        hotelName: 'Sunway Resort Hotel',
        address: 'Bandar Sunway',
        client: client,
      ),
    ));
    await tester.pumpAndSettle();

    expect(find.text('Read more guest reviews'), findsOneWidget);
    for (final provider in ['Booking.com', 'Agoda', 'Trip.com']) {
      expect(find.byKey(ValueKey('review-link-$provider')), findsOneWidget);
    }

    final bookingLink = find.byKey(const ValueKey('review-link-Booking.com'));
    await tester.ensureVisible(bookingLink);
    await tester.pump();
    await tester.tap(bookingLink);
    await tester.pumpAndSettle();
    expect(find.text('Continue to Booking.com?'), findsOneWidget);
    expect(find.text('www.booking.com'), findsOneWidget);
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
  });
}
