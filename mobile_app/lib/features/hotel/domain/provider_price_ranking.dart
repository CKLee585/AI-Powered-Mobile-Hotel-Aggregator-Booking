import '../data/provider_repository.dart';

class ProviderPriceRanking {
  ProviderPriceRanking(List<ProviderRate> rates,
      {required this.rooms, required this.nights}) {
    comparable = rates
        .where((rate) =>
            rate.currency == 'MYR' &&
            {'live', 'cached'}.contains(rate.source) &&
            rate.nightlyAmount(rooms: rooms, nights: nights) != null)
        .toList()
      ..sort((a, b) {
        final priceOrder = cents(a).compareTo(cents(b));
        return priceOrder == 0 ? a.provider.compareTo(b.provider) : priceOrder;
      });
    ordered = comparable;
  }

  final int rooms;
  final int nights;
  late final List<ProviderRate> comparable;
  late final List<ProviderRate> ordered;

  int cents(ProviderRate rate) =>
      (rate.nightlyAmount(rooms: rooms, nights: nights)! * 100).round();

  bool isLowest(ProviderRate rate) =>
      comparable.length > 1 &&
      comparable.contains(rate) &&
      cents(rate) == cents(comparable.first);
}
