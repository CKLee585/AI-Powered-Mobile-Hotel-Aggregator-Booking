import 'package:cp2/app/app.dart';
import 'package:cp2/features/search/data/mock_hotel_repository.dart';
import 'package:cp2/features/candidates/domain/hotel_photo.dart';
import 'package:cp2/features/candidates/domain/hotel_photo_repository.dart';
import 'package:cp2/features/hotel/presentation/hotel_photo_header.dart';
import 'package:cp2/features/candidates/presentation/candidate_confirmation_page.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class _PhotoRepository implements HotelPhotoRepository {
  final ids = <String>[];
  @override
  Future<HotelPhoto?> findPhoto(String hotelId) async {
    ids.add(hotelId);
    return null;
  }
}

void main() {
  testWidgets('grand search opens the correctly ranked hotel candidates',
      (tester) async {
    final photos = _PhotoRepository();
    await tester.pumpWidget(
      HereWeGoApp(
          repository: MockHotelRepository(), hotelPhotoRepository: photos),
    );

    expect(find.text('herewego'), findsOneWidget);
    expect(find.text('Search hotels'), findsOneWidget);
    expect(find.text('Safety/Secure'), findsOneWidget);
    expect(find.byType(TextField), findsOneWidget);
    expect(find.text('Search providers'), findsNothing);
    expect(find.byTooltip('Saved hotels'), findsNothing);
    expect(find.byTooltip('Open camera-assisted search'), findsOneWidget);
    await tester.tap(find.text('Non-smoking'));

    await tester.enterText(
      find.byKey(const Key('hotelSearchField')),
      'grand',
    );
    await tester.tap(find.byKey(const Key('searchHotelsButton')));
    await tester.pumpAndSettle();

    expect(find.text('Top 3 ranked candidates'), findsOneWidget);
    expect(find.text('Search: "grand"'), findsOneWidget);
    expect(find.text('1. Grand Hyatt Kuala Lumpur'), findsOneWidget);
    expect(find.text('Similarity 94/100'), findsOneWidget);
    expect(
        tester
            .widget<CandidateConfirmationPage>(
                find.byType(CandidateConfirmationPage))
            .arguments
            .filters,
        {'Non-smoking'});

    await tester.tap(find.text('Confirm hotel').first);
    await tester.pumpAndSettle();

    expect(find.text('Hotel overview'), findsOneWidget);
    expect(find.text('Compare provider offers'), findsOneWidget);
    final header =
        tester.widget<HotelPhotoHeader>(find.byType(HotelPhotoHeader));
    expect(header.hotelId, 'grand-hyatt-kl');
    expect(header.repository, same(photos));
    expect(photos.ids.where((id) => id == 'grand-hyatt-kl').length, 3);
  });

  testWidgets('one search field submits with the keyboard on a small phone',
      (tester) async {
    tester.view.physicalSize = const Size(320, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(HereWeGoApp(repository: MockHotelRepository()));
    expect(find.byType(TextField), findsOneWidget);
    expect(find.text('Search hotels'), findsOneWidget);
    expect(find.text('Search providers'), findsNothing);
    await tester.enterText(find.byKey(const Key('hotelSearchField')), 'grand');
    await tester.testTextInput.receiveAction(TextInputAction.search);
    await tester.pumpAndSettle();
    expect(find.text('1. Grand Hyatt Kuala Lumpur'), findsOneWidget);
    expect(tester.takeException(), isNull);
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.text('grand'), findsOneWidget);
    expect(find.byTooltip('Open camera-assisted search'), findsOneWidget);
  });

  testWidgets('empty search explains what the user must enter', (tester) async {
    await tester.pumpWidget(
      HereWeGoApp(repository: MockHotelRepository()),
    );

    await tester.tap(find.byKey(const Key('searchHotelsButton')));
    await tester.pump();

    expect(
      find.text('Enter a hotel name, destination, or keyword.'),
      findsOneWidget,
    );
  });
}
