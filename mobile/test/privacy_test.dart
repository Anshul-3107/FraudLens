import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:fraudlens/config/app_theme.dart';
import 'package:fraudlens/screens/profile/privacy_screen.dart';

void main() {
  Widget app(Widget home) => MaterialApp(theme: AppTheme.darkTheme, home: home);
  Widget gate(int id) =>
      app(FirstLoginGate(userId: id, child: const Text('Home')));

  testWidgets(
    'First login waits for acknowledgement per account and permits reading the policy',
    (tester) async {
      SharedPreferences.setMockInitialValues({});
      await tester.binding.setSurfaceSize(const Size(320, 640));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      await tester.pumpWidget(gate(1));
      await tester.pumpAndSettle();
      expect(find.text('Home'), findsNothing);
      expect(find.text('Safety Disclaimer'), findsOneWidget);
      final policy = find.text('Read Privacy Policy');
      await tester.scrollUntilVisible(policy.hitTestable(), 200);
      await tester.tap(policy);
      await tester.pumpAndSettle();
      expect(find.text('Privacy Policy'), findsOneWidget);
      await tester.pageBack();
      await tester.pumpAndSettle();
      expect(find.text('Home'), findsNothing);
      await tester.scrollUntilVisible(
        find.byType(FilledButton).hitTestable(),
        100,
      );
      await tester.tap(find.byType(FilledButton));
      await tester.pumpAndSettle();
      expect(find.text('Home'), findsOneWidget);
      await tester.pumpWidget(gate(2));
      await tester.pumpAndSettle();
      expect(find.text('Safety Disclaimer'), findsOneWidget);
      await tester.pumpWidget(gate(1));
      await tester.pumpAndSettle();
      expect(find.text('Home'), findsOneWidget);
    },
  );

  testWidgets(
    'Detection checks permissions on resume and opens settings for enabled SMS',
    (tester) async {
      const channel = MethodChannel(
        'com.fraudlens.fraudlens/notification_listener',
      );
      final messenger = tester.binding.defaultBinaryMessenger;
      bool sms = false;
      final calls = <String>[];
      messenger.setMockMethodCallHandler(channel, (call) async {
        calls.add(call.method);
        return call.method == 'isSmsPermissionGranted' && sms;
      });
      addTearDown(() => messenger.setMockMethodCallHandler(channel, null));
      await tester.pumpWidget(app(const PaymentDetectionScreen()));
      await tester.pumpAndSettle();
      expect(find.text('Off'), findsNWidgets(3));
      expect(calls.every((method) => method.startsWith('is')), isTrue);
      await tester.tap(find.text('Bank SMS'));
      await tester.pumpAndSettle();
      expect(calls, contains('requestSmsPermission'));
      sms = true;
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pumpAndSettle();
      expect(find.text('On'), findsOneWidget);
      await tester.tap(find.text('Bank SMS'));
      await tester.pumpAndSettle();
      expect(calls, contains('openAppSettings'));
    },
  );
}
