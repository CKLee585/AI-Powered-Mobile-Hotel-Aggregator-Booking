import 'package:cp2/features/hotel/domain/provider_website_links.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('website fallback preserves the hotel, address and selected stay', () {
    final links = buildProviderWebsiteLinks(
        hotelName: 'Hotel & Spa + 香港',
        address: 'Kowloon #8',
        checkin: DateTime(2027, 1, 5),
        checkout: DateTime(2027, 1, 8),
        adults: 4,
        rooms: 2);
    expect(links.map((link) => link.provider),
        ['Booking.com', 'Agoda', 'Trip.com']);
    expect(links[0].url.queryParameters, {
      'ss': 'Hotel & Spa + 香港, Kowloon #8',
      'checkin': '2027-01-05',
      'checkout': '2027-01-08',
      'group_adults': '4',
      'no_rooms': '2',
    });
    expect(links[1].url.queryParameters['textToSearch'],
        'Hotel & Spa + 香港, Kowloon #8');
    expect(links[1].url.queryParameters['rooms'], '2');
    expect(links[2].url.queryParameters['crn'], '2');
    expect(links.every((link) => link.url.fragment.isEmpty), isTrue);
  });
}
