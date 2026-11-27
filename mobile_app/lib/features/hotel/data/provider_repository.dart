import 'dart:convert';

import 'package:http/http.dart' as http;

import '../../../core/config/app_config.dart';
import '../../../core/security/provider_url_validator.dart';
import '../../search/domain/stay_filters.dart';

class ProviderPriceBreakdown {
  const ProviderPriceBreakdown(this.base, this.fees, this.total);
  final double base;
  final double fees;
  final double total;

  static ProviderPriceBreakdown? fromJson(Map<String, dynamic>? data) {
    if (data == null || data['basis'] != 'all_rooms_per_stay') return null;
    final base = (data['base_amount'] as num?)?.toDouble();
    final fees = (data['taxes_and_fees'] as num?)?.toDouble();
    final total = (data['total_amount'] as num?)?.toDouble();
    if (base == null ||
        fees == null ||
        total == null ||
        !base.isFinite ||
        !fees.isFinite ||
        !total.isFinite ||
        base <= 0 ||
        fees < 0 ||
        total <= 0 ||
        (base * 100).round() + (fees * 100).round() != (total * 100).round()) {
      return null;
    }
    return ProviderPriceBreakdown(base, fees, total);
  }
}

class ProviderRate {
  const ProviderRate(this.provider, this.detail, this.price, this.url,
      this.note, this.retrieved, this.linkLabel,
      {this.currency = '',
      this.taxInclusion = 'unknown',
      this.priceBasis = 'per_room_per_night',
      this.stayAmount,
      this.breakdown,
      this.expires,
      this.dataSource = 'provider_api',
      this.roomName,
      this.hasDiscount = false,
      this.bookingLinkKind = 'property',
      this.isPropertyLink = true,
      this.conditions = const [],
      this.unverifiedFilters = const [],
      this.status = 'unavailable',
      this.identityNotice,
      this.source = 'unverified'});
  final String provider;
  final String detail;
  final double? price;
  final Uri? url;
  final String? note;
  final DateTime? retrieved;
  final String linkLabel;
  final String currency;
  final String taxInclusion;
  final String priceBasis;
  final double? stayAmount;
  final String source;
  final ProviderPriceBreakdown? breakdown;
  final DateTime? expires;
  final String dataSource;
  final String? roomName;
  final bool hasDiscount;
  final String bookingLinkKind;
  final List<String> conditions;
  final bool isPropertyLink;
  final List<String> unverifiedFilters;
  final String status;
  final String? identityNotice;

  String get bookingLinkNotice => bookingLinkKind == 'quote'
      ? 'Opens the link supplied with this quote. Availability and discounts '
          'must still be confirmed on the provider.'
      : 'General hotel/search link only. This quoted room or promotion is not '
          'preselected; the provider may show a different price.';

  String get sourceLabel => dataSource == 'google_hotels_serpapi'
      ? 'Google Hotels via SerpApi'
      : 'Provider API';

  double? nightlyAmount({required int rooms, required int nights}) {
    if (!{'live', 'cached'}.contains(source) ||
        ((source == 'cached' || dataSource == 'google_hotels_serpapi') &&
            expires == null) ||
        (expires != null && !expires!.isAfter(DateTime.now())) ||
        retrieved == null ||
        price == null ||
        !price!.isFinite ||
        price! <= 0 ||
        rooms < 1 ||
        nights < 1) {
      return null;
    }
    // A per-room quote does not establish availability for multiple rooms.
    if (priceBasis == 'per_room_per_night' && rooms != 1) return null;
    if (!{'per_room_per_night', 'all_rooms_per_night'}.contains(priceBasis)) {
      return null;
    }
    if (stayAmount != null && stayAmount!.isFinite && stayAmount! > 0) {
      return stayAmount! / nights;
    }
    return price;
  }

  factory ProviderRate.fromJson(Map<String, dynamic> row) {
    final offer = row['offer'] as Map<String, dynamic>?;
    final retrieved =
        DateTime.tryParse(offer?['retrieved_at'] as String? ?? '');
    final expires = DateTime.tryParse(offer?['expires_at'] as String? ?? '');
    final dataSource = offer?['data_source'] as String? ?? 'provider_api';
    // Fail closed even if an older server accidentally returns test prices.
    final isLive = row['status'] == 'match' &&
        {'live', 'cached'}.contains(row['rate_source']) &&
        offer?['is_mock'] == false &&
        retrieved != null &&
        ((row['rate_source'] != 'cached' &&
                dataSource != 'google_hotels_serpapi') ||
            (expires != null && expires.isAfter(DateTime.now())));
    final provider = row['provider'] as String;
    // A listing link can refer to a different room/rate. Priced cards use their own URL.
    final link = isLive
        ? (offer?['external_url'] ?? row['listing_url'])
        : (row['listing_url'] ?? offer?['external_url']);
    Uri? url;
    try {
      url = validateProviderRedirectUrl(link as String? ?? '',
          providerName: provider);
    } on FormatException {
      url = null;
    }
    return ProviderRate(
        provider,
        url == null && link != null
            ? '${row['detail']} The provider link was blocked because its address is not trusted.'
            : offer != null && !isLive
                ? 'No verified live rate was returned. Check the provider website.'
                : row['detail'] as String,
        isLive ? (offer?['price_per_night'] as num?)?.toDouble() : null,
        url,
        isLive ? (offer?['fee_note'] as String?) : null,
        isLive ? retrieved : null,
        row['link_kind'] == 'provider_search'
            ? 'Search on $provider'
            : 'View hotel on $provider',
        currency: offer?['currency'] as String? ?? '',
        taxInclusion: offer?['tax_inclusion'] as String? ?? 'unknown',
        priceBasis: offer?['price_basis'] as String? ?? 'per_room_per_night',
        stayAmount: isLive
            ? (offer?['displayed_stay_amount'] as num?)?.toDouble()
            : null,
        breakdown: isLive
            ? ProviderPriceBreakdown.fromJson(
                offer?['price_breakdown'] as Map<String, dynamic>?)
            : null,
        expires: expires,
        dataSource: dataSource,
        roomName: offer?['room_name'] as String?,
        hasDiscount: offer?['has_discount'] == true,
        bookingLinkKind: offer?['booking_link_kind'] as String? ?? 'property',
        isPropertyLink: row['link_kind'] != 'provider_search',
        conditions:
            (offer?['conditions'] as List? ?? []).whereType<String>().toList(),
        unverifiedFilters: (row['unverified_filters'] as List? ?? [])
            .whereType<String>()
            .map((key) =>
                stayFilterKeys.entries
                    .where((entry) => entry.value == key)
                    .map((entry) => entry.key)
                    .firstOrNull ??
                key.replaceAll('_', ' '))
            .toList(),
        status: row['status'] as String? ?? 'unavailable',
        identityNotice: row['identity_notice'] as String?,
        source: isLive ? row['rate_source'] as String : 'unverified');
  }
}

class ProviderRepository {
  ProviderRepository({http.Client? client}) : _client = client ?? http.Client();
  final http.Client _client;
  void close() => _client.close();

  Future<Uri?> resolvePropertyLink({
    required String provider,
    required String hotelName,
    String? hotelId,
    required DateTime checkin,
    required DateTime checkout,
    required int adults,
    required int rooms,
  }) async {
    final response = await _client
        .post(
            Uri.parse('${AppConfig.apiBaseUrl}/api/v1/provider-links/resolve'),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode({
              'provider': provider,
              'hotel_name': hotelName,
              'hotel_id': hotelId,
              'checkin': checkin.toIso8601String().split('T').first,
              'checkout': checkout.toIso8601String().split('T').first,
              'adults': adults,
              'rooms': rooms,
            }))
        .timeout(const Duration(seconds: 18));
    if (response.statusCode != 200) return null;
    final value = jsonDecode(utf8.decode(response.bodyBytes))['url'];
    if (value is! String) return null;
    return validateProviderRedirectUrl(value, providerName: provider);
  }

  Future<({String? hotelName, List<ProviderRate> rates})> search({
    String? hotelId,
    String? query,
    required DateTime checkin,
    required DateTime checkout,
    required int adults,
    int rooms = 1,
    required Set<String> filters,
    required int? budget,
    bool forceRefresh = false,
  }) async {
    final path = hotelId == null
        ? 'provider-search'
        : 'provider-offers/${Uri.encodeComponent(hotelId)}/search';
    final url = Uri.parse('${AppConfig.apiBaseUrl}/api/v1/$path');
    final response = await _client
        .post(url,
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode({
              if (hotelId == null) 'query': query,
              'source': 'live',
              if (forceRefresh) 'force_refresh': true,
              'checkin': checkin.toIso8601String().split('T').first,
              'checkout': checkout.toIso8601String().split('T').first,
              'adults': adults,
              'rooms': rooms,
              'filters':
                  filters.map((label) => stayFilterKeys[label]!).toList(),
              'max_nightly_myr': budget,
            }))
        .timeout(const Duration(seconds: 60));
    if (response.statusCode != 200) {
      throw StateError(response.statusCode == 422
          ? 'Check the stay dates and nightly budget.'
          : 'Offer comparison is unavailable. Please try again.');
    }
    final payload = jsonDecode(utf8.decode(response.bodyBytes));
    final rows = (hotelId == null ? payload['providers'] : payload) as List;
    final rates = rows
        .map((row) => ProviderRate.fromJson(row as Map<String, dynamic>))
        .toList();
    return (
      hotelName: rows
              .map((row) => row['resolved_hotel_name'])
              .whereType<String>()
              .firstOrNull ??
          (hotelId == null ? payload['hotel_name'] as String? : null),
      rates: rates
    );
  }
}
