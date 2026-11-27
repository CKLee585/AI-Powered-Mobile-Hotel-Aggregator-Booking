import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';
import '../../candidates/domain/hotel_photo.dart';
import '../../candidates/domain/hotel_photo_repository.dart';

class HotelPhotoHeader extends StatefulWidget {
  const HotelPhotoHeader({
    super.key,
    required this.hotelId,
    required this.hotelName,
    this.repository,
  });

  final String hotelId;
  final String hotelName;
  final HotelPhotoRepository? repository;

  @override
  State<HotelPhotoHeader> createState() => _HotelPhotoHeaderState();
}

class _HotelPhotoHeaderState extends State<HotelPhotoHeader> {
  late Future<HotelPhoto?> _photo;
  int _photoRevision = 0;

  @override
  void initState() {
    super.initState();
    _photo = _loadPhoto();
  }

  @override
  void didUpdateWidget(covariant HotelPhotoHeader oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.hotelId != widget.hotelId ||
        oldWidget.repository != widget.repository) {
      _photo = _loadPhoto();
    }
  }

  Future<HotelPhoto?> _loadPhoto() =>
      widget.repository?.findPhoto(widget.hotelId) ??
      Future<HotelPhoto?>.value();

  void _retry() {
    setState(() {
      _photoRevision++;
      _photo = _loadPhoto();
    });
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<HotelPhoto?>(
      future: _photo,
      builder: (context, snapshot) {
        final loading = snapshot.connectionState == ConnectionState.waiting;
        final photo = loading ? null : snapshot.data;
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            ClipRRect(
              borderRadius: BorderRadius.circular(8),
              child: SizedBox(
                height: 180,
                child: ColoredBox(
                  color: const Color(0xFFEAF2FF),
                  child: loading
                      ? _loading()
                      : photo == null
                          ? _unavailable()
                          : Image.network(
                              photo.imageUrl.toString(),
                              key: ValueKey(
                                  '${widget.hotelId}:${photo.imageUrl}:$_photoRevision'),
                              width: double.infinity,
                              height: 180,
                              cacheWidth: 1080,
                              fit: BoxFit.cover,
                              filterQuality: FilterQuality.medium,
                              semanticLabel: '${widget.hotelName} hotel photo',
                              loadingBuilder: (_, child, progress) =>
                                  progress == null ? child : _loading(),
                              errorBuilder: (_, __, ___) => _unavailable(),
                            ),
                ),
              ),
            ),
            if (photo != null) ...[
              const SizedBox(height: 6),
              Text(
                'Photo: ${photo.attributionLabel}',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ],
          ],
        );
      },
    );
  }

  Widget _loading() => const Center(
        child: SizedBox.square(
          dimension: 28,
          child: CircularProgressIndicator(
            strokeWidth: 2,
            semanticsLabel: 'Loading hotel photo',
          ),
        ),
      );

  Widget _unavailable() => Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.location_city, size: 48, color: AppTheme.blue),
            const SizedBox(height: 4),
            const Text('Photo unavailable'),
            if (widget.repository != null)
              IconButton(
                onPressed: _retry,
                tooltip: 'Retry hotel photo',
                icon: const Icon(Icons.refresh),
              ),
          ],
        ),
      );
}
