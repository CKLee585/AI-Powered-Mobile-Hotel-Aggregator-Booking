import 'package:flutter/material.dart';

import '../../../app/app.dart';
import '../../../core/storage/user_library.dart';
import '../../../core/theme/app_theme.dart';
import '../../candidates/domain/hotel_photo.dart';
import '../../candidates/domain/hotel_photo_repository.dart';
import '../../hotel/presentation/hotel_overview_page.dart';
import '../../search/domain/hotel_candidate.dart';

/// Opens the standard hotel dashboard for a stored hotel. Prices are always
/// re-fetched live there, so nothing stale is shown from storage.
void openLibraryHotel(BuildContext context, LibraryHotel hotel,
    {Set<String> filters = const {}}) {
  Navigator.of(context).pushNamed(
    AppRoutes.hotelOverview,
    arguments: HotelOverviewArguments(
      hotel: HotelCandidate(
        id: hotel.id,
        name: hotel.name,
        address: hotel.address,
        rating: hotel.rating,
        matchConfidence: 1,
        tags: const [],
      ),
      source: CandidateSource.text,
      filters: filters,
    ),
  );
}

String relativeTime(DateTime time, {DateTime? now}) {
  final diff = (now ?? DateTime.now()).difference(time);
  if (diff.inMinutes < 1) return 'Just now';
  if (diff.inMinutes < 60) return '${diff.inMinutes} min ago';
  if (diff.inHours < 24) {
    return '${diff.inHours} hour${diff.inHours == 1 ? '' : 's'} ago';
  }
  if (diff.inDays == 1) return 'Yesterday';
  const months = [
    'Jan',
    'Feb',
    'Mar',
    'Apr',
    'May',
    'Jun',
    'Jul',
    'Aug',
    'Sep',
    'Oct',
    'Nov',
    'Dec'
  ];
  return '${months[time.month - 1]} ${time.day}, ${time.year}';
}

/// Shared "Saved & History" screen. [initialTab] 0 = saved, 1 = scan history.
class SavedHistoryPage extends StatefulWidget {
  const SavedHistoryPage({
    super.key,
    this.initialTab = 0,
    this.library,
    this.photoRepository,
  });

  final int initialTab;
  final UserLibrary? library;
  final HotelPhotoRepository? photoRepository;

  @override
  State<SavedHistoryPage> createState() => _SavedHistoryPageState();
}

class _SavedHistoryPageState extends State<SavedHistoryPage> {
  late int _tab = widget.initialTab;
  UserLibrary get _library => widget.library ?? UserLibrary.instance;

  @override
  void didUpdateWidget(covariant SavedHistoryPage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.initialTab != widget.initialTab) _tab = widget.initialTab;
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: _library,
      builder: (context, _) {
        final saved = _library.saved;
        final scans = _library.scans;
        return Scaffold(
          appBar: AppBar(
            title: const Text('HereWeGo',
                style: TextStyle(fontWeight: FontWeight.w800)),
          ),
          body: ListView(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
            children: [
              Text('Saved & History',
                  style: Theme.of(context).textTheme.headlineSmall),
              const SizedBox(height: 4),
              const Text(
                  'Review your shortlisted stays and recent camera scans.'),
              const SizedBox(height: 16),
              SegmentedButton<int>(
                showSelectedIcon: false,
                segments: [
                  ButtonSegment(
                    value: 0,
                    icon: const Icon(Icons.favorite_border),
                    label: Text('Saved Hotels (${saved.length})'),
                  ),
                  ButtonSegment(
                    value: 1,
                    icon: const Icon(Icons.photo_camera_outlined),
                    label: Text('Scan History (${scans.length})'),
                  ),
                ],
                selected: {_tab},
                onSelectionChanged: (v) => setState(() => _tab = v.first),
              ),
              const SizedBox(height: 16),
              if (_tab == 0)
                ..._savedList(context, saved)
              else
                ..._scanList(context, scans),
            ],
          ),
        );
      },
    );
  }

  List<Widget> _savedList(BuildContext context, List<LibraryHotel> saved) {
    if (saved.isEmpty) {
      return const [
        _EmptyState(
          icon: Icons.favorite_border,
          text:
              'No saved hotels yet. Tap the heart on a hotel to keep it for later.',
        ),
      ];
    }
    return [
      for (final hotel in saved)
        Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: Card(
            clipBehavior: Clip.antiAlias,
            child: InkWell(
              onTap: () => openLibraryHotel(context, hotel),
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Row(
                  children: [
                    HotelPhotoThumbnail(
                      hotelId: hotel.id,
                      hotelName: hotel.name,
                      width: 64,
                      height: 64,
                      borderRadius: BorderRadius.circular(12),
                      photoRepository: widget.photoRepository,
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(hotel.name,
                              style: Theme.of(context).textTheme.titleMedium),
                          const SizedBox(height: 4),
                          Text(hotel.address,
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                              style: Theme.of(context).textTheme.bodyMedium),
                          const SizedBox(height: 6),
                          Row(children: [
                            const Icon(Icons.star,
                                size: 16, color: Color(0xFFE09F1F)),
                            const SizedBox(width: 4),
                            Text(hotel.rating > 0
                                ? hotel.rating.toStringAsFixed(1)
                                : 'Not rated'),
                            const SizedBox(width: 10),
                            const Flexible(
                              child: Text('Check live offers',
                                  overflow: TextOverflow.ellipsis,
                                  style: TextStyle(
                                      color: AppTheme.brandBlue,
                                      fontWeight: FontWeight.w600)),
                            ),
                          ]),
                        ],
                      ),
                    ),
                    IconButton(
                      tooltip: 'Remove from saved',
                      onPressed: () => _library.toggleSaved(hotel),
                      icon: const Icon(Icons.favorite, color: AppTheme.coral),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
    ];
  }

  String? _scanHotelId(ScanRecord scan) {
    if (scan.hotelId != null) return scan.hotelId;
    final target = scan.label.trim().toLowerCase();
    for (final hotel in [..._library.saved, ..._library.recent]) {
      if (hotel.name.trim().toLowerCase() == target) return hotel.id;
    }
    return null;
  }

  List<Widget> _scanList(BuildContext context, List<ScanRecord> scans) {
    if (scans.isEmpty) {
      return const [
        _EmptyState(
          icon: Icons.photo_camera_outlined,
          text:
              'No scans yet. Scan a hotel signboard or photo from Home to see it here.',
        ),
      ];
    }
    return [
      for (final scan in scans)
        Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Row(
                children: [
                  if (scan.matches > 0 && _scanHotelId(scan) != null)
                    HotelPhotoThumbnail(
                      hotelId: _scanHotelId(scan)!,
                      hotelName: scan.label,
                      width: 64,
                      height: 64,
                      borderRadius: BorderRadius.circular(12),
                      fallbackIcon: Icons.photo_camera_outlined,
                      photoRepository: widget.photoRepository,
                    )
                  else
                    _Thumb(
                      icon: scan.matches == 0
                          ? Icons.image_not_supported_outlined
                          : Icons.photo_camera_outlined,
                    ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(scan.label,
                            style: Theme.of(context).textTheme.titleMedium),
                        const SizedBox(height: 4),
                        Row(children: [
                          const Icon(Icons.schedule, size: 14),
                          const SizedBox(width: 4),
                          Text('Scanned: ${relativeTime(scan.scannedAt)}'),
                        ]),
                        const SizedBox(height: 6),
                        Container(
                          padding: const EdgeInsets.symmetric(
                              horizontal: 10, vertical: 4),
                          decoration: ShapeDecoration(
                            shape: const StadiumBorder(),
                            color: scan.matches == 0
                                ? const Color(0xFFFDE8E4)
                                : AppTheme.softBlue,
                          ),
                          child: Text(
                            'Matches Found: ${scan.matches}',
                            style: TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w600,
                              color: scan.matches == 0
                                  ? AppTheme.coral
                                  : AppTheme.brandBlue,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
    ];
  }
}

class HotelPhotoThumbnail extends StatefulWidget {
  const HotelPhotoThumbnail({
    super.key,
    required this.hotelId,
    required this.hotelName,
    required this.width,
    required this.height,
    this.borderRadius = BorderRadius.zero,
    this.iconSize = 24,
    this.fallbackIcon = Icons.apartment,
    this.photoRepository,
  });

  final String hotelId;
  final String hotelName;
  final double width;
  final double height;
  final BorderRadius borderRadius;
  final double iconSize;
  final IconData fallbackIcon;
  final HotelPhotoRepository? photoRepository;

  @override
  State<HotelPhotoThumbnail> createState() => _HotelPhotoThumbnailState();
}

class _HotelPhotoThumbnailState extends State<HotelPhotoThumbnail> {
  static final _cache = Expando<Map<String, Future<HotelPhoto?>>>();
  late Future<HotelPhoto?> _photo;

  @override
  void initState() {
    super.initState();
    _photo = _load();
  }

  @override
  void didUpdateWidget(covariant HotelPhotoThumbnail oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.hotelId != widget.hotelId ||
        oldWidget.photoRepository != widget.photoRepository) {
      _photo = _load();
    }
  }

  Future<HotelPhoto?> _load() {
    final repo = widget.photoRepository;
    if (repo == null) return Future<HotelPhoto?>.value();
    final repoCache = _cache[repo] ??= <String, Future<HotelPhoto?>>{};
    return repoCache.putIfAbsent(widget.hotelId, () async {
      final photo = await repo.findPhoto(widget.hotelId);
      if (photo == null) repoCache.remove(widget.hotelId);
      return photo;
    });
  }

  Widget _placeholder() => Container(
        width: widget.width,
        height: widget.height,
        color: AppTheme.softBlue,
        child: Icon(widget.fallbackIcon,
            color: AppTheme.brandBlue, size: widget.iconSize),
      );

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: widget.borderRadius,
      child: SizedBox(
        width: widget.width,
        height: widget.height,
        child: FutureBuilder<HotelPhoto?>(
          future: _photo,
          builder: (context, snapshot) {
            final photo = snapshot.connectionState == ConnectionState.done
                ? snapshot.data
                : null;
            if (photo == null) return _placeholder();
            return Image.network(
              photo.imageUrl.toString(),
              width: widget.width,
              height: widget.height,
              cacheWidth: 440,
              fit: BoxFit.cover,
              filterQuality: FilterQuality.medium,
              semanticLabel: '${widget.hotelName} hotel photo',
              loadingBuilder: (_, child, progress) =>
                  progress == null ? child : _placeholder(),
              errorBuilder: (_, __, ___) => _placeholder(),
            );
          },
        ),
      ),
    );
  }
}

class _Thumb extends StatelessWidget {
  const _Thumb({required this.icon});
  final IconData icon;

  @override
  Widget build(BuildContext context) => Container(
        width: 64,
        height: 64,
        decoration: BoxDecoration(
          color: AppTheme.softBlue,
          borderRadius: BorderRadius.circular(12),
        ),
        child: Icon(icon, color: AppTheme.brandBlue),
      );
}

class _EmptyState extends StatelessWidget {
  const _EmptyState({required this.icon, required this.text});
  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 48, horizontal: 16),
        child: Column(
          children: [
            Icon(icon, size: 40, color: const Color(0xFF9FB3C8)),
            const SizedBox(height: 12),
            Text(text, textAlign: TextAlign.center),
          ],
        ),
      );
}
