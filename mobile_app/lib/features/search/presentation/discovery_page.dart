import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../../../app/app.dart';
import '../../../core/session/app_session.dart';
import '../../../core/storage/user_library.dart';
import '../../../core/theme/app_theme.dart';
import '../../candidates/domain/hotel_photo_repository.dart';
import '../../library/presentation/saved_history_page.dart';
import '../../candidates/presentation/candidate_confirmation_page.dart';
import '../domain/hotel_repository.dart';
import '../domain/stay_filters.dart';

class DiscoveryPage extends StatefulWidget {
  const DiscoveryPage({
    super.key,
    required this.repository,
    this.photoRepository,
  });

  final HotelRepository repository;
  final HotelPhotoRepository? photoRepository;

  @override
  State<DiscoveryPage> createState() => _DiscoveryPageState();
}

class _DiscoveryPageState extends State<DiscoveryPage> {
  final _searchController = TextEditingController();
  final _selectedFilters = <String>{};
  bool _isSearching = false;

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _search() async {
    if (_isSearching) return;

    final query = _searchController.text.trim();
    if (query.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Enter a hotel name, destination, or keyword.'),
        ),
      );
      return;
    }

    FocusManager.instance.primaryFocus?.unfocus();
    setState(() => _isSearching = true);
    try {
      final candidates = await widget.repository.searchHotels(query);
      if (!mounted) return;
      setState(() => _isSearching = false);

      if (candidates.isEmpty) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text(
              'No matching hotel found. Try another name or destination.',
            ),
          ),
        );
        return;
      }

      await Navigator.of(context).pushNamed(
        AppRoutes.candidates,
        arguments: CandidatePageArguments.text(
          query: query,
          candidates: candidates,
          filters: Set.of(_selectedFilters),
        ),
      );
    } on HotelRepositoryException catch (error) {
      if (!mounted) return;
      setState(() => _isSearching = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(error.userMessage)),
      );
    } catch (_) {
      if (!mounted) return;
      setState(() => _isSearching = false);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('The hotel search could not be completed.'),
        ),
      );
    }
  }

  void _openCameraSearch() {
    if (kIsWeb) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Google Cloud Vision camera scanning is available in the Android app. Text search remains available in this browser.',
          ),
        ),
      );
      return;
    }
    Navigator.of(context)
        .pushNamed(AppRoutes.cameraSearch, arguments: Set.of(_selectedFilters));
  }

  static const _filterIcons = <String, IconData>{
    'Clean rooms': Icons.cleaning_services_outlined,
    'Quiet rooms': Icons.volume_off_outlined,
    'Family-friendly': Icons.family_restroom,
    'Safety/Secure': Icons.shield_outlined,
    'Non-smoking': Icons.smoke_free,
    'Budget-friendly': Icons.savings_outlined,
    'Free Wi-Fi': Icons.wifi,
  };

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Image.asset(
              'assets/images/herewego_mark.png',
              key: const Key('appBarLogo'),
              height: 28,
              width: 28,
              fit: BoxFit.contain,
              semanticLabel: 'herewego logo',
            ),
            const SizedBox(width: 8),
            const Text(
              'herewego',
              style: TextStyle(fontWeight: FontWeight.w800),
            ),
          ],
        ),
      ),
      body: SafeArea(
        child: ListView(
          keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
          children: [
            ListenableBuilder(
              listenable: AppSession.instance,
              builder: (context, _) => Text(
                AppSession.instance.signedIn &&
                        AppSession.instance.displayName != 'Guest'
                    ? 'Where to next, ${AppSession.instance.firstName}?'
                    : 'Where to next?',
                style: Theme.of(context).textTheme.headlineSmall,
              ),
            ),
            const SizedBox(height: 16),
            TextField(
              key: const Key('hotelSearchField'),
              controller: _searchController,
              textInputAction: TextInputAction.search,
              onSubmitted: (_) => _search(),
              decoration: InputDecoration(
                hintText: 'Search hotel name, city, or landmark...',
                prefixIcon: const Icon(Icons.search),
                suffixIcon: Padding(
                  padding: const EdgeInsets.all(6),
                  child: IconButton.filled(
                    tooltip: 'Open camera-assisted search',
                    onPressed: _openCameraSearch,
                    icon: const Icon(Icons.photo_camera, size: 20),
                  ),
                ),
              ),
            ),
            const SizedBox(height: 12),
            FilledButton.icon(
              key: const Key('searchHotelsButton'),
              onPressed: _isSearching ? null : _search,
              icon: _isSearching
                  ? const SizedBox.square(
                      dimension: 18,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        color: Colors.white,
                      ),
                    )
                  : const Icon(Icons.manage_search),
              label: Text(_isSearching ? 'Searching...' : 'Search hotels'),
            ),
            const SizedBox(height: 28),
            Text(
              'Stay-quality filters',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: stayFilterKeys.keys.map((filter) {
                final selected = _selectedFilters.contains(filter);
                return FilterChip(
                  avatar: Icon(
                    _filterIcons[filter] ?? Icons.check_circle_outline,
                    size: 18,
                    color: selected ? Colors.white : AppTheme.brandBlue,
                  ),
                  label: Text(filter),
                  selected: selected,
                  onSelected: (value) {
                    setState(() {
                      if (value) {
                        _selectedFilters.add(filter);
                      } else {
                        _selectedFilters.remove(filter);
                      }
                    });
                  },
                );
              }).toList(growable: false),
            ),
            ListenableBuilder(
              listenable: UserLibrary.instance,
              builder: (context, _) {
                final recent = UserLibrary.instance.recent;
                if (recent.isEmpty) return const SizedBox.shrink();
                return _RecentComparisons(
                  hotels: recent,
                  filters: _selectedFilters,
                  photoRepository: widget.photoRepository,
                );
              },
            ),
            const SizedBox(height: 28),
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: AppTheme.softBlue,
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: const Color(0xFFD6DAEE)),
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(Icons.auto_awesome, color: AppTheme.brandBlue),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'How herewego helps',
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        const SizedBox(height: 4),
                        Text(
                          'Identify a hotel by text or camera, compare provider offers and check review evidence. Booking and payment stay with the provider.',
                          style: Theme.of(context).textTheme.bodyMedium,
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _RecentComparisons extends StatelessWidget {
  const _RecentComparisons({
    required this.hotels,
    required this.filters,
    this.photoRepository,
  });

  final List<LibraryHotel> hotels;
  final Set<String> filters;
  final HotelPhotoRepository? photoRepository;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const SizedBox(height: 28),
        Text('Recent Comparisons',
            style: Theme.of(context).textTheme.titleMedium),
        const SizedBox(height: 12),
        SizedBox(
          height: 196,
          child: ListView.separated(
            scrollDirection: Axis.horizontal,
            itemCount: hotels.length,
            separatorBuilder: (_, __) => const SizedBox(width: 12),
            itemBuilder: (context, i) {
              final hotel = hotels[i];
              return SizedBox(
                width: 220,
                child: Card(
                  clipBehavior: Clip.antiAlias,
                  child: InkWell(
                    onTap: () => openLibraryHotel(context, hotel,
                        filters: Set.of(filters)),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        HotelPhotoThumbnail(
                          hotelId: hotel.id,
                          hotelName: hotel.name,
                          width: double.infinity,
                          height: 84,
                          iconSize: 32,
                          photoRepository: photoRepository,
                        ),
                        Padding(
                          padding: const EdgeInsets.all(12),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(hotel.name,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style:
                                      Theme.of(context).textTheme.titleMedium),
                              const SizedBox(height: 4),
                              Row(children: [
                                const Icon(Icons.star,
                                    size: 14, color: Color(0xFFE09F1F)),
                                const SizedBox(width: 4),
                                Text(hotel.rating > 0
                                    ? hotel.rating.toStringAsFixed(1)
                                    : 'Not rated'),
                              ]),
                              const SizedBox(height: 2),
                              Text(hotel.address,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(fontSize: 12)),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              );
            },
          ),
        ),
      ],
    );
  }
}
