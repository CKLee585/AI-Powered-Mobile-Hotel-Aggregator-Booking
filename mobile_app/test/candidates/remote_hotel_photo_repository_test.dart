import 'dart:convert';

import 'package:cp2/features/candidates/data/remote_hotel_photo_repository.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  test('loads a Google Places hotel photo with attribution', () async {
    final client = MockClient((request) async {
      expect(
        request.url.toString(),
        'http://10.0.2.2:8000/api/v1/hotel-photos/sunway-resort',
      );
      return http.Response(
        jsonEncode({
          'image_url': 'https://lh3.googleusercontent.com/hotel-photo',
          'source': 'Google Places',
          'attributions': [
            {
              'display_name': 'Example Photographer',
              'uri': 'https://example.com/photographer',
            },
          ],
        }),
        200,
      );
    });
    final repository = RemoteHotelPhotoRepository(
      baseUrl: 'http://10.0.2.2:8000/',
      client: client,
    );

    final photo = await repository.findPhoto('sunway-resort');

    expect(photo, isNotNull);
    expect(
      photo!.imageUrl.toString(),
      'https://lh3.googleusercontent.com/hotel-photo',
    );
    expect(photo.attributionLabel, 'Google Places - Example Photographer');
  });

  test('uses the app fallback when Google has no photo', () async {
    final repository = RemoteHotelPhotoRepository(
      baseUrl: 'http://10.0.2.2:8000',
      client: MockClient((_) async => http.Response('', 404)),
    );

    expect(await repository.findPhoto('hotel-without-photo'), isNull);
  });

  test('retries a temporary photo failure once', () async {
    var calls = 0;
    final repository = RemoteHotelPhotoRepository(
      baseUrl: 'http://localhost:8000',
      client: MockClient((_) async {
        calls++;
        if (calls == 1) return http.Response('', 502);
        return http.Response(
            jsonEncode({
              'image_url': 'https://lh3.googleusercontent.com/fresh-photo',
              'source': 'Google Places',
              'attributions': [],
            }),
            200);
      }),
    );
    expect(await repository.findPhoto('hotel'), isNotNull);
    expect(calls, 2);
  });

  test('does not retry a missing photo or endlessly retry outages', () async {
    for (final status in [404, 503]) {
      var calls = 0;
      final repository = RemoteHotelPhotoRepository(
        baseUrl: 'http://localhost:8000',
        client: MockClient((_) async {
          calls++;
          return http.Response('', status);
        }),
      );
      expect(await repository.findPhoto('hotel'), isNull);
      expect(calls, status == 404 ? 1 : 2);
    }
  });
}
