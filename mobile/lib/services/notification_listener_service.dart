import 'dart:async';

import 'package:flutter/services.dart';

import 'upi_parser.dart';

class NotificationListenerService {
  static const MethodChannel _channel = MethodChannel(
    'com.fraudlens.fraudlens/notification_listener',
  );

  final StreamController<ParsedUpiNotification> _notificationController =
      StreamController<ParsedUpiNotification>.broadcast();

  Stream<ParsedUpiNotification> get onUpiPaymentCaptured =>
      _notificationController.stream;

  static final NotificationListenerService instance =
      NotificationListenerService._internal();

  NotificationListenerService._internal() {
    _channel.setMethodCallHandler(_handleMethodCall);
  }

  bool _emitFromRawMap(Map<dynamic, dynamic> raw) {
    final data = Map<String, dynamic>.from(raw);
    final pkg = data['package_name'] as String? ?? '';
    final title = data['title'] as String? ?? '';
    final text = data['text'] as String? ?? '';
    final source = data['source'] as String? ?? 'notification';

    final parsed = UpiParser.parse(
      packageName: pkg,
      title: title,
      text: text,
      source: source,
    );

    if (parsed != null) {
      _notificationController.add(parsed);
      return true;
    }
    return false;
  }

  Future<void> _handleMethodCall(MethodCall call) async {
    if (call.method == 'onNotificationReceived') {
      _emitFromRawMap(call.arguments as Map);
    }
  }

  /// Drains any UPI/Bank SMS events captured natively while Flutter was closed.
  Future<int> syncPendingEvents() async {
    try {
      final rawList = await _channel.invokeMethod<List<dynamic>>(
        'consumePendingEvents',
      );
      if (rawList == null || rawList.isEmpty) return 0;
      var emitted = 0;
      for (final item in rawList) {
        if (item is Map && _emitFromRawMap(item)) {
          emitted++;
        }
      }
      return emitted;
    } catch (_) {
      return 0;
    }
  }

  /// Check if the user has enabled Notification Access in Android Settings
  Future<bool> isPermissionGranted() async {
    try {
      final granted = await _channel.invokeMethod<bool>(
        'isNotificationListenerEnabled',
      );
      return granted ?? false;
    } catch (_) {
      return false;
    }
  }

  /// Open Android Notification Access settings screen for the user
  Future<void> requestPermission() async {
    try {
      await _channel.invokeMethod('openNotificationSettings');
    } catch (_) {}
  }

  Future<void> openAppSettings() async {
    await _channel.invokeMethod('openAppSettings');
  }

  /// Check if SMS Receive permission is granted
  Future<bool> isSmsPermissionGranted() async {
    try {
      final granted = await _channel.invokeMethod<bool>(
        'isSmsPermissionGranted',
      );
      return granted ?? false;
    } catch (_) {
      return false;
    }
  }

  /// Request SMS permission dialog
  Future<void> requestSmsPermission() async {
    try {
      await _channel.invokeMethod('requestSmsPermission');
    } catch (_) {}
  }

  /// Check if Location permission is granted
  Future<bool> isLocationPermissionGranted() async {
    try {
      final granted = await _channel.invokeMethod<bool>(
        'isLocationPermissionGranted',
      );
      return granted ?? false;
    } catch (_) {
      return false;
    }
  }

  /// Request Location permission dialog
  Future<void> requestLocationPermission() async {
    try {
      await _channel.invokeMethod('requestLocationPermission');
    } catch (_) {}
  }

  /// Get current GPS location and city name from device LocationManager
  Future<Map<String, dynamic>?> getCurrentLocation() async {
    try {
      final res = await _channel.invokeMethod('getCurrentLocation');
      if (res is Map) {
        return Map<String, dynamic>.from(res);
      }
      return null;
    } catch (_) {
      return null;
    }
  }

  void dispose() {
    _notificationController.close();
  }
}
