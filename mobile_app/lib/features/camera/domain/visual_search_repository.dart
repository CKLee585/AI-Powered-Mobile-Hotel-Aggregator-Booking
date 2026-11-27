import 'dart:typed_data';

import '../../search/domain/hotel_candidate.dart';

class VisualSearchResult {
  const VisualSearchResult({
    required this.candidates,
    required this.detectedClues,
    required this.recognitionSource,
    this.detectedLocation,
    this.detectedRegionCode,
    this.locationEvidenceSource = 'not_detected',
  });

  final List<HotelCandidate> candidates;
  final List<String> detectedClues;
  final String recognitionSource;
  final String? detectedLocation;
  final String? detectedRegionCode;
  final String locationEvidenceSource;
}

abstract interface class VisualSearchRepository {
  Future<VisualSearchResult> searchImage(
    Uint8List imageBytes, {
    required String filename,
    required CandidateSource source,
  });
}

class VisualSearchException implements Exception {
  const VisualSearchException(this.userMessage);

  final String userMessage;

  @override
  String toString() => userMessage;
}
