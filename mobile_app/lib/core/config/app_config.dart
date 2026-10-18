import 'package:flutter/foundation.dart';

abstract final class AppConfig {
  static const apiMode = String.fromEnvironment(
    'HEREWEGO_API_MODE',
    defaultValue: 'remote',
  );

  static const _configuredApiBaseUrl = String.fromEnvironment(
    'HEREWEGO_API_BASE_URL',
    defaultValue: '',
  );

  static bool get usesRemoteApi => apiMode.toLowerCase() == 'remote';

  static String get apiBaseUrl {
    final configuredUrl = _configuredApiBaseUrl.trim();
    if (configuredUrl.isNotEmpty) return configuredUrl;

    if (kIsWeb) return 'http://127.0.0.1:8000';
    return switch (defaultTargetPlatform) {
      TargetPlatform.android => 'http://10.0.2.2:8000',
      _ => 'http://127.0.0.1:8000',
    };
  }
}
