import 'dart:async';
import 'dart:io';
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:cp2/features/candidates/domain/hotel_photo.dart';
import 'package:cp2/features/candidates/domain/hotel_photo_repository.dart';
import 'package:cp2/features/hotel/presentation/hotel_photo_header.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class PhotoRepository implements HotelPhotoRepository {
  PhotoRepository(this.load);
  final Future<HotelPhoto?> Function(String) load;
  final ids = <String>[];

  @override
  Future<HotelPhoto?> findPhoto(String hotelId) {
    ids.add(hotelId);
    return load(hotelId);
  }
}

class ImageClient extends Fake implements HttpClient {
  ImageClient(this.bytes, {this.status = 200});
  final Uint8List bytes;
  final int status;
  int requests = 0;

  @override
  Future<HttpClientRequest> getUrl(Uri url) async {
    requests++;
    return ImageRequest(bytes, status);
  }
}

class ImageRequest extends Fake implements HttpClientRequest {
  ImageRequest(this.bytes, this.status);
  final Uint8List bytes;
  final int status;

  @override
  Future<HttpClientResponse> close() async => ImageResponse(bytes, status);
}

class ImageResponse extends Stream<List<int>> implements HttpClientResponse {
  ImageResponse(this.bytes, this.statusCode);
  final Uint8List bytes;
  @override
  final int statusCode;
  @override
  int get contentLength => bytes.length;
  @override
  HttpClientResponseCompressionState get compressionState =>
      HttpClientResponseCompressionState.notCompressed;
  @override
  StreamSubscription<List<int>> listen(void Function(List<int>)? onData,
          {Function? onError, void Function()? onDone, bool? cancelOnError}) =>
      Stream<List<int>>.value(bytes).listen(onData,
          onError: onError, onDone: onDone, cancelOnError: cancelOnError);
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  final photo = HotelPhoto(
    imageUrl: Uri.parse('https://example.test/exact-hotel.jpg'),
    source: 'Google Places',
    attributions: const ['Hotel Photographer'],
  );

  Widget page(PhotoRepository repository, {String id = 'j-hotel'}) =>
      MaterialApp(
        home: Scaffold(
            body: Padding(
          padding: const EdgeInsets.all(16),
          child: HotelPhotoHeader(
              hotelId: id,
              hotelName: 'J Hotel, Shanghai Tower',
              repository: repository),
        )),
      );

  tearDown(() {
    debugNetworkImageHttpClientProvider = null;
    PaintingBinding.instance.imageCache.clear();
    PaintingBinding.instance.imageCache.clearLiveImages();
  });

  testWidgets('photo loading and missing-photo retry keep a fixed frame',
      (tester) async {
    final pending = Completer<HotelPhoto?>();
    final repository = PhotoRepository((_) => pending.future);
    await tester.pumpWidget(page(repository));
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
    expect(tester.getSize(find.byType(ClipRRect)).height, 180);
    pending.complete(null);
    await tester.pumpAndSettle();
    expect(find.text('Photo unavailable'), findsOneWidget);
    expect(tester.getSize(find.byType(ClipRRect)).height, 180);
    await tester.tap(find.byTooltip('Retry hotel photo'));
    await tester.pumpAndSettle();
    expect(repository.ids, ['j-hotel', 'j-hotel']);
    expect(tester.takeException(), isNull);
  });

  testWidgets('renders returned photo pixels and attribution on a small screen',
      (tester) async {
    tester.view.physicalSize = const Size(320, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    late Uint8List bytes;
    await tester.runAsync(() async {
      final recorder = ui.PictureRecorder();
      Canvas(recorder).drawColor(Colors.green, BlendMode.src);
      final picture = recorder.endRecording();
      final image = await picture.toImage(2, 2);
      bytes = (await image.toByteData(format: ui.ImageByteFormat.png))!
          .buffer
          .asUint8List();
      image.dispose();
      picture.dispose();
    });
    debugNetworkImageHttpClientProvider = () => ImageClient(bytes);
    final repository = PhotoRepository((_) async => photo);
    await tester.pumpWidget(page(repository));
    await tester.runAsync(() async {
      await tester.pump();
      await Future<void>.delayed(const Duration(milliseconds: 100));
    });
    await tester.pumpAndSettle();
    final rendered = tester.widget<RawImage>(find.byType(RawImage));
    expect(rendered.image, isNotNull);
    expect(
        find.text('Photo: Google Places - Hotel Photographer'), findsOneWidget);
    expect(find.text('Photo unavailable'), findsNothing);
    expect(tester.getSize(find.byType(ClipRRect)), const Size(288, 180));
    expect(tester.takeException(), isNull);
    debugNetworkImageHttpClientProvider = null;
  });

  testWidgets('changing hotel never leaves the previous hotel photo in place',
      (tester) async {
    final pending = Completer<HotelPhoto?>();
    final repository = PhotoRepository(
        (id) => id == 'second' ? pending.future : Future.value(null));
    await tester.pumpWidget(page(repository));
    await tester.pumpAndSettle();
    await tester.pumpWidget(page(repository, id: 'second'));
    expect(repository.ids, ['j-hotel', 'second']);
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
    expect(find.byType(Image), findsNothing);
    pending.complete(null);
    await tester.pumpAndSettle();
  });

  testWidgets('a broken image URL has a retry control without crashing',
      (tester) async {
    final client = ImageClient(Uint8List(0), status: 404);
    debugNetworkImageHttpClientProvider = () => client;
    await tester.pumpWidget(page(PhotoRepository((_) async => photo)));
    await tester.pumpAndSettle();
    expect(find.text('Photo unavailable'), findsOneWidget);
    expect(find.byTooltip('Retry hotel photo'), findsOneWidget);
    await tester.tap(find.byTooltip('Retry hotel photo'));
    await tester.pumpAndSettle();
    expect(client.requests, 2);
    expect(tester.takeException(), isNull);
    debugNetworkImageHttpClientProvider = null;
  });
}
