import 'dart:convert';

import 'package:cp2/features/candidates/domain/hotel_photo.dart';
import 'package:cp2/features/candidates/domain/hotel_photo_repository.dart';
import 'package:cp2/features/candidates/presentation/candidate_confirmation_page.dart';
import 'package:cp2/features/search/domain/hotel_candidate.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class MissingPhotoRepository implements HotelPhotoRepository {
  int calls = 0;

  @override
  Future<HotelPhoto?> findPhoto(String hotelId) async {
    calls++;
    return null;
  }
}

void main() {
  testWidgets('one scan match is honest, readable and allows photo retry',
      (tester) async {
    tester.view.physicalSize = const Size(320, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final photos = MissingPhotoRepository();
    await tester.pumpWidget(MaterialApp(
      home: CandidateConfirmationPage(
        photoRepository: photos,
        arguments: CandidatePageArguments.image(
          source: CandidateSource.gallery,
          candidates: const [
            HotelCandidate(
              id: 'j-hotel',
              name: 'J Hotel, Shanghai Tower',
              address: 'Shanghai, China',
              rating: 0,
              matchConfidence: 0.84,
              tags: [],
            )
          ],
          detectedClues: const ['J Hotel, Shanghai Tower'],
          recognitionSource: 'google_cloud_vision',
          detectedLocation: 'China',
        ),
      ),
    ));
    await tester.pumpAndSettle();
    expect(find.text('1 possible hotel match'), findsOneWidget);
    expect(find.text('Top 3 ranked candidates'), findsNothing);
    expect(find.text('Possible location: China'), findsOneWidget);
    expect(find.text('Not rated'), findsOneWidget);
    expect(find.text('Similarity 84/100'), findsOneWidget);
    expect(tester.takeException(), isNull);
    await tester.ensureVisible(find.byTooltip('Retry hotel photo'));
    await tester.tap(find.byTooltip('Retry hotel photo'));
    await tester.pumpAndSettle();
    expect(photos.calls, 2);
    expect(tester.takeException(), isNull);
  });

  testWidgets('displays scanned hotel image preview alongside vision clues',
      (tester) async {
    // Valid 1x1 transparent PNG bytes.
    final pngBytes = base64Decode(
      'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',
    );
    await tester.pumpWidget(MaterialApp(
      home: CandidateConfirmationPage(
        photoRepository: MissingPhotoRepository(),
        arguments: CandidatePageArguments.image(
          source: CandidateSource.gallery,
          candidates: const [
            HotelCandidate(
              id: 'sunway-resort',
              name: 'Sunway Resort Hotel',
              address: 'Bandar Sunway, Malaysia',
              rating: 4.8,
              matchConfidence: 0.99,
              tags: [],
            ),
          ],
          detectedClues: const ['SUNWAY RESORT'],
          recognitionSource: 'google_cloud_vision',
          detectedLocation: 'Malaysia',
          scannedImageBytes: pngBytes,
        ),
      ),
    ));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('scannedImagePreview')), findsOneWidget);
    expect(find.text('Possible location: Malaysia'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}
