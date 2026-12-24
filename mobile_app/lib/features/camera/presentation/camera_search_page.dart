import 'dart:async';
import 'dart:typed_data';

import 'package:camera/camera.dart';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../../../app/app.dart';
import '../../../core/storage/user_library.dart';
import '../../candidates/presentation/candidate_confirmation_page.dart';
import '../../search/domain/hotel_candidate.dart';
import '../domain/visual_search_repository.dart';

class CameraSearchPage extends StatefulWidget {
  const CameraSearchPage(
      {super.key, required this.repository, this.filters = const {}});

  final VisualSearchRepository repository;
  final Set<String> filters;

  @override
  State<CameraSearchPage> createState() => _CameraSearchPageState();
}

class _CameraSearchPageState extends State<CameraSearchPage>
    with WidgetsBindingObserver {
  final _imagePicker = ImagePicker();
  CameraController? _cameraController;
  List<CameraDescription> _cameras = const [];
  int _cameraIndex = 0;
  bool _isInitializing = true;
  bool _isProcessing = false;
  bool _isSelectingImage = false;
  bool _appActive = true;
  bool _flashEnabled = false;
  String? _cameraError;
  Uint8List? _previewImageBytes;
  int _cameraGeneration = 0;
  Future<void> _cameraWork = Future<void>.value();

  bool get _canPreview =>
      mounted && _appActive && !_isSelectingImage && !_isProcessing;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _initializeCamera();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    _appActive = state == AppLifecycleState.resumed;
    if (_appActive) {
      unawaited(_initializeCamera(cameraIndex: _cameraIndex));
    } else {
      unawaited(_releaseCamera());
    }
  }

  Future<void> _releaseCamera() {
    ++_cameraGeneration;
    final controller = _cameraController;
    _cameraController = null;
    if (mounted) setState(() => _isInitializing = false);
    _cameraWork = _cameraWork.then((_) => _disposeController(controller));
    return _cameraWork;
  }

  Future<void> _disposeController(CameraController? controller) async {
    try {
      await controller?.dispose();
    } on Exception {
      // The OS may already have closed the camera while the app was inactive.
    }
  }

  Future<void> _initializeCamera({int cameraIndex = 0}) {
    if (!_canPreview) return Future<void>.value();
    final generation = ++_cameraGeneration;
    setState(() {
      _isInitializing = true;
      _cameraError = null;
    });
    // Serialize native camera changes; discard initialization completed after
    // a lifecycle change instead of retaining a second camera session.
    _cameraWork = _cameraWork.then(
      (_) => _openCamera(cameraIndex, generation),
    );
    return _cameraWork;
  }

  Future<void> _openCamera(int cameraIndex, int generation) async {
    if (!_canPreview || generation != _cameraGeneration) return;
    CameraController? controller;

    try {
      final cameras = await availableCameras();
      if (!_canPreview || generation != _cameraGeneration) return;
      if (cameras.isEmpty) {
        throw CameraException(
          'no_camera',
          'No camera is available on this device.',
        );
      }

      _cameras = cameras;
      _cameraIndex = cameraIndex.clamp(0, cameras.length - 1);
      final previousController = _cameraController;
      _cameraController = null;
      await _disposeController(previousController);

      controller = CameraController(
        cameras[_cameraIndex],
        ResolutionPreset.medium,
        enableAudio: false,
        imageFormatGroup: ImageFormatGroup.jpeg,
      );
      await controller.initialize();
      if (!_canPreview || generation != _cameraGeneration) return;

      setState(() {
        _cameraController = controller;
        _isInitializing = false;
        _flashEnabled = false;
      });
      controller = null;
    } on CameraException catch (error) {
      if (!mounted || generation != _cameraGeneration) return;
      setState(() {
        _isInitializing = false;
        _cameraError = _friendlyCameraError(error);
      });
    } catch (_) {
      if (!mounted || generation != _cameraGeneration) return;
      setState(() {
        _isInitializing = false;
        _cameraError =
            'The camera could not start. Use a stored image instead.';
      });
    } finally {
      await _disposeController(controller);
    }
  }

  String _friendlyCameraError(CameraException error) {
    return switch (error.code) {
      'CameraAccessDenied' ||
      'CameraAccessDeniedWithoutPrompt' =>
        'Camera access is off. Allow camera permission in Android settings or use the gallery.',
      _ => 'The camera could not start. Use a stored image instead.',
    };
  }

  Future<void> _captureImage() async {
    if (_isSelectingImage || _isProcessing) return;
    final controller = _cameraController;
    if (controller == null || !controller.value.isInitialized) {
      await _useSystemCamera();
      return;
    }

    setState(() => _isSelectingImage = true);
    try {
      final image = await controller.takePicture();
      if (!mounted) return;
      await _processImage(image, CandidateSource.camera);
    } on CameraException {
      if (!mounted) return;
      setState(() => _isSelectingImage = false);
      await _useSystemCamera();
    } finally {
      if (mounted) {
        setState(() => _isSelectingImage = false);
        if (_cameraController == null) {
          unawaited(_initializeCamera(cameraIndex: _cameraIndex));
        }
      }
    }
  }

  Future<void> _useSystemCamera() => _selectImage(ImageSource.camera);

  Future<void> _pickFromGallery() => _selectImage(ImageSource.gallery);

  Future<void> _selectImage(ImageSource source) async {
    if (_isSelectingImage || _isProcessing) return;
    setState(() => _isSelectingImage = true);
    try {
      await _releaseCamera();
      if (!mounted) return;
      final image = await _imagePicker.pickImage(
        source: source,
        maxWidth: 1800,
        maxHeight: 1800,
        imageQuality: 88,
      );
      if (!mounted || image == null) return;
      await _processImage(
        image,
        source == ImageSource.camera
            ? CandidateSource.camera
            : CandidateSource.gallery,
      );
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
              content:
                  Text('The image picker could not open. Please try again.')),
        );
      }
    } finally {
      if (mounted) {
        setState(() => _isSelectingImage = false);
        unawaited(_initializeCamera(cameraIndex: _cameraIndex));
      }
    }
  }

  Future<void> _processImage(XFile image, CandidateSource source) async {
    if (!mounted || _isProcessing) return;
    setState(() => _isProcessing = true);
    try {
      await _releaseCamera();
      if (!mounted) return;
      if (await image.length() > 6 * 1024 * 1024) {
        throw const VisualSearchException(
          'The selected image is too large. Choose an image smaller than 6 MB.',
        );
      }
      final imageBytes = await image.readAsBytes();
      if (mounted) {
        setState(() => _previewImageBytes = imageBytes);
      }
      final result = await widget.repository.searchImage(
        imageBytes,
        filename: image.name,
        source: source,
      );
      if (!mounted) return;
      UserLibrary.instance.addScan(ScanRecord(
        hotelId:
            result.candidates.isEmpty ? null : result.candidates.first.id,
        label: result.candidates.isEmpty
            ? 'Unknown Scan'
            : result.candidates.first.name,
        scannedAt: DateTime.now(),
        matches: result.candidates.length,
        source: source.name,
      ));
      if (result.candidates.isEmpty) {
        throw const VisualSearchException(
          'No hotel candidates matched this image. Try a closer signboard photo.',
        );
      }
      await Navigator.of(context).pushNamed(
        AppRoutes.candidates,
        arguments: CandidatePageArguments.image(
          source: source,
          candidates: result.candidates,
          filters: widget.filters,
          detectedClues: result.detectedClues,
          recognitionSource: result.recognitionSource,
          detectedLocation: result.detectedLocation,
          detectedRegionCode: result.detectedRegionCode,
          locationEvidenceSource: result.locationEvidenceSource,
          scannedImageBytes: imageBytes,
        ),
      );
    } on VisualSearchException catch (error) {
      if (!mounted) return;
      setState(() => _isProcessing = false);
      await _showImageSearchFailure(
        error,
        image: image,
        source: source,
        previewBytes: _previewImageBytes,
      );
    } catch (_) {
      if (!mounted) return;
      setState(() => _isProcessing = false);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('The selected image could not be analyzed.'),
        ),
      );
    } finally {
      if (mounted) {
        setState(() {
          _isProcessing = false;
          _previewImageBytes = null;
        });
      }
    }
  }

  Future<void> _showImageSearchFailure(
    VisualSearchException error, {
    required XFile image,
    required CandidateSource source,
    Uint8List? previewBytes,
  }) async {
    final action = await showDialog<_ImageFailureAction>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        icon: const Icon(Icons.image_search_outlined),
        title: const Text('Could not match image'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (previewBytes != null && previewBytes.isNotEmpty) ...[
              ClipRRect(
                borderRadius: BorderRadius.circular(12),
                child: Image.memory(
                  previewBytes,
                  width: 190,
                  height: 112,
                  fit: BoxFit.cover,
                  semanticLabel: 'Selected hotel photo',
                  errorBuilder: (_, __, ___) => const SizedBox.shrink(),
                ),
              ),
              const SizedBox(height: 12),
            ],
            Text(error.userMessage),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(
              _ImageFailureAction.textSearch,
            ),
            child: const Text('Use text search'),
          ),
          FilledButton.icon(
            onPressed: () => Navigator.of(dialogContext).pop(
              _ImageFailureAction.retry,
            ),
            icon: const Icon(Icons.refresh),
            label: const Text('Retry'),
          ),
        ],
      ),
    );
    if (!mounted) return;
    if (action == _ImageFailureAction.retry) {
      await _processImage(image, source);
    } else if (action == _ImageFailureAction.textSearch) {
      Navigator.of(context).popUntil((route) => route.isFirst);
    }
  }

  Future<void> _toggleFlash() async {
    final controller = _cameraController;
    if (controller == null || !controller.value.isInitialized) return;
    final nextValue = !_flashEnabled;
    try {
      await controller
          .setFlashMode(nextValue ? FlashMode.torch : FlashMode.off);
      if (mounted && controller == _cameraController) {
        setState(() => _flashEnabled = nextValue);
      }
    } on CameraException {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
              content: Text('Flash is not available on this camera.')),
        );
      }
    }
  }

  Future<void> _switchCamera() async {
    if (_cameras.length < 2 || _isInitializing || !_canPreview) return;
    final nextIndex = (_cameraIndex + 1) % _cameras.length;
    await _initializeCamera(cameraIndex: nextIndex);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    ++_cameraGeneration;
    final controller = _cameraController;
    _cameraController = null;
    _cameraWork = _cameraWork.then((_) => _disposeController(controller));
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.black,
      body: Stack(
        fit: StackFit.expand,
        children: [
          _CameraSurface(
            controller: _cameraController,
            isInitializing: _isInitializing,
            error: _cameraError,
            onFallbackCamera: _useSystemCamera,
          ),
          const _ViewfinderOverlay(),
          SafeArea(
            child: Align(
              alignment: Alignment.topCenter,
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Row(
                  children: [
                    _CircleControl(
                      tooltip: 'Back',
                      onPressed: () => Navigator.of(context).pop(),
                      icon: Icons.arrow_back,
                    ),
                    const Spacer(),
                    _CircleControl(
                      tooltip:
                          _flashEnabled ? 'Turn flash off' : 'Turn flash on',
                      onPressed: _toggleFlash,
                      icon: _flashEnabled ? Icons.flash_on : Icons.flash_off,
                    ),
                  ],
                ),
              ),
            ),
          ),
          SafeArea(
            child: Align(
              alignment: Alignment.bottomCenter,
              child: Container(
                color: Colors.black.withValues(alpha: 0.55),
                padding: const EdgeInsets.fromLTRB(28, 14, 28, 24),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    _LabeledControl(
                      label: 'Gallery',
                      icon: Icons.photo_library_outlined,
                      onPressed: _pickFromGallery,
                    ),
                    Semantics(
                      button: true,
                      label: 'Capture hotel image',
                      child: InkResponse(
                        onTap: _isProcessing ||
                                _isSelectingImage ||
                                _isInitializing
                            ? null
                            : _captureImage,
                        radius: 42,
                        child: Container(
                          width: 74,
                          height: 74,
                          padding: const EdgeInsets.all(6),
                          decoration: const BoxDecoration(
                            color: Colors.white,
                            shape: BoxShape.circle,
                          ),
                          child: Container(
                            decoration: const BoxDecoration(
                              color: Color(0xFF2563FF),
                              shape: BoxShape.circle,
                            ),
                          ),
                        ),
                      ),
                    ),
                    _LabeledControl(
                      label: 'Switch',
                      icon: Icons.cameraswitch_outlined,
                      onPressed: _switchCamera,
                    ),
                  ],
                ),
              ),
            ),
          ),
          if (_isProcessing)
            ColoredBox(
              color: Colors.black.withValues(alpha: 0.68),
              child: Center(
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 24),
                  child: Card(
                    child: Padding(
                      padding: const EdgeInsets.symmetric(
                          horizontal: 24, vertical: 20),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          if (_previewImageBytes != null &&
                              _previewImageBytes!.isNotEmpty) ...[
                            ClipRRect(
                              borderRadius: BorderRadius.circular(12),
                              child: Image.memory(
                                _previewImageBytes!,
                                width: 170,
                                height: 108,
                                fit: BoxFit.cover,
                                semanticLabel: 'Scanning hotel photo',
                                errorBuilder: (_, __, ___) =>
                                    const SizedBox.shrink(),
                              ),
                            ),
                            const SizedBox(height: 14),
                          ],
                          const CircularProgressIndicator(),
                          const SizedBox(height: 14),
                          const Text(
                            'Analyzing hotel image...',
                            style: TextStyle(fontWeight: FontWeight.w700),
                          ),
                          const SizedBox(height: 4),
                          const Text(
                            'Google Cloud Vision checks text, landmarks and web matches.',
                            textAlign: TextAlign.center,
                          ),
                          const SizedBox(height: 4),
                          const Text(
                            'The image is sent through the protected herewego API. Google credentials remain on the backend.',
                            textAlign: TextAlign.center,
                            style: TextStyle(fontSize: 12),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

enum _ImageFailureAction { retry, textSearch }

class _CameraSurface extends StatelessWidget {
  const _CameraSurface({
    required this.controller,
    required this.isInitializing,
    required this.error,
    required this.onFallbackCamera,
  });

  final CameraController? controller;
  final bool isInitializing;
  final String? error;
  final VoidCallback onFallbackCamera;

  @override
  Widget build(BuildContext context) {
    if (controller != null && controller!.value.isInitialized) {
      return Center(child: CameraPreview(controller!));
    }

    return ColoredBox(
      color: const Color(0xFF152238),
      child: Center(
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (isInitializing) ...[
                const CircularProgressIndicator(color: Colors.white),
                const SizedBox(height: 16),
                const Text(
                  'Starting camera...',
                  style: TextStyle(color: Colors.white),
                ),
              ] else ...[
                const Icon(
                  Icons.no_photography_outlined,
                  color: Colors.white,
                  size: 44,
                ),
                const SizedBox(height: 12),
                Text(
                  error ?? 'Camera preview is unavailable.',
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: Colors.white),
                ),
                const SizedBox(height: 16),
                FilledButton.icon(
                  onPressed: onFallbackCamera,
                  icon: const Icon(Icons.photo_camera_outlined),
                  label: const Text('Use system camera'),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _ViewfinderOverlay extends StatelessWidget {
  const _ViewfinderOverlay();

  @override
  Widget build(BuildContext context) {
    return IgnorePointer(
      child: SafeArea(
        child: Center(
          child: Padding(
            padding: const EdgeInsets.only(bottom: 70),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Container(
                  width: 286,
                  height: 340,
                  decoration: BoxDecoration(
                    border:
                        Border.all(color: const Color(0xFF2563FF), width: 3),
                    borderRadius: BorderRadius.circular(16),
                  ),
                ),
                const SizedBox(height: 14),
                Container(
                  margin: const EdgeInsets.symmetric(horizontal: 32),
                  padding:
                      const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
                  decoration: BoxDecoration(
                    color: Colors.white.withValues(alpha: 0.92),
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: const Text(
                    'Align the hotel name or signboard text inside the frame.',
                    textAlign: TextAlign.center,
                    style: TextStyle(
                      color: Color(0xFF102A43),
                      fontSize: 14,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _CircleControl extends StatelessWidget {
  const _CircleControl({
    required this.tooltip,
    required this.onPressed,
    required this.icon,
  });

  final String tooltip;
  final VoidCallback onPressed;
  final IconData icon;

  @override
  Widget build(BuildContext context) {
    return IconButton.filledTonal(
      tooltip: tooltip,
      onPressed: onPressed,
      style: IconButton.styleFrom(
        backgroundColor: Colors.black.withValues(alpha: 0.55),
        foregroundColor: Colors.white,
      ),
      icon: Icon(icon),
    );
  }
}

class _LabeledControl extends StatelessWidget {
  const _LabeledControl({
    required this.label,
    required this.icon,
    required this.onPressed,
  });

  final String label;
  final IconData icon;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: 70,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          IconButton(
            tooltip: label,
            onPressed: onPressed,
            color: Colors.white,
            icon: Icon(icon),
          ),
          Text(
            label,
            style: const TextStyle(color: Colors.white, fontSize: 12),
          ),
        ],
      ),
    );
  }
}
