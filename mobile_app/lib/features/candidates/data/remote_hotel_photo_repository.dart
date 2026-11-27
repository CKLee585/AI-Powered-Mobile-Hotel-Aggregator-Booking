import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../domain/hotel_photo.dart';
import '../domain/hotel_photo_repository.dart';

class RemoteHotelPhotoRepository implements HotelPhotoRepository {
  RemoteHotelPhotoRepository({
    required String baseUrl,
    http.Client? client,
    this.timeout = const Duration(seconds: 12),
  })  : _baseUrl = baseUrl.replaceFirst(RegExp(r'/$'), ''),
        _client = client ?? http.Client();

  final String _baseUrl;
  final http.Client _client;
  final Duration timeout;

  @override
  Future<HotelPhoto?> findPhoto(String hotelId) async {
    for (var attempt = 0; attempt < 2; attempt++) {
      try {
        final encodedId = Uri.encodeComponent(hotelId);
        final response = await _client
            .get(Uri.parse('$_baseUrl/api/v1/hotel-photos/$encodedId'))
            .timeout(timeout);
        if (response.statusCode == 404) return null;
        if (response.statusCode >= 500 && attempt == 0) continue;
        if (response.statusCode < 200 || response.statusCode >= 300) {
          return null;
        }

        final payload = jsonDecode(response.body);
        if (payload is! Map<String, dynamic>) return null;
        return HotelPhoto.fromJson(payload);
      } on TimeoutException {
        if (attempt == 1) return null;
      } on http.ClientException {
        if (attempt == 1) return null;
      } on FormatException {
        return null;
      }
    }
    return null;
  }
}
