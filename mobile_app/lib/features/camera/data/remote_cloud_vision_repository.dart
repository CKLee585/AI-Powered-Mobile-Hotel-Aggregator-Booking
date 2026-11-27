import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import '../../search/domain/hotel_candidate.dart';
import '../domain/visual_search_repository.dart';

class RemoteCloudVisionRepository implements VisualSearchRepository {
  RemoteCloudVisionRepository({
    required String baseUrl,
    http.Client? client,
    this.requestTimeout = const Duration(seconds: 25),
  })  : _baseUrl = baseUrl.replaceFirst(RegExp(r'/$'), ''),
        _client = client ?? http.Client();

  static const maxImageBytes = 6 * 1024 * 1024;

  final String _baseUrl;
  final http.Client _client;
  final Duration requestTimeout;

  @override
  Future<VisualSearchResult> searchImage(
    Uint8List imageBytes, {
    required String filename,
    required CandidateSource source,
  }) async {
    if (imageBytes.isEmpty) {
      throw const VisualSearchException('The selected image is empty.');
    }
    if (imageBytes.length > maxImageBytes) {
      throw const VisualSearchException(
        'The selected image is too large. Choose an image smaller than 6 MB.',
      );
    }

    try {
      // Encoding a multi-megabyte photo must not block Flutter's UI isolate.
      final requestBody = await compute(
        _encodeImageRequest,
        (imageBytes, source.name, _safeFilename(filename)),
      );
      final response = await _client
          .post(
            Uri.parse('$_baseUrl/api/v1/search/image'),
            headers: <String, String>{
              'Content-Type': 'application/json',
              'X-Request-ID':
                  'flutter-vision-${DateTime.now().microsecondsSinceEpoch}',
            },
            body: requestBody,
          )
          .timeout(requestTimeout);

      if (response.statusCode != 200) {
        throw VisualSearchException(_errorMessage(response));
      }
      return _parseResult(response);
    } on VisualSearchException {
      rethrow;
    } on TimeoutException {
      throw const VisualSearchException(
        'Google Cloud Vision took too long to respond. Please try again.',
      );
    } on FormatException {
      throw const VisualSearchException(
        'The image service returned data in an unexpected format.',
      );
    } on http.ClientException {
      throw const VisualSearchException(
        'The Google Cloud Vision service cannot be reached. Start the herewego API and check the connection.',
      );
    }
  }

  VisualSearchResult _parseResult(http.Response response) {
    final payload = jsonDecode(response.body);
    if (payload is! Map<String, dynamic>) {
      throw const FormatException('API response must be a JSON object.');
    }

    final rawCandidates = payload['candidates'];
    final rawClues = payload['detected_clues'];
    final recognitionSource = payload['recognition_source'];
    final detectedLocation = payload['detected_location'];
    final detectedRegionCode = payload['detected_region_code'];
    final locationEvidenceSource = payload['location_evidence_source'];
    if (rawCandidates is! List ||
        rawClues is! List ||
        recognitionSource is! String ||
        (detectedLocation != null && detectedLocation is! String) ||
        (detectedRegionCode != null && detectedRegionCode is! String) ||
        (locationEvidenceSource != null && locationEvidenceSource is! String)) {
      throw const FormatException('Cloud Vision response fields are missing.');
    }

    final candidates = rawCandidates.map((candidate) {
      if (candidate is! Map<String, dynamic>) {
        throw const FormatException('Candidate data must be a JSON object.');
      }
      return HotelCandidate.fromJson(candidate);
    }).toList(growable: false);
    final clues = rawClues.map((clue) {
      if (clue is! String) {
        throw const FormatException('Detected clues must be strings.');
      }
      return clue;
    }).toList(growable: false);

    return VisualSearchResult(
      candidates: candidates,
      detectedClues: clues,
      recognitionSource: recognitionSource,
      detectedLocation: detectedLocation as String?,
      detectedRegionCode: detectedRegionCode as String?,
      locationEvidenceSource:
          locationEvidenceSource as String? ?? 'not_detected',
    );
  }

  String _safeFilename(String filename) {
    final name = filename.split(RegExp(r'[/\\]')).last.trim();
    return name.isEmpty ? 'hotel-image.jpg' : name;
  }

  String _errorMessage(http.Response response) {
    final detail = _responseDetail(response);
    if (response.statusCode == 400 || response.statusCode == 413) {
      return 'The image is not a supported JPEG, PNG, or WebP file, or it is too large.';
    }
    if (response.statusCode == 422) {
      return 'Google Cloud Vision could not identify one hotel clearly. Try a closer signboard photo or search by name.';
    }
    if (response.statusCode == 502) {
      return detail ??
          'Google Cloud Vision is temporarily unavailable. Please retry in a moment.';
    }
    if (response.statusCode == 503) {
      if (detail != null &&
          (detail.contains('authentication') ||
              detail.contains('Application Default Credentials'))) {
        return 'Image scanning needs Google Cloud sign-in on the backend. Text search is still available.';
      }
      return detail ??
          'Google Cloud Vision is not configured on the herewego backend.';
    }
    return detail ?? 'The image search could not be completed.';
  }

  String? _responseDetail(http.Response response) {
    try {
      final payload = jsonDecode(response.body);
      if (payload is Map<String, dynamic>) {
        final detail = payload['detail'];
        if (detail is String && detail.trim().isNotEmpty) {
          return detail.trim();
        }
      }
    } on FormatException {
      return null;
    }
    return null;
  }
}

Uint8List _encodeImageRequest((Uint8List, String, String) input) {
  final (bytes, source, filename) = input;
  return Uint8List.fromList(utf8.encode(jsonEncode(<String, Object>{
    'source': source,
    'filename': filename,
    'image_base64': base64Encode(bytes),
    'limit': 3,
  })));
}
