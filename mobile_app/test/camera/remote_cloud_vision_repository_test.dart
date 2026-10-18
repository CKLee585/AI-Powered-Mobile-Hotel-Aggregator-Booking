import 'dart:convert';
import 'dart:typed_data';

import 'package:cp2/features/camera/data/remote_cloud_vision_repository.dart';
import 'package:cp2/features/camera/domain/visual_search_repository.dart';
import 'package:cp2/features/search/domain/hotel_candidate.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  test('uploads image bytes to the protected Cloud Vision endpoint', () async {
    late http.Request capturedRequest;
    final client = MockClient((request) async {
      capturedRequest = request;
      return http.Response(
        jsonEncode(<String, Object>{
          'mode': 'mock',
          'request_type': 'gallery',
          'ranking_version': 'week3-cloud-vision-v1',
          'recognition_source': 'google_cloud_vision',
          'detected_clues': <String>[
            'GRAND HYATT',
            'KUALA LUMPUR',
          ],
          'candidates': <Object>[
            <String, Object>{
              'id': 'grand-hyatt-kl',
              'name': 'Grand Hyatt Kuala Lumpur',
              'address': 'Jalan Pinang, Kuala Lumpur City Centre',
              'rating': 4.7,
              'match_confidence': 0.98,
              'tags': <String>['clean_rooms', 'non_smoking'],
            },
          ],
        }),
        200,
        headers: <String, String>{'content-type': 'application/json'},
      );
    });
    final repository = RemoteCloudVisionRepository(
      baseUrl: 'http://10.0.2.2:8000/',
      client: client,
    );
    final imageBytes = Uint8List.fromList(<int>[0xFF, 0xD8, 0xFF, 0xD9]);

    final result = await repository.searchImage(
      imageBytes,
      filename: '/private/photos/grand-hyatt.jpg',
      source: CandidateSource.gallery,
    );

    final requestBody =
        jsonDecode(capturedRequest.body) as Map<String, dynamic>;
    expect(capturedRequest.url.path, '/api/v1/search/image');
    expect(capturedRequest.headers['content-type'], 'application/json');
    expect(requestBody['source'], 'gallery');
    expect(requestBody['filename'], 'grand-hyatt.jpg');
    expect(base64Decode(requestBody['image_base64'] as String), imageBytes);
    expect(result.recognitionSource, 'google_cloud_vision');
    expect(result.detectedClues, <String>['GRAND HYATT', 'KUALA LUMPUR']);
    expect(result.candidates.single.id, 'grand-hyatt-kl');
  });

  test('reports an unconfigured Cloud Vision backend clearly', () async {
    final client = MockClient((_) async => http.Response('{}', 503));
    final repository = RemoteCloudVisionRepository(
      baseUrl: 'http://10.0.2.2:8000',
      client: client,
    );

    expect(
      repository.searchImage(
        Uint8List.fromList(<int>[0xFF, 0xD8, 0xFF, 0xD9]),
        filename: 'hotel.jpg',
        source: CandidateSource.camera,
      ),
      throwsA(
        isA<VisualSearchException>().having(
          (error) => error.userMessage,
          'message',
          'Google Cloud Vision is not configured on the herewego backend.',
        ),
      ),
    );
  });
}
