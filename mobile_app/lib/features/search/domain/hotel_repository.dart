import 'hotel_candidate.dart';

abstract interface class HotelRepository {
  Future<List<HotelCandidate>> searchHotels(
    String query, {
    Set<String> requiredTags = const {},
  });
}

class HotelRepositoryException implements Exception {
  const HotelRepositoryException(this.userMessage);

  final String userMessage;

  @override
  String toString() => userMessage;
}
