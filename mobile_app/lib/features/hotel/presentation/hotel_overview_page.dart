import 'package:flutter/material.dart';

import '../../../core/storage/user_library.dart';
import '../../../core/theme/app_theme.dart';
import '../../candidates/domain/hotel_photo_repository.dart';
import '../../search/domain/hotel_candidate.dart';
import 'hotel_photo_header.dart';
import 'provider_comparison.dart';
import 'review_insights_page.dart';

class HotelOverviewArguments {
  const HotelOverviewArguments(
      {required this.hotel, required this.source, this.filters = const {}});

  final HotelCandidate hotel;
  final CandidateSource source;
  final Set<String> filters;
}

class HotelOverviewPage extends StatefulWidget {
  const HotelOverviewPage({
    super.key,
    required this.arguments,
    this.photoRepository,
  });

  final HotelOverviewArguments arguments;
  final HotelPhotoRepository? photoRepository;

  @override
  State<HotelOverviewPage> createState() => _HotelOverviewPageState();
}

class _HotelOverviewPageState extends State<HotelOverviewPage> {
  var _tab = 0;
  var _reviewsOpened = false;

  HotelOverviewArguments get arguments => widget.arguments;
  HotelPhotoRepository? get photoRepository => widget.photoRepository;

  @override
  Widget build(BuildContext context) {
    final hotel = arguments.hotel;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Hotel overview'),
        actions: [
          ListenableBuilder(
            listenable: UserLibrary.instance,
            builder: (context, _) {
              final saved = UserLibrary.instance.isSaved(hotel.id);
              return IconButton(
                tooltip: saved ? 'Remove from saved' : 'Save hotel',
                onPressed: () => UserLibrary.instance.toggleSaved(LibraryHotel(
                  id: hotel.id,
                  name: hotel.name,
                  address: hotel.address,
                  rating: hotel.rating,
                )),
                icon: Icon(
                  saved ? Icons.favorite : Icons.favorite_border,
                  color: saved ? AppTheme.coral : null,
                ),
              );
            },
          ),
        ],
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
          children: [
            HotelPhotoHeader(
              hotelId: hotel.id,
              hotelName: hotel.name,
              repository: photoRepository,
            ),
            const SizedBox(height: 20),
            Text(hotel.name, style: Theme.of(context).textTheme.headlineSmall),
            const SizedBox(height: 6),
            Text(hotel.address, style: Theme.of(context).textTheme.bodyLarge),
            const SizedBox(height: 12),
            Row(
              children: [
                const Icon(Icons.star, color: Color(0xFFE09F1F)),
                const SizedBox(width: 6),
                Text(
                  hotel.rating > 0
                      ? hotel.rating.toStringAsFixed(1)
                      : 'Not rated',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(width: 12),
                Expanded(
                    child: Text('Confirmed from ${arguments.source.label}')),
              ],
            ),
            const SizedBox(height: 24),
            SegmentedButton<int>(
              showSelectedIcon: false,
              segments: const [
                ButtonSegment(
                  value: 0,
                  icon: Icon(Icons.payments_outlined),
                  label: Text('Compare Offers'),
                ),
                ButtonSegment(
                  value: 1,
                  icon: Icon(Icons.rate_review_outlined),
                  label: Text('AI Review Insights'),
                ),
              ],
              selected: {_tab},
              onSelectionChanged: (value) => setState(() {
                _tab = value.first;
                if (_tab == 1) _reviewsOpened = true;
              }),
            ),
            const SizedBox(height: 16),
            Visibility(
              visible: _tab == 0,
              maintainState: true,
              child: ProviderComparison(
                  hotelId: hotel.id,
                  hotelName: hotel.name,
                  address: hotel.address,
                  initialFilters: arguments.filters),
            ),
            if (_reviewsOpened)
              Visibility(
                visible: _tab == 1,
                maintainState: true,
                child: ReviewInsightsContent(
                    hotelId: hotel.id,
                    hotelName: hotel.name,
                    address: hotel.address,
                    rating: hotel.rating),
              ),
          ],
        ),
      ),
    );
  }
}
