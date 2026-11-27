class HotelPhoto {
  const HotelPhoto({
    required this.imageUrl,
    required this.source,
    required this.attributions,
  });

  final Uri imageUrl;
  final String source;
  final List<String> attributions;

  factory HotelPhoto.fromJson(Map<String, dynamic> json) {
    final rawUrl = json['image_url'];
    final imageUrl = rawUrl is String ? Uri.tryParse(rawUrl) : null;
    if (imageUrl == null || imageUrl.scheme != 'https') {
      throw const FormatException('Hotel photo URL must use HTTPS.');
    }

    final rawSource = json['source'];
    if (rawSource is! String || rawSource.isEmpty) {
      throw const FormatException('Hotel photo source is unavailable.');
    }

    final rawAttributions = json['attributions'];
    if (rawAttributions is! List) {
      throw const FormatException('Hotel photo attributions must be a list.');
    }
    final attributions = rawAttributions
        .whereType<Map<String, dynamic>>()
        .map((attribution) => attribution['display_name'])
        .whereType<String>()
        .where((displayName) => displayName.isNotEmpty)
        .toList(growable: false);

    return HotelPhoto(
      imageUrl: imageUrl,
      source: rawSource,
      attributions: attributions,
    );
  }

  String get attributionLabel {
    if (attributions.isEmpty) return source;
    return '$source - ${attributions.join(', ')}';
  }
}
