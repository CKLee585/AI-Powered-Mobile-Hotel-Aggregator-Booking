import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import '../../../core/config/app_config.dart';
import '../../../core/navigation/safe_external_redirection.dart';
import '../../../core/theme/app_theme.dart';
import '../data/provider_repository.dart';
import '../domain/provider_website_links.dart';

/// Full-screen wrapper kept for existing callers and tests.
class ReviewInsightsPage extends StatelessWidget {
  const ReviewInsightsPage({
    super.key,
    required this.hotelId,
    required this.hotelName,
    this.address = '',
    this.client,
  });
  final String hotelId, hotelName, address;
  final http.Client? client;

  @override
  Widget build(BuildContext context) => Scaffold(
      appBar: AppBar(title: const Text('Review insights')),
      body: SafeArea(
          child: ListView(padding: const EdgeInsets.all(16), children: [
        Text(hotelName, style: Theme.of(context).textTheme.headlineSmall),
        const SizedBox(height: 12),
        ReviewInsightsContent(
            hotelId: hotelId,
            hotelName: hotelName,
            address: address,
            client: client),
      ])));
}

/// The review-insight loading and evidence logic, usable inside a tab.
class ReviewInsightsContent extends StatefulWidget {
  const ReviewInsightsContent({
    super.key,
    required this.hotelId,
    required this.hotelName,
    this.address = '',
    this.client,
    this.rating = 0,
  });
  final String hotelId, hotelName, address;
  final http.Client? client;

  /// Source (Google Places) rating shown beside the analysed-review count.
  final double rating;
  @override
  State<ReviewInsightsContent> createState() => _ReviewInsightsState();
}

class _ReviewInsightsState extends State<ReviewInsightsContent> {
  late final client = widget.client ?? http.Client();
  late final _providerRepo = ProviderRepository(client: client);
  late Future<Map<String, dynamic>> result = load();
  String _aspect = 'all';
  String? _openingProvider;
  Future<Map<String, dynamic>> load() async {
    final uri = Uri.parse(AppConfig.apiBaseUrl).replace(pathSegments: [
      'api',
      'v1',
      'hotels',
      widget.hotelId,
      'review-insights'
    ]);
    final response = await client.get(uri).timeout(const Duration(seconds: 45));
    if (response.statusCode != 200) throw StateError('Unavailable');
    return jsonDecode(utf8.decode(response.bodyBytes)) as Map<String, dynamic>;
  }

  @override
  void dispose() {
    if (widget.client == null) client.close();
    super.dispose();
  }

  static const _aspectLabels = {
    'value': 'Price / value',
    'noise': 'Noise level',
    'service': 'Staff / service',
    'safety': 'Safety',
    'location': 'Location',
    'cleanliness': 'Cleanliness'
  };

  @override
  Widget build(BuildContext context) => FutureBuilder<Map<String, dynamic>>(
      future: result,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const LinearProgressIndicator();
        }
        final status = snapshot.data?['status'];
        if (status != 'ready') {
          return Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(switch (status) {
                  'model_unavailable' =>
                    'AI review analysis is not available yet.',
                  'empty' =>
                    'No English review excerpts are available for this hotel.',
                  _ => 'Hotel reviews could not be loaded.',
                }),
                TextButton(
                    onPressed: () => setState(() => result = load()),
                    child: const Text('Retry')),
                _platformReviewLinks(context),
              ]);
        }
        final groups = snapshot.data!['groups'] as List;
        return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Traceable AI Review Intelligence',
              style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 4),
          const Text(
              'Based on English excerpts from up to five Google Places reviews.'),
          const SizedBox(height: 12),
          _summaryCard(groups),
          const SizedBox(height: 12),
          _aspectChips(groups),
          for (final polarity in ['positive', 'negative'])
            _section(context, polarity, groups),
          _platformReviewLinks(context),
        ]);
      });

  Future<void> _openPlatformReviews(ProviderWebsiteLink website) async {
    if (_openingProvider != null) return;
    setState(() => _openingProvider = website.provider);
    final today = DateUtils.dateOnly(DateTime.now());
    final checkin = today.add(const Duration(days: 1));
    final checkout = today.add(const Duration(days: 2));
    var destination = website.url;
    var matched = false;
    try {
      final resolved = await _providerRepo.resolvePropertyLink(
        provider: website.provider,
        hotelName: widget.hotelName,
        hotelId: widget.hotelId,
        checkin: checkin,
        checkout: checkout,
        adults: 2,
        rooms: 1,
      );
      if (resolved != null) {
        destination = resolved;
        matched = true;
      }
    } catch (_) {
      // Keep the validated hotel-name search link if property resolution fails.
    } finally {
      if (mounted) setState(() => _openingProvider = null);
    }
    if (!mounted) return;
    await showSafeRedirectionDialog(
      context,
      website.provider,
      widget.hotelName,
      destination.toString(),
      propertyLinkAvailable: matched,
    );
  }

  Widget _platformReviewLinks(BuildContext context) {
    final today = DateUtils.dateOnly(DateTime.now());
    final websites = buildProviderWebsiteLinks(
      hotelName: widget.hotelName,
      address: widget.address,
      checkin: today.add(const Duration(days: 1)),
      checkout: today.add(const Duration(days: 2)),
      adults: 2,
      rooms: 1,
    );
    return Padding(
      padding: const EdgeInsets.only(top: 24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Read more guest reviews',
              style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 4),
          const Text(
              'Open this hotel on Booking.com, Agoda, or Trip.com to inspect '
              'additional real guest comments on each platform.'),
          const SizedBox(height: 10),
          for (final website in websites)
            Card(
              margin: const EdgeInsets.only(bottom: 8),
              child: ListTile(
                key: ValueKey('review-link-${website.provider}'),
                leading: const Icon(Icons.reviews_outlined,
                    color: AppTheme.brandBlue),
                title: Text(website.provider,
                    style: const TextStyle(
                        fontWeight: FontWeight.w700, color: AppTheme.navy)),
                subtitle: Text('Read guest reviews on ${website.provider}'),
                trailing: _openingProvider == website.provider
                    ? const SizedBox.square(
                        dimension: 20,
                        child: CircularProgressIndicator(strokeWidth: 2))
                    : const Icon(Icons.open_in_new, size: 18),
                onTap: _openingProvider != null
                    ? null
                    : () => _openPlatformReviews(website),
              ),
            ),
        ],
      ),
    );
  }

  int _reviewCount(List groups) => {
        for (final g in groups)
          for (final e in g['evidence']) e['review_id']
      }.length;

  Widget _summaryCard(List groups) {
    final reviews = _reviewCount(groups);
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: AppTheme.navy,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(
          widget.rating > 0 ? widget.rating.toStringAsFixed(1) : 'No rating',
          style: const TextStyle(
              color: Colors.white, fontSize: 34, fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: 4),
        const Text('Google Places rating',
            style: TextStyle(color: Colors.white, fontWeight: FontWeight.w600)),
        const SizedBox(height: 6),
        Text(
          'AI grouped excerpts from $reviews review${reviews == 1 ? '' : 's'} '
          'into ${groups.length} pattern${groups.length == 1 ? '' : 's'}. '
          'Source: Google Places.',
          style: const TextStyle(color: Color(0xFFBCCCDC), fontSize: 12),
        ),
      ]),
    );
  }

  Widget _aspectChips(List groups) {
    final aspects = <String>{for (final g in groups) '${g['aspect']}'};
    if (aspects.length < 2) return const SizedBox.shrink();
    return Wrap(spacing: 8, runSpacing: 8, children: [
      ChoiceChip(
        label: const Text('All'),
        selected: _aspect == 'all',
        onSelected: (_) => setState(() => _aspect = 'all'),
      ),
      for (final a in aspects)
        ChoiceChip(
          label: Text(_aspectLabels[a] ?? a),
          selected: _aspect == a,
          onSelected: (_) => setState(() => _aspect = a),
        ),
    ]);
  }

  void _showEvidenceSheet(String title, List evidence) {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (ctx) => DraggableScrollableSheet(
        expand: false,
        initialChildSize: 0.6,
        maxChildSize: 0.9,
        builder: (ctx, controller) => ListView(
          controller: controller,
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
          children: [
            Text('Evidence for: $title',
                style: Theme.of(ctx).textTheme.titleLarge),
            const SizedBox(height: 4),
            const Text('Raw quotes taken directly from the source reviews.'),
            const SizedBox(height: 12),
            for (final e in evidence)
              Card(
                margin: const EdgeInsets.only(bottom: 10),
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('${e['author']} · Google Places',
                            style: const TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w700,
                                color: AppTheme.navy)),
                        const SizedBox(height: 6),
                        Text('"${e['quote']}"'),
                      ]),
                ),
              ),
          ],
        ),
      ),
    );
  }

  Widget _section(BuildContext context, String polarity, List groups) {
    final positive = polarity == 'positive';
    final accent = positive ? AppTheme.green : AppTheme.coral;
    final matches = groups
        .where((g) =>
            g['polarity'] == polarity &&
            (_aspect == 'all' || g['aspect'] == _aspect))
        .toList();
    return Container(
      margin: const EdgeInsets.only(top: 20),
      padding: const EdgeInsets.fromLTRB(14, 14, 14, 6),
      decoration: BoxDecoration(
        color: accent.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(16),
        border: Border(left: BorderSide(color: accent, width: 4)),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Icon(
              positive
                  ? Icons.thumb_up_alt_outlined
                  : Icons.thumb_down_alt_outlined,
              color: accent,
              size: 20),
          const SizedBox(width: 8),
          Expanded(
              child: Text(
                  positive
                      ? 'What Guests Consistently Praise (Pros)'
                      : 'What Guests Complain About (Cons & Trade-offs)',
                  style: Theme.of(context).textTheme.titleMedium)),
        ]),
        const SizedBox(height: 10),
        if (matches.isEmpty)
          const Padding(
              padding: EdgeInsets.only(bottom: 8),
              child: Text('None identified in these reviews.')),
        for (final g in matches)
          Card(
            margin: const EdgeInsets.only(bottom: 8),
            child: ExpansionTile(
                shape: const Border(),
                collapsedShape: const Border(),
                title: Text(_aspectLabels[g['aspect']] ?? 'Other'),
                subtitle: Text(
                    "View Review Evidence (Supported by ${g['count']} review${g['count'] == 1 ? '' : 's'})",
                    style: const TextStyle(color: AppTheme.brandBlue)),
                children: [
                  Align(
                    alignment: Alignment.centerLeft,
                    child: TextButton.icon(
                      onPressed: () => _showEvidenceSheet(
                          _aspectLabels[g['aspect']] ?? 'Other',
                          g['evidence'] as List),
                      icon: const Icon(Icons.open_in_full, size: 16),
                      label: const Text('Open evidence sheet'),
                    ),
                  ),
                  for (final e in g['evidence'])
                    ListTile(
                        title: Text('${e['author']} · Google Places',
                            style: const TextStyle(
                                fontSize: 13,
                                fontWeight: FontWeight.w700,
                                color: AppTheme.navy)),
                        subtitle: Padding(
                          padding: const EdgeInsets.only(top: 4),
                          child: Text(e['quote']),
                        ))
                ]),
          ),
      ]),
    );
  }
}
