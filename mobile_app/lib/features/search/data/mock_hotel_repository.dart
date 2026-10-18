import '../domain/hotel_candidate.dart';
import '../domain/hotel_repository.dart';

class MockHotelRepository implements HotelRepository {
  static const _hotels = <HotelCandidate>[
    HotelCandidate(
      id: 'sunway-resort',
      name: 'Sunway Resort Hotel',
      address: 'Persiaran Lagoon, Bandar Sunway, Selangor',
      rating: 4.8,
      matchConfidence: 0,
      tags: ['Clean rooms', 'Family-friendly', 'Non-smoking'],
    ),
    HotelCandidate(
      id: 'grand-hyatt-kl',
      name: 'Grand Hyatt Kuala Lumpur',
      address: 'Jalan Pinang, Kuala Lumpur City Centre',
      rating: 4.7,
      matchConfidence: 0,
      tags: ['Clean rooms', 'Quiet rooms', 'Non-smoking'],
    ),
    HotelCandidate(
      id: 'traders-kl',
      name: 'Traders Hotel Kuala Lumpur',
      address: 'Kuala Lumpur City Centre, Kuala Lumpur',
      rating: 4.6,
      matchConfidence: 0,
      tags: ['Quiet rooms', 'Family-friendly'],
    ),
    HotelCandidate(
      id: 'hilton-kl',
      name: 'Hilton Kuala Lumpur',
      address: 'Jalan Stesen Sentral, Kuala Lumpur Sentral',
      rating: 4.6,
      matchConfidence: 0,
      tags: ['Clean rooms', 'Non-smoking'],
    ),
    HotelCandidate(
      id: 'aloft-kl',
      name: 'Aloft Kuala Lumpur Sentral',
      address: 'Jalan Stesen Sentral, Kuala Lumpur Sentral',
      rating: 4.4,
      matchConfidence: 0,
      tags: ['Budget-friendly', 'Family-friendly'],
    ),
  ];

  static const _aliases = <String, List<String>>{
    'sunway-resort': ['Sunway Resort', 'Sunway Hotel Bandar Sunway'],
    'grand-hyatt-kl': ['Grand Hyatt', 'Grand Hyatt KL', 'Hyatt Kuala Lumpur'],
    'traders-kl': ['Traders Hotel', 'Traders KL', 'Traders KLCC'],
    'hilton-kl': ['Hilton KL', 'Hilton KL Sentral'],
    'aloft-kl': ['Aloft KL', 'Aloft KL Sentral'],
  };

  @override
  Future<List<HotelCandidate>> searchHotels(
    String query, {
    Set<String> requiredTags = const {},
  }) async {
    final normalizedQuery = _normalize(query);
    final eligibleHotels = _hotels.where(
      (hotel) =>
          requiredTags.isEmpty ||
          requiredTags.every((tag) => hotel.tags.contains(tag)),
    );

    final ranked = eligibleHotels
        .map(
          (hotel) => hotel.withConfidence(
            _textConfidence(normalizedQuery, hotel),
          ),
        )
        .toList()
      ..sort(
        (first, second) {
          final confidenceOrder =
              second.matchConfidence.compareTo(first.matchConfidence);
          return confidenceOrder != 0
              ? confidenceOrder
              : second.rating.compareTo(first.rating);
        },
      );

    return ranked.take(3).toList(growable: false);
  }

  double _textConfidence(String query, HotelCandidate hotel) {
    final aliases = _aliases[hotel.id] ?? const <String>[];
    final candidateTexts = <String>[
      hotel.name,
      hotel.address,
      ...aliases,
    ].map(_normalize).toList(growable: false);

    if (candidateTexts.any((candidate) => candidate == query)) return 0.98;
    if (candidateTexts.any((candidate) => candidate.startsWith(query))) {
      return 0.94;
    }
    if (candidateTexts.any((candidate) => candidate.contains(query))) {
      return 0.90;
    }

    final comparableTexts = candidateTexts
        .expand((candidate) => <String>[candidate, ..._tokens(candidate)])
        .toList(growable: false);
    final fuzzySimilarity = comparableTexts
        .map((candidate) => _similarity(query, candidate))
        .reduce((first, second) => first > second ? first : second);
    final tokenOverlap = _tokenOverlap(query, candidateTexts.join(' '));
    final fuzzyScore = 0.35 + (0.58 * fuzzySimilarity);
    final overlapScore = 0.45 + (0.42 * tokenOverlap);
    return (fuzzyScore > overlapScore ? fuzzyScore : overlapScore)
        .clamp(0.05, 0.89)
        .toDouble();
  }
}

String _normalize(String value) {
  return value
      .toLowerCase()
      .replaceAll(RegExp(r'[^a-z0-9]+'), ' ')
      .replaceAll(RegExp(r'\s+'), ' ')
      .trim();
}

Iterable<String> _tokens(String value) {
  return _normalize(value).split(' ').where((token) => token.isNotEmpty);
}

double _tokenOverlap(String query, String candidate) {
  final queryTokens = _tokens(query).toSet();
  if (queryTokens.isEmpty) return 0;
  final candidateTokens = _tokens(candidate).toSet();
  return queryTokens.intersection(candidateTokens).length / queryTokens.length;
}

double _similarity(String first, String second) {
  if (first == second) return 1;
  if (first.isEmpty || second.isEmpty) return 0;
  final distance = _levenshteinDistance(first, second);
  final longestLength =
      first.length > second.length ? first.length : second.length;
  return 1 - (distance / longestLength);
}

int _levenshteinDistance(String first, String second) {
  var previous = List<int>.generate(second.length + 1, (index) => index);

  for (var firstIndex = 1; firstIndex <= first.length; firstIndex++) {
    final current = List<int>.filled(second.length + 1, 0);
    current[0] = firstIndex;
    for (var secondIndex = 1; secondIndex <= second.length; secondIndex++) {
      final substitutionCost =
          first[firstIndex - 1] == second[secondIndex - 1] ? 0 : 1;
      final deletion = previous[secondIndex] + 1;
      final insertion = current[secondIndex - 1] + 1;
      final substitution = previous[secondIndex - 1] + substitutionCost;
      current[secondIndex] = deletion < insertion
          ? (deletion < substitution ? deletion : substitution)
          : (insertion < substitution ? insertion : substitution);
    }
    previous = current;
  }

  return previous.last;
}
