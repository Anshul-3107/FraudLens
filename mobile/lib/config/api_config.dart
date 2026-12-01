import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

class ApiConfig {
  static const String _kPrefBaseUrlKey = 'fraudlens_api_base_url';

  // Live Railway production backend endpoint
  static const String productionBaseUrl =
      'https://fraudlens-production-b8753820.up.railway.app';

  // Build-time override via --dart-define=API_BASE_URL=https://...
  static const String _dartDefineBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
  );

  // Build-time flag to select Android emulator loopback (10.0.2.2):
  // e.g. flutter run --dart-define=USE_ANDROID_EMULATOR=true
  static const bool _useAndroidEmulator = bool.fromEnvironment(
    'USE_ANDROID_EMULATOR',
    defaultValue: false,
  );

  static String get defaultBaseUrl {
    if (_dartDefineBaseUrl.isNotEmpty) {
      return _dartDefineBaseUrl;
    }
    if (kReleaseMode) {
      return productionBaseUrl;
    }
    // Android emulator loopback vs physical Android device over USB reverse forwarding
    if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
      if (_useAndroidEmulator) {
        return 'http://10.0.2.2:8000';
      }
      return productionBaseUrl;
    }
    return productionBaseUrl;
  }

  static String _activeBaseUrl = '';

  static String get baseUrl {
    if (_activeBaseUrl.isNotEmpty) {
      return _activeBaseUrl;
    }
    return defaultBaseUrl;
  }

  static Future<void> initialize() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString(_kPrefBaseUrlKey);
    // If a physical Android device had previously saved a local development endpoint
    // (10.0.2.2 or 127.0.0.1), clear it so it transparently connects to the live production Railway endpoint.
    if (saved != null &&
        (saved.trim() == 'http://10.0.2.2:8000' ||
            saved.trim() == 'http://127.0.0.1:8000' ||
            saved.trim().contains('localhost')) &&
        (kReleaseMode || !_useAndroidEmulator)) {
      await prefs.remove(_kPrefBaseUrlKey);
      _activeBaseUrl = defaultBaseUrl;
    } else if (saved != null && saved.trim().isNotEmpty) {
      final candidate = Uri.tryParse(saved.trim());
      if (kReleaseMode && (candidate == null || !candidate.isScheme('https'))) {
        await prefs.remove(_kPrefBaseUrlKey);
        _activeBaseUrl = defaultBaseUrl;
      } else {
        _activeBaseUrl = saved.trim();
      }
    } else {
      _activeBaseUrl = defaultBaseUrl;
    }
  }

  static Future<void> setBaseUrl(String newUrl) async {
    var sanitized = newUrl.trim();
    while (sanitized.endsWith('/')) {
      sanitized = sanitized.substring(0, sanitized.length - 1);
    }
    final parsed = Uri.tryParse(sanitized);
    if (kReleaseMode && (parsed == null || !parsed.isScheme('https'))) {
      throw ArgumentError('Only HTTPS URLs are permitted in release builds.');
    }
    _activeBaseUrl = sanitized;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_kPrefBaseUrlKey, sanitized);
  }

  static Future<void> resetToDefault() async {
    _activeBaseUrl = defaultBaseUrl;
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_kPrefBaseUrlKey);
  }

  // Endpoints
  static String get healthUrl => '$baseUrl/api/health/';
  static String get registerUrl => '$baseUrl/api/auth/register/';
  static String get loginUrl => '$baseUrl/api/auth/login/';
  static String get logoutUrl => '$baseUrl/api/auth/logout/';
  static String get meUrl => '$baseUrl/api/auth/me/';
  static String get avatarUrl => '$baseUrl/api/auth/avatar/';
  static String get changePasswordUrl => '$baseUrl/api/auth/change-password/';
  static String get linkBankUrl => '$baseUrl/api/accounts/link-bank/';
  static String get summaryUrl => '$baseUrl/api/summary/';
  static String get cardsUrl => '$baseUrl/api/cards/';
  static String get transactionsUrl => '$baseUrl/api/transactions/';
  static String get processNotificationUrl =>
      '$baseUrl/api/transactions/process_notification/';
  static String get alertsUrl => '$baseUrl/api/alerts/';
  static String get investigationsUrl => '$baseUrl/api/investigations/';
  static String get exchangeRatesUrl => '$baseUrl/api/exchange-rates/';

  static String alertInvestigateUrl(int alertId) =>
      '$baseUrl/api/alerts/$alertId/investigate/';
  static String transactionDetailUrl(int transactionId) =>
      '$baseUrl/api/transactions/$transactionId/';
  static String alertDetailUrl(int alertId) => '$baseUrl/api/alerts/$alertId/';
}
