import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../../../app/app.dart';
import '../../../core/theme/app_theme.dart';
import '../../candidates/presentation/candidate_confirmation_page.dart';
import '../domain/hotel_repository.dart';
import '../domain/stay_filters.dart';

class DiscoveryPage extends StatefulWidget {
  const DiscoveryPage({super.key, required this.repository});

  final HotelRepository repository;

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
        title: const Text(
          'herewego',
          style: TextStyle(fontWeight: FontWeight.w800),
        ),
      ),
      body: SafeArea(
        child: ListView(
          keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
          children: [
            Text(
              'Where to next?',
              style: Theme.of(context).textTheme.headlineSmall,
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
