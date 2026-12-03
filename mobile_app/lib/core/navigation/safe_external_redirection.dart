import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../security/provider_url_validator.dart';
import 'google_provider_search.dart';

enum _Destination { website, googleSearch }

Future<void> showSafeRedirectionDialog(BuildContext context,
    String providerName, String hotelName, String redirectUrl,
    {bool propertyLinkAvailable = true,
    String? quoteSummary,
    DateTime? quoteExpiresAt}) async {
  final Uri uri;
  try {
    uri = validateProviderRedirectUrl(redirectUrl, providerName: providerName);
  } on FormatException catch (error) {
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(error.message)));
    return;
  }

  final googleAvailable = await canSearchWithGoogleApp();
  if (!context.mounted) return;
  final destination = await showDialog<_Destination>(
      context: context,
      builder: (dialogContext) => AlertDialog(
            icon: const Icon(Icons.open_in_new),
            title: Text('Continue to $providerName?'),
            content: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(hotelName,
                      style: const TextStyle(fontWeight: FontWeight.w600)),
                  if (quoteSummary != null) ...[
                    const SizedBox(height: 12),
                    Text(quoteSummary, key: const ValueKey('redirect-quote')),
                  ],
                  const SizedBox(height: 12),
                  Text('You are leaving herewego to complete your reservation '
                      'on $providerName. Prices update in real time on the '
                      'provider website and may differ from the snapshot shown '
                      'here. Check the hotel, dates, guests and final price '
                      'before booking.'),
                  const SizedBox(height: 12),
                  const Text('This prototype does not process payments, create '
                      'reservations or handle cancellations.'),
                  const SizedBox(height: 12),
                  Text(uri.host, style: Theme.of(context).textTheme.bodySmall),
                  if (!propertyLinkAvailable) ...[
                    const SizedBox(height: 12),
                    const Text('A matching property link is not available. '
                        'Search results will keep this hotel name instead of '
                        'opening an empty provider page.'),
                  ],
                  if (googleAvailable || !propertyLinkAvailable) ...[
                    const SizedBox(height: 12),
                    const Text('Google opens search results for this hotel on '
                        'the provider website. Dates and guests must be entered '
                        'again there. This search does not preserve the quoted '
                        'room, promotion or price.'),
                  ],
                ],
              ),
            ),
            actions: [
              TextButton(
                  onPressed: () => Navigator.of(dialogContext).pop(),
                  child: const Text('Cancel')),
              if (quoteSummary != null && propertyLinkAvailable)
                FilledButton.icon(
                    onPressed: () =>
                        Navigator.of(dialogContext).pop(_Destination.website),
                    icon: const Icon(Icons.open_in_new),
                    label: const Text('Open website'))
              else
                OutlinedButton.icon(
                    onPressed: propertyLinkAvailable
                        ? () => Navigator.of(dialogContext)
                            .pop(_Destination.website)
                        : null,
                    icon: const Icon(Icons.open_in_new),
                    label: const Text('Open website')),
              if (googleAvailable || !propertyLinkAvailable)
                if (quoteSummary != null && propertyLinkAvailable)
                  OutlinedButton.icon(
                      onPressed: () => Navigator.of(dialogContext)
                          .pop(_Destination.googleSearch),
                      icon: const Icon(Icons.search),
                      label: const Text('Search with Google'))
                else
                  FilledButton.icon(
                      onPressed: () => Navigator.of(dialogContext)
                          .pop(_Destination.googleSearch),
                      icon: const Icon(Icons.search),
                      label: const Text('Search with Google')),
            ],
          ));
  if (destination == null || !context.mounted) return;
  if (quoteExpiresAt != null && !quoteExpiresAt.isAfter(DateTime.now())) {
    ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
        content: Text(
            'This quote has expired. Refresh hotel prices before continuing.')));
    return;
  }
  if (destination == _Destination.googleSearch) {
    var launched = false;
    try {
      launched = googleAvailable
          ? await searchProviderWithGoogleApp(
              providerName, hotelName, uri.toString())
          : await launchUrl(
              providerGoogleSearchUri(providerName, hotelName, uri.toString()),
              mode: LaunchMode.externalApplication);
    } catch (_) {
      // Report an unavailable external handler without losing the hotel context.
    }
    if (!launched && context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Google search could not open. Enable a browser or '
              'the Google app in Android settings.')));
    }
    return;
  }
  try {
    // HTTPS app links let Android select a verified native app or a browser.
    // No untrusted custom schemes or embedded checkout view.
    if (await launchUrl(uri, mode: LaunchMode.externalApplication)) return;
  } catch (_) {
    // A device may have no enabled app/browser handler for HTTPS.
  }
  if (context.mounted) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text('Could not open $providerName. Enable a browser or the '
            'provider app, then try again.')));
  }
}
