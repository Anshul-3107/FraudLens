import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'lens_shield.dart';

class LaunchSplash extends StatefulWidget {
  const LaunchSplash({super.key, required this.ready, required this.child});

  final bool ready;
  final Widget child;

  @override
  State<LaunchSplash> createState() => _LaunchSplashState();
}

class _LaunchSplashState extends State<LaunchSplash>
    with SingleTickerProviderStateMixin {
  late final _intro =
      AnimationController(
        vsync: this,
        duration: const Duration(milliseconds: 1050),
      )..addStatusListener((status) {
        if (status == AnimationStatus.completed) setState(() {});
      });

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (MediaQuery.disableAnimationsOf(context)) {
      _intro.value = 1;
    } else if (_intro.isDismissed) {
      _intro.forward();
    }
  }

  @override
  void dispose() {
    _intro.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final still = MediaQuery.disableAnimationsOf(context);
    return AnimatedSwitcher(
      duration: still ? Duration.zero : const Duration(milliseconds: 200),
      child: widget.ready && _intro.isCompleted
          ? KeyedSubtree(key: const ValueKey('app'), child: widget.child)
          : SizedBox.expand(child: _BrandReveal(animation: _intro)),
    );
  }
}

class _BrandReveal extends StatelessWidget {
  const _BrandReveal({required this.animation});
  final Animation<double> animation;

  @override
  Widget build(BuildContext context) => AnnotatedRegion<SystemUiOverlayStyle>(
    value: SystemUiOverlayStyle.light,
    child: Semantics(
      label: 'Opening FraudLens',
      excludeSemantics: true,
      child: Material(
        color: const Color(0xFF111113),
        child: LayoutBuilder(
          builder: (context, bounds) {
            final side = math.min(224.0, bounds.biggest.shortestSide * .60);
            final compact = bounds.maxHeight < 500;
            return AnimatedBuilder(
              animation: animation,
              builder: (context, child) {
                final t = animation.value;
                final reveal = const Interval(
                  .15,
                  .72,
                  curve: Curves.easeOut,
                ).transform(t);
                final ease = Curves.easeInOutCubic.transform(t);
                return Stack(
                  alignment: Alignment.center,
                  children: [
                    Positioned.fill(
                      child: DecoratedBox(
                        decoration: BoxDecoration(
                          gradient: RadialGradient(
                            center: Alignment(0, compact ? -.2 : -.11),
                            radius: .85,
                            colors: [
                              Color.lerp(
                                const Color(0xFF111113),
                                const Color(0xFF413425),
                                reveal,
                              )!,
                              const Color(0xFF111113),
                            ],
                          ),
                        ),
                      ),
                    ),
                    Transform.translate(
                      offset: Offset(0, -side * .24 * reveal),
                      child: LensShield(
                        size: side,
                        empty: true,
                        sweep: (ease - 1) * math.pi * 2,
                      ),
                    ),
                    Transform.translate(
                      offset: Offset(0, side * .45 + 24 - 10 * reveal),
                      child: Opacity(opacity: reveal, child: child),
                    ),
                  ],
                );
              },
              child: SizedBox(
                width: math.min(230, bounds.maxWidth * .68),
                child: FittedBox(
                  child: Text.rich(
                    TextSpan(
                      style: const TextStyle(
                        fontFamily: 'Inter',
                        fontSize: 44,
                        fontWeight: FontWeight.w700,
                        letterSpacing: -2,
                        color: Color(0xFFFFF9ED),
                      ),
                      children: const [
                        TextSpan(text: 'Fraud'),
                        TextSpan(
                          text: 'Lens',
                          style: TextStyle(color: Color(0xFFEBCB8B)),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            );
          },
        ),
      ),
    ),
  );
}
