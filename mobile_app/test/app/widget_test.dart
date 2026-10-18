import 'package:cp2/app/app.dart';
import 'package:cp2/features/search/data/mock_hotel_repository.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('grand search opens the correctly ranked hotel candidates',
      (tester) async {
    await tester.pumpWidget(
      HereWeGoApp(repository: MockHotelRepository()),
    );

    expect(find.text('herewego'), findsOneWidget);
    expect(find.text('Search hotels'), findsOneWidget);

    await tester.enterText(
      find.byKey(const Key('hotelSearchField')),
      'grand',
    );
    await tester.tap(find.byKey(const Key('searchHotelsButton')));
    await tester.pumpAndSettle();

    expect(find.text('Top 3 ranked candidates'), findsOneWidget);
    expect(find.text('Search: "grand"'), findsOneWidget);
    expect(find.text('1. Grand Hyatt Kuala Lumpur'), findsOneWidget);
    expect(find.text('94% match'), findsOneWidget);

    await tester.tap(find.text('Confirm hotel').first);
    await tester.pumpAndSettle();

    expect(find.text('Hotel overview'), findsOneWidget);
    expect(find.text('Week 1-3 foundation complete'), findsOneWidget);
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
