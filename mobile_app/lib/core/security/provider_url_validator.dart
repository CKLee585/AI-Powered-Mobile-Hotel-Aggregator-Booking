const trustedProviderHosts = <String, Set<String>>{
  'Agoda': {'agoda.com', 'www.agoda.com'},
  'Booking.com': {'booking.com', 'www.booking.com'},
  'Trip.com': {'trip.com', 'www.trip.com'},
};

/// Exact HTTPS hosts only. Also prevents a provider label hiding another OTA.
Uri validateProviderRedirectUrl(String redirectUrl, {String? providerName}) {
  final uri = Uri.tryParse(redirectUrl);
  final hosts = providerName == null
      ? trustedProviderHosts.values.expand((hosts) => hosts).toSet()
      : trustedProviderHosts[providerName] ?? <String>{};
  if (uri == null ||
      !RegExp(r'^https://(?:www\.)?(?:agoda|booking|trip)\.com(?::443)?(?:[/?#]|$)',
              caseSensitive: false)
          .hasMatch(redirectUrl) ||
      RegExp(r'[\x00-\x20\x7f\\]').hasMatch(redirectUrl) ||
      uri.scheme != 'https' ||
      !hosts.contains(uri.host) ||
      uri.userInfo.isNotEmpty ||
      uri.port != 443 ||
      !{uri.host, '${uri.host}:443'}.contains(uri.authority.toLowerCase())) {
    throw const FormatException(
        'This link was blocked. Only trusted HTTPS links to Agoda, '
        'Booking.com and Trip.com are allowed.');
  }
  return uri;
}
