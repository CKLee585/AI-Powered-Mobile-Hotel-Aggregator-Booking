import '../../../core/security/provider_url_validator.dart';

class ProviderWebsiteLink {
  const ProviderWebsiteLink(this.provider, this.url, this.label);

  final String provider;
  final Uri url;
  final String label;
}

/// Website access remains available even when the local rate service is offline.
List<ProviderWebsiteLink> buildProviderWebsiteLinks({
  required String hotelName,
  String address = '',
  required DateTime checkin,
  required DateTime checkout,
  required int adults,
  required int rooms,
}) {
  final query = [hotelName.trim(), address.trim()]
      .where((part) => part.isNotEmpty)
      .join(', ');
  String date(DateTime value) => value.toIso8601String().split('T').first;

  final links = [
    ProviderWebsiteLink(
        'Booking.com',
        Uri.https(
            'www.booking.com', query.isEmpty ? '/' : '/searchresults.html', {
          if (query.isNotEmpty) 'ss': query,
          'checkin': date(checkin),
          'checkout': date(checkout),
          'group_adults': '$adults',
          'no_rooms': '$rooms',
        }),
        query.isEmpty ? 'Visit booking.com' : 'Search on Booking.com'),
    ProviderWebsiteLink(
        'Agoda',
        Uri.https('www.agoda.com', query.isEmpty ? '/' : '/search', {
          if (query.isNotEmpty) 'textToSearch': query,
          'checkIn': date(checkin),
          'checkOut': date(checkout),
          'adults': '$adults',
          'rooms': '$rooms',
        }),
        query.isEmpty ? 'Visit agoda.com' : 'Search on Agoda'),
    ProviderWebsiteLink(
        'Trip.com',
        Uri.https('www.trip.com', '/hotels/list', {
          if (query.isNotEmpty) 'keyword': query,
          'checkin': date(checkin),
          'checkout': date(checkout),
          'adult': '$adults',
          'crn': '$rooms',
        }),
        query.isEmpty ? 'Visit trip.com' : 'Search on Trip.com'),
  ];
  for (final link in links) {
    validateProviderRedirectUrl(link.url.toString(),
        providerName: link.provider);
  }
  return links;
}
