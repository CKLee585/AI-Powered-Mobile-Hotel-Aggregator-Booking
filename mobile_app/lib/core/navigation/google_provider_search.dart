import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import '../security/provider_url_validator.dart';

const _channel = MethodChannel('herewego/external_search');

Future<bool> canSearchWithGoogleApp() async {
  if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) return false;
  try {
    return await _channel.invokeMethod<bool>('isGoogleSearchAvailable') ??
        false;
  } on PlatformException {
    return false;
  } on MissingPluginException {
    return false;
  }
}

Uri providerGoogleSearchUri(
    String providerName, String hotelName, String redirectUrl) {
  final uri =
      validateProviderRedirectUrl(redirectUrl, providerName: providerName);
  final name = hotelName.replaceAll(RegExp(r'["\\\x00-\x1F\x7F]'), ' ').trim();
  // This is a site-restricted search, not a direct URL or a booking deep link.
  final query = '${name.isEmpty ? providerName : '"$name"'} site:${uri.host}';
  return Uri.https('www.google.com', '/search', {'q': query});
}

Future<bool> searchProviderWithGoogleApp(
    String providerName, String hotelName, String redirectUrl) async {
  final query = providerGoogleSearchUri(providerName, hotelName, redirectUrl)
      .queryParameters['q']!;
  if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) return false;
  try {
    return await _channel
            .invokeMethod<bool>('searchGoogle', {'query': query}) ??
        false;
  } on PlatformException {
    return false;
  } on MissingPluginException {
    return false;
  }
}
