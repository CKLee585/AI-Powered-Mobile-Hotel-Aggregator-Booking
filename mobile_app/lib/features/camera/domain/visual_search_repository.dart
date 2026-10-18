import 'dart:typed_data';

import '../../search/domain/hotel_candidate.dart';

class VisualSearchResult {
  const VisualSearchResult({
    required this.candidates,
    required this.detectedClues,
    required this.recognitionSource,
  });

  final List<HotelCandidate> candidates;
  final List<String> detectedClues;
  final String recognitionSource;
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
