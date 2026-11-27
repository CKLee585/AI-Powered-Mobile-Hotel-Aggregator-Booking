import 'package:cp2/features/hotel/data/provider_repository.dart';
import 'package:cp2/features/hotel/domain/provider_price_ranking.dart';
import 'package:flutter_test/flutter_test.dart';

ProviderRate rate(String provider, double? amount,
        {String currency = 'MYR',
        String source = 'live',
        String basis = 'per_room_per_night',
        double? total}) =>
    ProviderRate(provider, 'Rate', amount, null, null,
        DateTime.utc(2026, 11, 10), 'View',
        currency: currency,
        source: source,
        priceBasis: basis,
        stayAmount: total);

void main() {
  test('invalid and non-live prices are excluded from both ranking and cards',
      () {
    final rows = [
      rate('Agoda', 420),
      rate('Booking.com', 435),
      rate('Trip.com', null),
      rate('Sandbox', 1, source: 'sandbox'),
      rate('Sample', 2, source: 'sample'),
      rate('Unknown', 3, source: 'unverified'),
      rate('Foreign', 4, currency: 'USD'),
      rate('Infinite', double.infinity),
      rate('Negative', -1),
      rate('NaN', double.nan),
    ];
    final result = ProviderPriceRanking(rows, rooms: 1, nights: 2);
    expect(result.comparable.map((r) => r.provider), ['Agoda', 'Booking.com']);
    expect(result.isLowest(rows[0]), isTrue);
    expect(result.isLowest(rows[3]), isFalse);
    expect(result.ordered.length, 2);
  });

  test('ties share lowest badge without forcing prices to differ', () {
    final rows = [rate('Trip.com', 420.001), rate('Agoda', 420.002)];
    final result = ProviderPriceRanking(rows, rooms: 1, nights: 1);
    expect(rows.every(result.isLowest), isTrue);
  });

  test('normalizes all-room totals without multiplying unverified room quotes',
      () {
    final result = ProviderPriceRanking([
      rate('Agoda', 200),
      rate('Booking.com', 500, basis: 'all_rooms_per_night', total: 999.99),
    ], rooms: 2, nights: 2);
    expect(result.comparable.single.provider, 'Booking.com');
    expect(result.cents(result.comparable.single), 50000);
  });

  for (final (source, mock, timestamp, status) in [
    ('sample', true, '2026-11-10T12:00:00Z', 'match'),
    ('sandbox', false, '2026-11-10T12:00:00Z', 'match'),
    ('live', true, '2026-11-10T12:00:00Z', 'match'),
    ('live', false, '', 'match'),
    ('live', false, '2026-11-10T12:00:00Z', 'error'),
  ]) {
    test(
        'rejects price with invalid provenance: $source/$mock/$timestamp/$status',
        () {
      final parsed = ProviderRate.fromJson({
        'provider': 'Agoda',
        'status': status,
        'detail': 'Rate',
        'rate_source': source,
        'offer': {
          'price_per_night': 420,
          'currency': 'MYR',
          'is_mock': mock,
          'retrieved_at': timestamp,
          'external_url': 'https://www.agoda.com/'
        }
      });
      expect(parsed.price, isNull);
      expect(parsed.source, 'unverified');
      expect(parsed.url, isNotNull);
    });
  }

  test('live prices retain actual fees and timestamp', () {
    final parsed = ProviderRate.fromJson({
      'provider': 'Agoda',
      'status': 'match',
      'detail': 'Rate',
      'rate_source': 'live',
      'offer': {
        'price_per_night': 264,
        'currency': 'MYR',
        'is_mock': false,
        'retrieved_at': '2026-11-10T12:00:00Z',
        'external_url': 'https://www.agoda.com/',
        'price_breakdown': {
          'basis': 'all_rooms_per_stay',
          'base_amount': 240,
          'taxes_and_fees': 24,
          'total_amount': 264
        }
      }
    });
    expect(parsed.price, 264);
    expect(parsed.retrieved, DateTime.utc(2026, 11, 10, 12));
    expect(parsed.breakdown!.total, 264);
    expect(
        ProviderPriceBreakdown.fromJson({
          'basis': 'all_rooms_per_stay',
          'base_amount': 240,
          'taxes_and_fees': 24,
          'total_amount': 100
        }),
        isNull);
  });
}
