import 'package:cp2/core/config/app_config.dart';
import 'package:cp2/features/search/data/mock_hotel_repository.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  final repository = MockHotelRepository();

  test('backend mode is the default app configuration', () {
    expect(AppConfig.usesRemoteApi, isTrue);
  });

  test('partial hotel-name typo still ranks the intended text result first',
      () async {
    final candidates = await repository.searchHotels('SUNWY');

    expect(candidates.first.id, 'sunway-resort');
    expect(candidates.first.matchConfidence, greaterThanOrEqualTo(0.8));
  });

  test('stay-quality filters exclude hotels without every selected tag',
      () async {
    final candidates = await repository.searchHotels(
      'Kuala Lumpur',
      requiredTags: <String>{'Budget-friendly', 'Family-friendly'},
    );

    expect(candidates.map((candidate) => candidate.id), <String>['aloft-kl']);
  });
}
