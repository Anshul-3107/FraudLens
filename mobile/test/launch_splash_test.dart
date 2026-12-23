import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fraudlens/widgets/launch_splash.dart';
import 'package:fraudlens/widgets/lens_shield.dart';

void main() {
  Widget startup(bool ready, {bool reduced = false}) => MaterialApp(
    home: MediaQuery(
      data: MediaQueryData(disableAnimations: reduced),
      child: LaunchSplash(ready: ready, child: const Text('Destination')),
    ),
  );

  testWidgets('Brand reveal waits for session restoration', (tester) async {
    await tester.pumpWidget(startup(false));
    await tester.pumpAndSettle();
    expect(find.byType(LensShield), findsOneWidget);
    expect(find.text('Destination'), findsNothing);
    await tester.pumpWidget(startup(true));
    await tester.pumpAndSettle();
    expect(find.text('Destination'), findsOneWidget);
    expect(find.byType(LensShield), findsNothing);
  });

  testWidgets('Ready session opens after one short reveal', (tester) async {
    await tester.pumpWidget(startup(true));
    expect(find.byType(LensShield), findsOneWidget);
    await tester.pump(const Duration(milliseconds: 1100));
    await tester.pump(const Duration(milliseconds: 250));
    await tester.pump();
    expect(find.text('Destination'), findsOneWidget);
    expect(find.byType(LensShield), findsNothing);
  });

  testWidgets('Reduced motion skips the reveal', (tester) async {
    await tester.pumpWidget(startup(true, reduced: true));
    expect(find.text('Destination'), findsOneWidget);
    expect(find.byType(LensShield), findsNothing);
  });
}
