import 'package:flutter/material.dart';

import '../core/config/app_config.dart';
import '../core/session/app_session.dart';
import '../core/storage/user_library.dart';
import '../features/auth/presentation/auth_pages.dart';
import 'app_shell.dart';
import '../core/theme/app_theme.dart';
import '../features/camera/data/remote_cloud_vision_repository.dart';
import '../features/camera/domain/visual_search_repository.dart';
import '../features/camera/presentation/camera_search_page.dart';
import '../features/candidates/data/remote_hotel_photo_repository.dart';
import '../features/candidates/domain/hotel_photo_repository.dart';
import '../features/candidates/presentation/candidate_confirmation_page.dart';
import '../features/hotel/presentation/hotel_overview_page.dart';
import '../features/search/data/mock_hotel_repository.dart';
import '../features/search/data/remote_hotel_repository.dart';
import '../features/search/domain/hotel_repository.dart';

abstract final class AppRoutes {
  static const discovery = '/';
  static const cameraSearch = '/camera-search';
  static const candidates = '/candidates';
  static const hotelOverview = '/hotel-overview';
}

class HereWeGoApp extends StatelessWidget {
  const HereWeGoApp({
    super.key,
    this.repository,
    this.visualSearchRepository,
    this.hotelPhotoRepository,
    this.showEntryFlow = false,
  });

  final HotelRepository? repository;
  final VisualSearchRepository? visualSearchRepository;
  final HotelPhotoRepository? hotelPhotoRepository;

  /// When true, onboarding and sign-in are shown before the app shell.
  /// Off by default so tests and embedded uses open directly on Home.
  final bool showEntryFlow;

  @override
  Widget build(BuildContext context) {
    final hotelRepository = repository ??
        (AppConfig.usesRemoteApi
            ? RemoteHotelRepository(baseUrl: AppConfig.apiBaseUrl)
            : MockHotelRepository());
    final cloudVisionRepository = visualSearchRepository ??
        RemoteCloudVisionRepository(baseUrl: AppConfig.apiBaseUrl);
    final photoRepository = hotelPhotoRepository ??
        (repository == null && AppConfig.usesRemoteApi
            ? RemoteHotelPhotoRepository(baseUrl: AppConfig.apiBaseUrl)
            : null);

    return MaterialApp(
      debugShowCheckedModeBanner: false,
      title: 'herewego',
      theme: AppTheme.light(),
      initialRoute: AppRoutes.discovery,
      onGenerateRoute: (settings) {
        switch (settings.name) {
          case AppRoutes.discovery:
            return MaterialPageRoute<void>(
              settings: settings,
              builder: (_) => showEntryFlow
                  ? _EntryGate(
                      repository: hotelRepository,
                      photoRepository: photoRepository,
                    )
                  : AppShell(
                      repository: hotelRepository,
                      photoRepository: photoRepository,
                    ),
            );
          case AppRoutes.cameraSearch:
            return MaterialPageRoute<void>(
              settings: settings,
              builder: (_) => CameraSearchPage(
                repository: cloudVisionRepository,
                filters: settings.arguments as Set<String>? ?? const {},
              ),
            );
          case AppRoutes.candidates:
            final arguments = settings.arguments;
            if (arguments is! CandidatePageArguments) {
              return _invalidRoute(settings, 'Candidate data is unavailable.');
            }
            return MaterialPageRoute<void>(
              settings: settings,
              builder: (_) => CandidateConfirmationPage(
                arguments: arguments,
                photoRepository: photoRepository,
              ),
            );
          case AppRoutes.hotelOverview:
            final arguments = settings.arguments;
            if (arguments is! HotelOverviewArguments) {
              return _invalidRoute(settings, 'Hotel data is unavailable.');
            }
            return MaterialPageRoute<void>(
              settings: settings,
              builder: (_) => HotelOverviewPage(
                arguments: arguments,
                photoRepository: photoRepository,
              ),
            );
          default:
            return _invalidRoute(settings, 'This screen is not available.');
        }
      },
    );
  }

  MaterialPageRoute<void> _invalidRoute(
      RouteSettings settings, String message) {
    return MaterialPageRoute<void>(
      settings: settings,
      builder: (_) => Scaffold(
        appBar: AppBar(title: const Text('herewego')),
        body: Center(child: Text(message)),
      ),
    );
  }
}

/// Chooses onboarding, sign-in or the app shell from the local session.
class _EntryGate extends StatefulWidget {
  const _EntryGate({required this.repository, this.photoRepository});

  final HotelRepository repository;
  final HotelPhotoRepository? photoRepository;

  @override
  State<_EntryGate> createState() => _EntryGateState();
}

class _EntryGateState extends State<_EntryGate> {
  @override
  void initState() {
    super.initState();
    AppSession.instance.load();
    UserLibrary.instance.load();
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: AppSession.instance,
      builder: (context, _) {
        final session = AppSession.instance;
        if (!session.loaded) {
          return const Scaffold(
              body: Center(child: CircularProgressIndicator()));
        }
        if (!session.onboardingDone) return const OnboardingPage();
        if (!session.signedIn) return const LoginPage();
        return AppShell(
          repository: widget.repository,
          photoRepository: widget.photoRepository,
        );
      },
    );
  }
}
