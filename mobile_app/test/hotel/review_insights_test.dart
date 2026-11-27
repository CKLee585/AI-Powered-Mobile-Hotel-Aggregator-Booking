import 'dart:convert';
import 'package:cp2/features/hotel/presentation/review_insights_page.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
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
    expect(find.text('Traffic at night.'), findsOneWidget);
    expect(find.textContaining('Review ID: r1'), findsOneWidget);
  });
}
