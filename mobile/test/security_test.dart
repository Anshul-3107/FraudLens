import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:fraudlens/config/api_config.dart';
import 'package:fraudlens/config/app_theme.dart';
import 'package:fraudlens/models/alert.dart';
import 'package:fraudlens/models/card.dart';
import 'package:fraudlens/models/paginated_response.dart';
import 'package:fraudlens/models/summary.dart';
import 'package:fraudlens/models/transaction.dart';
import 'package:fraudlens/models/user.dart';
import 'package:fraudlens/providers/alert_provider.dart';
import 'package:fraudlens/providers/auth_provider.dart';
import 'package:fraudlens/providers/card_provider.dart';
import 'package:fraudlens/providers/chat_provider.dart';
import 'package:fraudlens/providers/currency_provider.dart';
import 'package:fraudlens/providers/dashboard_provider.dart';
import 'package:fraudlens/providers/investigation_provider.dart';
import 'package:fraudlens/providers/theme_provider.dart';
import 'package:fraudlens/providers/transaction_provider.dart';
import 'package:fraudlens/screens/dashboard/dashboard_screen.dart';
import 'package:fraudlens/screens/profile/profile_screen.dart';
import 'package:fraudlens/services/alert_service.dart';
import 'package:fraudlens/services/api_client.dart';
import 'package:fraudlens/services/auth_service.dart';
import 'package:fraudlens/services/card_service.dart';
import 'package:fraudlens/services/notification_listener_service.dart';
import 'package:fraudlens/services/summary_service.dart';
import 'package:fraudlens/services/transaction_service.dart';
import 'package:fraudlens/services/upi_parser.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

class _FakeAuthService extends AuthService {
  UserMe? savedProfile;
  @override
  Future<void> saveUser(UserMe user) async {
    savedProfile = UserMe.fromJson(user.toJson());
  }

  String displayName = '';
  @override
  Future<UserMe> updateDisplayName(String name) {
    displayName = name;
    return getMe();
  }

  bool passwordChanged = false;
  bool accountDeleted = false;

  @override
  Future<UserMe> getMe() async => UserMe(
    id: 1,
    username: 'tester',
    displayName: displayName,
    email: 'tester@example.com',
    isStaff: false,
    cardCount: 1,
  );

  @override
  Future<void> changePassword({
    required String currentPassword,
    required String newPassword,
  }) async {
    passwordChanged = true;
    await saveToken('rotated_token_999');
  }

  @override
  Future<void> deleteAccount({required String password}) async {
    accountDeleted = true;
    await clearSession();
  }
}

class _FakeSummaryService extends SummaryService {
  @override
  Future<SummaryModel> getSummary({
    int? cardId,
    String? dateFrom,
    String? dateTo,
  }) async => SummaryModel(
    totalSpend: 1200,
    currency: 'INR',
    transactionCount: 4,
    alertsByStatus: AlertsByStatus(open: 1, inReview: 0, resolved: 1),
    byCategory: [CategorySpend(category: 'food_dining', total: 1200, count: 4)],
    monthly: [MonthlySpend(month: '2026-11', total: 1200, count: 4)],
  );
}

class _FakeCardService extends CardService {
  @override
  Future<List<CardModel>> getAllCards() async => const [];
}

class _FakeTxService extends TransactionService {
  @override
  Future<PaginatedResponse<TransactionModel>> getTransactions({
    int page = 1,
    int? cardId,
    String? category,
    String? search,
    String? dateFrom,
    String? dateTo,
    double? minAmount,
    bool? flagged,
  }) async => PaginatedResponse(count: 0, results: const []);
}

class _FakeAlertService extends AlertService {
  @override
  Future<PaginatedResponse<AlertModel>> getAlerts({
    int page = 1,
    String? status,
    int? cardId,
    double? minScore,
    String? ordering,
  }) async => PaginatedResponse(count: 0, results: const []);
}

void main() {
  GoogleFonts.config.allowRuntimeFetching = false;

  testWidgets('Warmup theme font bindings', (tester) async {
    await tester.pumpWidget(
      MaterialApp(theme: AppTheme.darkTheme, home: const SizedBox()),
    );
    await tester.pumpAndSettle();
    await tester.runAsync(() async {
      await Future<void>.delayed(const Duration(milliseconds: 100));
    });
    await tester.pump();
  });

  test('AuthService migrates legacy plaintext token to secure storage and removes SharedPreferences entry', () async {
    SharedPreferences.setMockInitialValues({
      'fraudlens_auth_token': 'legacy_secret_token_123',
      'fraudlens_user_cache': '{"id":7,"username":"alice","email":"alice@example.com","is_staff":false,"card_count":1}',
    });

    final auth = AuthService();
    final token = await auth.getStoredToken();
    final user = await auth.getStoredUser();

    expect(token, 'legacy_secret_token_123');
    expect(user?.username, 'alice');

    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getString('fraudlens_auth_token'), isNull);
    expect(prefs.getString('fraudlens_user_cache'), isNull);

    await auth.saveToken('fresh_token_456');
    expect(ApiClient.instance.authHeaders, {
      'Authorization': 'Token fresh_token_456',
    });
    await auth.saveUser(
      UserMe(
        id: 7,
        username: 'alice',
        email: 'alice@example.com',
        isStaff: false,
        cardCount: 1,
      ),
    );
    expect(prefs.getString('fraudlens_auth_token'), isNull);
    expect(prefs.getString('fraudlens_user_cache'), isNull);

    await auth.clearSession();
    expect(ApiClient.instance.authHeaders, isEmpty);
    expect(await auth.getStoredToken(), isNull);
  });

  test('NotificationListenerService syncPendingEvents drains queued native payments', () async {
    TestWidgetsFlutterBinding.ensureInitialized();
    const channel = MethodChannel(
      'com.fraudlens.fraudlens/notification_listener',
    );
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, (call) async {
          if (call.method == 'consumePendingEvents') {
            return [
              {
                'package_name': 'com.google.android.apps.nbu.paisa.user',
                'title': 'Google Pay',
                'text': 'Paid ₹500.00 to Starbucks using HDFC Bank •• 9719',
                'timestamp': 1795770000000,
                'source': 'notification',
              },
              {
                'package_name': 'com.whatsapp',
                'title': 'Friend',
                'text': 'Hey see you at 5pm',
                'timestamp': 1795770001000,
                'source': 'notification',
              },
              {
                'package_name': 'android.telephony.sms',
                'title': 'VK-HDFCBK',
                'text': 'Alert: INR 750.00 debited from HDFC Bank A/c ending 9719 on 09-NOV-26 to ZOMATO. Bal: INR 15,240.00',
                'timestamp': 1795770002000,
                'source': 'sms',
              },
            ];
          }
          return null;
        });

    addTearDown(() {
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(channel, null);
    });

    final captured = <ParsedUpiNotification>[];
    final sub = NotificationListenerService.instance.onUpiPaymentCaptured
        .listen(captured.add);
    addTearDown(sub.cancel);

    final emittedCount = await NotificationListenerService.instance
        .syncPendingEvents();
    await Future<void>.delayed(Duration.zero);

    expect(emittedCount, 2);
    expect(captured.length, 2);
    expect(captured[0].amount, 500.0);
    expect(captured[0].source, 'notification');
    expect(captured[1].amount, 750.0);
    expect(captured[1].source, 'sms');
    expect(ApiConfig.changePasswordUrl, endsWith('/api/auth/change-password/'));
  });

  testWidgets(
    'ProfileScreen exposes Change Password and Delete Account actions',
    (tester) async {
      await tester.binding.setSurfaceSize(const Size(320, 960));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      SharedPreferences.setMockInitialValues({});
      final fakeAuth = _FakeAuthService();
      final authProvider = AuthProvider(authService: fakeAuth);

      await tester.pumpWidget(
        MultiProvider(
          providers: [
            ChangeNotifierProvider(create: (_) => ThemeProvider()),
            ChangeNotifierProvider.value(value: authProvider),
            ChangeNotifierProvider(create: (_) => CurrencyProvider()),
          ],
          child: MaterialApp(
            theme: AppTheme.darkTheme,
            home: const MediaQuery(
              data: MediaQueryData(size: Size(320, 960)),
              child: ProfileScreen(),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(
        tester.getTopLeft(find.byType(SingleChildScrollView).first).dy,
        tester.getBottomLeft(find.byType(AppBar)).dy,
      );
      expect(find.text('Themes'), findsOneWidget);
      expect(find.text('Currency & Region'), findsNothing);
      expect(find.text('Delete Account'), findsNothing);
      expect(find.text('Sign Out'), findsNothing);
      await tester.tap(find.text('Manage account'));
      await tester.pumpAndSettle();
      expect(
        tester.getTopLeft(find.byType(SingleChildScrollView).first).dy,
        tester.getBottomLeft(find.byType(AppBar)).dy,
      );
      await tester.tap(find.text('Display Name'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField), '  Anshul  ');
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(authProvider.user!.visibleName, 'Anshul');
      expect(authProvider.user!.username, 'tester');
      expect(find.byType(AlertDialog), findsNothing);
      expect(fakeAuth.savedProfile!.visibleName, 'Anshul');
      expect(find.text('Anshul'), findsOneWidget);
      await tester.tap(find.text('Display Name'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField), '');
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(find.byType(AlertDialog), findsNothing);
      expect(authProvider.user!.visibleName, 'tester');
      expect(find.text('Currency & Region'), findsOneWidget);
      expect(find.text('Sign Out'), findsOneWidget);
      expect(find.text('Change Password'), findsOneWidget);
      expect(find.text('Delete Account'), findsOneWidget);
      expect(tester.takeException(), isNull);

      await tester.scrollUntilVisible(find.text('Change Password'), 200);
      await tester.tap(find.text('Change Password'));
      await tester.pumpAndSettle();

      await tester.tap(find.text('Update'));
      await tester.pump();
      expect(
        find.text('Enter your current password and at least 8 characters.'),
        findsOneWidget,
      );

      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();

      await tester.scrollUntilVisible(find.text('Delete Account'), 200);
      await tester.tap(find.text('Delete Account'));
      await tester.pumpAndSettle();

      await tester.tap(find.text('Delete Permanently'));
      await tester.pump();
      expect(find.text('Enter your password to confirm.'), findsOneWidget);

      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();

      await tester.ensureVisible(find.text('Sign Out'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Sign Out'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      await tester.pageBack();
      await tester.pumpAndSettle();
      expect(find.text('Themes'), findsOneWidget);
    },
  );

  testWidgets(
    'DashboardScreen shows dismissible auto-capture banner on 320px at 1.25x without overflow',
    (tester) async {
      SharedPreferences.setMockInitialValues({});
      debugDefaultTargetPlatformOverride = TargetPlatform.android;
      addTearDown(() => debugDefaultTargetPlatformOverride = null);
      await tester.binding.setSurfaceSize(const Size(320, 640));
      addTearDown(() => tester.binding.setSurfaceSize(null));

      const channel = MethodChannel(
        'com.fraudlens.fraudlens/notification_listener',
      );
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(channel, (call) async => false);
      addTearDown(() {
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
            .setMockMethodCallHandler(channel, null);
      });

      await tester.pumpWidget(
        MultiProvider(
          providers: [
            ChangeNotifierProvider(create: (_) => ThemeProvider()),
            ChangeNotifierProvider(
              create: (_) => AuthProvider(authService: _FakeAuthService()),
            ),
            ChangeNotifierProvider(
              create: (_) =>
                  DashboardProvider(summaryService: _FakeSummaryService()),
            ),
            ChangeNotifierProvider(
              create: (_) =>
                  TransactionProvider(transactionService: _FakeTxService()),
            ),
            ChangeNotifierProvider(
              create: (_) => AlertProvider(alertService: _FakeAlertService()),
            ),
            ChangeNotifierProvider(create: (_) => InvestigationProvider()),
            ChangeNotifierProvider(
              create: (_) => CardProvider(cardService: _FakeCardService()),
            ),
            ChangeNotifierProvider(create: (_) => CurrencyProvider()),
            ChangeNotifierProvider(create: (_) => ChatProvider()),
          ],
          child: MaterialApp(
            theme: AppTheme.darkTheme,
            home: const MediaQuery(
              data: MediaQueryData(
                size: Size(320, 640),
                textScaler: TextScaler.linear(1.25),
              ),
              child: DashboardScreen(),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Finish Auto-Capture Setup'), findsOneWidget);
      expect(find.text('UPI Alerts'), findsOneWidget);
      expect(find.text('Bank SMS'), findsOneWidget);
      expect(tester.takeException(), isNull);

      await tester.ensureVisible(find.byTooltip('Dismiss'));
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Dismiss'));
      await tester.pumpAndSettle();

      expect(find.text('Finish Auto-Capture Setup'), findsNothing);
      final prefs = await SharedPreferences.getInstance();
      expect(prefs.getBool('fraudlens_hide_autocapture_banner'), isTrue);
    },
  );
}
