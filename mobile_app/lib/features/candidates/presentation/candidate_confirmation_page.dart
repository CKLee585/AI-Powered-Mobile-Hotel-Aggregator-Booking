import 'dart:typed_data';

import 'package:flutter/material.dart';

import '../../../app/app.dart';
import '../../../core/storage/user_library.dart';
import '../../../core/theme/app_theme.dart';
import '../../hotel/presentation/hotel_overview_page.dart';
import '../../search/domain/hotel_candidate.dart';
import '../domain/hotel_photo.dart';
import '../domain/hotel_photo_repository.dart';

class CandidatePageArguments {
  const CandidatePageArguments({
    required this.source,
    required this.candidates,
    required this.inputDescription,
    this.detectedClues = const [],
    this.filters = const {},
    this.recognitionSource = 'not_used',
    this.detectedLocation,
    this.detectedRegionCode,
    this.locationEvidenceSource = 'not_detected',
    this.scannedImageBytes,
  });

  factory CandidatePageArguments.text({
    required String query,
    required List<HotelCandidate> candidates,
    Set<String> filters = const {},
  }) {
    return CandidatePageArguments(
      source: CandidateSource.text,
      filters: filters,
      candidates: candidates,
      inputDescription: 'Search: "$query"',
    );
  }

  factory CandidatePageArguments.image({
    required CandidateSource source,
    required List<HotelCandidate> candidates,
    required List<String> detectedClues,
    required String recognitionSource,
    Set<String> filters = const {},
    String? detectedLocation,
    String? detectedRegionCode,
    String locationEvidenceSource = 'not_detected',
    Uint8List? scannedImageBytes,
  }) {
    return CandidatePageArguments(
      source: source,
      filters: filters,
      candidates: candidates,
      inputDescription: 'Ranked from the selected ${source.label}',
      detectedClues: detectedClues,
      recognitionSource: recognitionSource,
      detectedLocation: detectedLocation,
      detectedRegionCode: detectedRegionCode,
      locationEvidenceSource: locationEvidenceSource,
      scannedImageBytes: scannedImageBytes,
    );
  }

  final CandidateSource source;
  final Set<String> filters;
  final List<HotelCandidate> candidates;
  final String inputDescription;
  final List<String> detectedClues;
  final String recognitionSource;
  final String? detectedLocation;
  final String? detectedRegionCode;
  final String locationEvidenceSource;

  /// Optional in-memory copy of the just-scanned photo for visual side-by-side
  /// confirmation; never written to device storage or database.
  final Uint8List? scannedImageBytes;
}

class CandidateConfirmationPage extends StatelessWidget {
  const CandidateConfirmationPage({
    super.key,
    required this.arguments,
    this.photoRepository,
  });

  final CandidatePageArguments arguments;
  final HotelPhotoRepository? photoRepository;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Confirm hotel')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
          children: [
            Text(
              arguments.candidates.length == 3
                  ? 'Top 3 ranked candidates'
                  : '${arguments.candidates.length} possible hotel ${arguments.candidates.length == 1 ? 'match' : 'matches'}',
              style: Theme.of(context).textTheme.headlineSmall,
            ),
            const SizedBox(height: 8),
            Text(
              arguments.inputDescription,
              style: Theme.of(context).textTheme.bodyMedium,
            ),
            if (arguments.detectedClues.isNotEmpty ||
                (arguments.scannedImageBytes != null &&
                    arguments.scannedImageBytes!.isNotEmpty)) ...[
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: AppTheme.softBlue,
                  borderRadius: BorderRadius.circular(16),
                ),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (arguments.scannedImageBytes != null &&
                        arguments.scannedImageBytes!.isNotEmpty) ...[
                      ClipRRect(
                        borderRadius: BorderRadius.circular(12),
                        child: Image.memory(
                          arguments.scannedImageBytes!,
                          key: const Key('scannedImagePreview'),
                          width: 82,
                          height: 82,
                          fit: BoxFit.cover,
                          semanticLabel: 'Your scanned hotel image',
                          errorBuilder: (_, __, ___) => const SizedBox.shrink(),
                        ),
                      ),
                      const SizedBox(width: 12),
                    ],
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text(
                            'Possible clues from Google Cloud Vision',
                            style: TextStyle(fontWeight: FontWeight.w700),
                          ),
                          if (arguments.detectedLocation != null) ...[
                            const SizedBox(height: 6),
                            Row(
                              children: [
                                const Icon(Icons.location_on_outlined,
                                    size: 18),
                                const SizedBox(width: 4),
                                Expanded(
                                  child: Text(
                                    'Possible location: ${arguments.detectedLocation}',
                                    style: const TextStyle(
                                        fontWeight: FontWeight.w700),
                                  ),
                                ),
                              ],
                            ),
                          ],
                          if (arguments.detectedClues.isNotEmpty) ...[
                            const SizedBox(height: 6),
                            Text(arguments.detectedClues.take(6).join('  |  ')),
                          ],
                          const SizedBox(height: 6),
                          const Text(
                            'Image clues may be incomplete or incorrect. Similarity scores are not a guarantee of hotel identity.',
                            style: TextStyle(fontSize: 12),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ],
            const SizedBox(height: 8),
            Text(
              'Confirm the intended hotel before provider and review data are loaded.',
              style: Theme.of(context).textTheme.bodyLarge,
            ),
            const SizedBox(height: 20),
            for (var index = 0;
                index < arguments.candidates.length;
                index++) ...[
              _CandidateCard(
                rank: index + 1,
                candidate: arguments.candidates[index],
                photoRepository: photoRepository,
                onConfirm: () {
                  final hotel = arguments.candidates[index];
                  UserLibrary.instance.addRecent(LibraryHotel(
                    id: hotel.id,
                    name: hotel.name,
                    address: hotel.address,
                    rating: hotel.rating,
                  ));
                  Navigator.of(context).pushNamed(
                    AppRoutes.hotelOverview,
                    arguments: HotelOverviewArguments(
                      hotel: hotel,
                      source: arguments.source,
                      filters: arguments.filters,
                    ),
                  );
                },
              ),
              if (index < arguments.candidates.length - 1)
                const SizedBox(height: 12),
            ],
          ],
        ),
      ),
    );
  }
}

class _CandidateCard extends StatelessWidget {
  const _CandidateCard({
    required this.rank,
    required this.candidate,
    required this.photoRepository,
    required this.onConfirm,
  });

  final int rank;
  final HotelCandidate candidate;
  final HotelPhotoRepository? photoRepository;
  final VoidCallback onConfirm;

  @override
  Widget build(BuildContext context) {
    final percentage = (candidate.matchConfidence * 100).round();
    final confidenceColor = percentage >= 85
        ? AppTheme.green
        : percentage >= 70
            ? const Color(0xFF9A6700)
            : const Color(0xFF627D98);

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _HotelThumbnail(
                  hotelId: candidate.id,
                  hotelName: candidate.name,
                  repository: photoRepository,
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '$rank. ${candidate.name}',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      const SizedBox(height: 4),
                      Text(
                        candidate.address,
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          Icon(
                            candidate.rating > 0
                                ? Icons.star
                                : Icons.star_outline,
                            size: 18,
                            color: Color(0xFFE09F1F),
                          ),
                          const SizedBox(width: 4),
                          Text(candidate.rating > 0
                              ? candidate.rating.toStringAsFixed(1)
                              : 'Not rated'),
                        ],
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 12,
              runSpacing: 8,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 12,
                    vertical: 6,
                  ),
                  decoration: ShapeDecoration(
                    color: confidenceColor.withValues(alpha: 0.12),
                    shape: const StadiumBorder(),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(
                        percentage >= 85
                            ? Icons.check_circle
                            : Icons.info_outline,
                        size: 16,
                        color: confidenceColor,
                      ),
                      const SizedBox(width: 6),
                      Flexible(
                        child: Text(
                          'Similarity $percentage/100',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            color: confidenceColor,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                FilledButton(
                  onPressed: onConfirm,
                  child: const Text('Confirm hotel'),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _HotelThumbnail extends StatefulWidget {
  const _HotelThumbnail({
    required this.hotelId,
    required this.hotelName,
    required this.repository,
  });

  final String hotelId;
  final String hotelName;
  final HotelPhotoRepository? repository;

  @override
  State<_HotelThumbnail> createState() => _HotelThumbnailState();
}

class _HotelThumbnailState extends State<_HotelThumbnail> {
  late Future<HotelPhoto?> _photo;
  int _revision = 0;
  bool _autoRetried = false;

  @override
  void initState() {
    super.initState();
    _photo = _loadPhoto();
  }

  @override
  void didUpdateWidget(covariant _HotelThumbnail oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.hotelId != widget.hotelId ||
        oldWidget.repository != widget.repository) {
      _autoRetried = false;
      _photo = _loadPhoto();
    }
  }

  Future<HotelPhoto?> _loadPhoto() {
    final repository = widget.repository;
    if (repository == null) return Future<HotelPhoto?>.value();
    return repository.findPhoto(widget.hotelId);
  }

  void _retryPhoto() {
    setState(() {
      _revision++;
      _photo = _loadPhoto();
    });
  }

  void _handleImageLoadError() {
    if (_autoRetried || widget.repository == null || !mounted) return;
    _autoRetried = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _retryPhoto();
    });
  }

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: 88,
      child: FutureBuilder<HotelPhoto?>(
        future: _photo,
        builder: (context, snapshot) {
          final photo = snapshot.data;
          if (snapshot.connectionState == ConnectionState.waiting) {
            return Column(
              children: [
                _frame(
                  const SizedBox.square(
                    dimension: 22,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  ),
                ),
                const SizedBox(height: 4),
                const Text(
                  'Loading photo',
                  maxLines: 1,
                  style: TextStyle(fontSize: 9, color: Color(0xFF627D98)),
                ),
              ],
            );
          }
          if (photo == null) return _fallback();

          return Column(
            children: [
              ClipRRect(
                borderRadius: BorderRadius.circular(12),
                child: Image.network(
                  photo.imageUrl.toString(),
                  key: ValueKey('${widget.hotelId}:${photo.imageUrl}:$_revision'),
                  width: 88,
                  height: 76,
                  cacheWidth: 264,
                  fit: BoxFit.cover,
                  filterQuality: FilterQuality.medium,
                  semanticLabel: '${widget.hotelName} photo',
                  loadingBuilder: (_, child, progress) => progress == null
                      ? child
                      : _frame(
                          const SizedBox.square(
                            dimension: 20,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          ),
                        ),
                  errorBuilder: (_, __, ___) {
                    _handleImageLoadError();
                    return _fallbackFrame();
                  },
                ),
              ),
              const SizedBox(height: 4),
              Text(
                'Photo: ${photo.attributionLabel}',
                textAlign: TextAlign.center,
                style: const TextStyle(
                  fontSize: 9,
                  height: 1.15,
                  color: Color(0xFF627D98),
                ),
              ),
            ],
          );
        },
      ),
    );
  }

  Widget _fallback() {
    return Column(
      children: [
        _fallbackFrame(),
        const SizedBox(height: 4),
        const Text(
          'Photo unavailable',
          maxLines: 1,
          style: TextStyle(fontSize: 9, color: Color(0xFF627D98)),
        ),
      ],
    );
  }

  Widget _fallbackFrame() {
    return _frame(
      widget.repository == null
          ? const Icon(Icons.apartment, size: 34, color: AppTheme.blue)
          : IconButton(
              onPressed: _retryPhoto,
              tooltip: 'Retry hotel photo',
              icon: const Icon(Icons.refresh, size: 30, color: AppTheme.blue),
            ),
    );
  }

  Widget _frame(Widget child) {
    return Container(
      width: 88,
      height: 76,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        color: AppTheme.softBlue,
        borderRadius: BorderRadius.circular(12),
      ),
      child: child,
    );
  }
}
