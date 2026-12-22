import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:fraudlens/models/user.dart';
import 'package:fraudlens/providers/auth_provider.dart';
import 'package:fraudlens/services/api_client.dart';
import 'package:fraudlens/services/auth_service.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final client = ApiClient.instance;
  final service = AuthService();
  late AuthProvider provider;
  const endpoint = 'https://example.invalid/api/auth/me/';

  setUp(() async {
    SharedPreferences.setMockInitialValues({});
    provider = AuthProvider(authService: service);
    await service.saveToken('first');
    await service.saveUser(UserMe.fromJson({'id': 1, 'username': 'first'}));
  });

  tearDown(() async {
    provider.dispose();
    await service.clearSession();
  });

  test('401 clears the current token and cached account', () async {
    await http.runWithClient(() async {
      await expectLater(client.get(endpoint), throwsA(isA<ApiException>()));
    }, () => MockClient((_) async => http.Response('{}', 401)));
    expect(client.isAuthenticated, isFalse);
    expect(provider.status, AuthStatus.unauthenticated);
    expect(await service.getStoredToken(), isNull);
    expect(await service.getStoredUser(), isNull);
  });

  for (final code in [200, 401]) {
    test('delayed $code from a previous session is ignored', () async {
      final started = Completer<void>();
      final release = Completer<void>();
      await http.runWithClient(
        () async {
          final pending = client.get(endpoint);
          await started.future;
          await service.saveToken('replacement');
          release.complete();
          await expectLater(pending, throwsA(isA<ApiException>()));
        },
        () => MockClient((_) async {
          started.complete();
          await release.future;
          return http.Response('{}', code);
        }),
      );
      expect(client.token, 'replacement');
      expect(await service.getStoredToken(), 'replacement');
    });
  }

  test('server error preserves the current session', () async {
    await http.runWithClient(() async {
      await expectLater(client.get(endpoint), throwsA(isA<ApiException>()));
    }, () => MockClient((_) async => http.Response('{}', 503)));
    expect(client.token, 'first');
    expect(await service.getStoredToken(), 'first');
  });
}
