import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import '../../../core/config/app_config.dart';
import '../../../core/theme/app_theme.dart';

/// Full-screen wrapper kept for existing callers and tests.
class ReviewInsightsPage extends StatelessWidget {
  const ReviewInsightsPage(
      {super.key, required this.hotelId, required this.hotelName, this.client});
  final String hotelId, hotelName;
  final http.Client? client;

  @override
  Widget build(BuildContext context) => Scaffold(
      appBar: AppBar(title: const Text('Review insights')),
      body: SafeArea(
          child: ListView(padding: const EdgeInsets.all(16), children: [
        Text(hotelName, style: Theme.of(context).textTheme.headlineSmall),
        const SizedBox(height: 12),
        ReviewInsightsContent(
            hotelId: hotelId, hotelName: hotelName, client: client),
      ])));
}

/// The review-insight loading and evidence logic, usable inside a tab.
class ReviewInsightsContent extends StatefulWidget {
  const ReviewInsightsContent(
      {super.key, required this.hotelId, required this.hotelName, this.client});
  final String hotelId, hotelName;
  final http.Client? client;
  @override
  State<ReviewInsightsContent> createState() => _ReviewInsightsState();
}

class _ReviewInsightsState extends State<ReviewInsightsContent> {
  late final client = widget.client ?? http.Client();
  late Future<Map<String, dynamic>> result = load();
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
              ]);
        }
        final groups = snapshot.data!['groups'] as List;
        return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Traceable AI Review Intelligence',
              style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 4),
          const Text(
              'Based on English excerpts from up to five Google Places reviews.'),
          for (final polarity in ['positive', 'negative'])
            _section(context, polarity, groups),
        ]);
      });

  Widget _section(BuildContext context, String polarity, List groups) {
    final positive = polarity == 'positive';
    final accent = positive ? AppTheme.green : AppTheme.coral;
    final matches = groups.where((g) => g['polarity'] == polarity).toList();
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
                  for (final e in g['evidence'])
                    ListTile(
                        title: Text(e['quote']),
                        subtitle: Text(
                            "${e['author']} · Google Places\nReview ID: ${e['review_id']}"))
                ]),
          ),
      ]),
    );
  }
}
