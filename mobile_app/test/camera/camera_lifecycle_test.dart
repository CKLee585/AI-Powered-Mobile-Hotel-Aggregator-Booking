import 'dart:async';
import 'dart:typed_data';

import 'package:camera_platform_interface/camera_platform_interface.dart';
import 'package:cp2/features/camera/domain/visual_search_repository.dart';
import 'package:cp2/features/camera/presentation/camera_search_page.dart';
import 'package:cp2/features/search/domain/hotel_candidate.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  final binding = TestWidgetsFlutterBinding.ensureInitialized();
  late CameraPlatform original;
  late _FakeCamera camera;

  setUp(() {
    original = CameraPlatform.instance;
    camera = _FakeCamera();
    CameraPlatform.instance = camera;
  });
  tearDown(() => CameraPlatform.instance = original);

  Future<void> open(WidgetTester tester, _Search repository) async {
    tester.view.physicalSize = const Size(400, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(MaterialApp(
      home: CameraSearchPage(repository: repository),
    ));
    await tester.pump();
  }

  Future<void> close(WidgetTester tester) async {
    await tester.pumpWidget(const SizedBox());
    await tester.pump();
  }

  testWidgets('camera restarts after returning from inactive state',
      (tester) async {
    await open(tester, _Search());
    expect(camera.active, hasLength(1));
    binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    await tester.pump();
    expect(camera.active, isEmpty);
    binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pumpAndSettle();
    expect(camera.created, 2);
    expect(camera.active, hasLength(1));
    expect(find.byKey(const Key('camera-preview')), findsOneWidget);
    await close(tester);
    expect(camera.active, isEmpty);
  });

  testWidgets('leaving during initialization releases the late camera',
      (tester) async {
    camera.initializationGate = Completer<void>();
    await open(tester, _Search());
    expect(camera.created, 1);
    await close(tester);
    camera.initializationGate!.complete();
    await tester.pump();
    expect(camera.active, isEmpty);
    expect(camera.disposed, [1]);
    expect(tester.takeException(), isNull);
  });

  testWidgets('overlapping pause and resume cannot retain two sessions',
      (tester) async {
    final gate = Completer<void>();
    camera.initializationGate = gate;
    await open(tester, _Search());
    binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    gate.complete();
    camera.initializationGate = null;
    await tester.pumpAndSettle();
    expect(camera.created, 2);
    expect(camera.disposed, [1]);
    expect(camera.maxActive, 1);
    expect(camera.active, hasLength(1));
    await close(tester);
  });

  testWidgets('rapid switch taps do not create duplicate native sessions',
      (tester) async {
    await open(tester, _Search());
    await tester.tap(find.byTooltip('Switch'));
    await tester.tap(find.byTooltip('Switch'));
    await tester.pumpAndSettle();
    expect(camera.created, 2);
    expect(camera.maxActive, 1);
    await close(tester);
  });

  testWidgets('capture is single-flight and releases preview during analysis',
      (tester) async {
    final search = _Search();
    await open(tester, search);
    final shutter = find.bySemanticsLabel('Capture hotel image');
    await tester.tap(shutter);
    await tester.tap(shutter);
    await tester.pump();
    expect(camera.captures, 1);
    expect(search.calls, 1);
    expect(camera.active, isEmpty);
    expect(find.text('Analyzing hotel image...'), findsOneWidget);
    await close(tester);
    search.result.complete(const VisualSearchResult(
      candidates: [],
      detectedClues: [],
      recognitionSource: 'test',
    ));
    await tester.pump();
    expect(tester.takeException(), isNull);
  });
}

class _FakeCamera extends CameraPlatform {
  int created = 0;
  int captures = 0;
  int maxActive = 0;
  final active = <int>{};
  final disposed = <int>[];
  Completer<void>? initializationGate;

  @override
  Future<List<CameraDescription>> availableCameras() async => const [
        CameraDescription(
            name: 'back',
            lensDirection: CameraLensDirection.back,
            sensorOrientation: 90),
        CameraDescription(
            name: 'front',
            lensDirection: CameraLensDirection.front,
            sensorOrientation: 90),
      ];

  @override
  Future<int> createCameraWithSettings(
          CameraDescription description, MediaSettings settings) async =>
      ++created;

  @override
  Future<void> initializeCamera(int cameraId,
      {ImageFormatGroup imageFormatGroup = ImageFormatGroup.unknown}) async {
    await initializationGate?.future;
    active.add(cameraId);
    if (active.length > maxActive) maxActive = active.length;
  }

  @override
  Stream<CameraInitializedEvent> onCameraInitialized(int cameraId) =>
      Stream.value(
        CameraInitializedEvent(
            cameraId, 640, 480, ExposureMode.auto, true, FocusMode.auto, true),
      );

  @override
  Stream<DeviceOrientationChangedEvent> onDeviceOrientationChanged() =>
      const Stream.empty();

  @override
  Widget buildPreview(int cameraId) =>
      const ColoredBox(key: Key('camera-preview'), color: Colors.black);

  @override
  Future<void> dispose(int cameraId) async {
    disposed.add(cameraId);
    active.remove(cameraId);
  }

  @override
  Future<XFile> takePicture(int cameraId) async {
    captures++;
    return XFile.fromData(Uint8List.fromList([255, 216, 255, 217]),
        name: 'hotel.jpg');
  }
}

class _Search implements VisualSearchRepository {
  final result = Completer<VisualSearchResult>();
  int calls = 0;

  @override
  Future<VisualSearchResult> searchImage(Uint8List bytes,
      {required String filename, required CandidateSource source}) {
    calls++;
    return result.future;
  }
}
