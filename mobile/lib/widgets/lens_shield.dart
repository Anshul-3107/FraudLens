import 'dart:math' as math;

import 'package:flutter/material.dart';

class LensShield extends StatelessWidget {
  const LensShield({
    super.key,
    required this.size,
    this.warning = false,
    this.empty = false,
    this.sweep = 0,
  });
  final double size;
  final double sweep;
  final bool warning;
  final bool empty;

  @override
  Widget build(BuildContext context) => ExcludeSemantics(
    child: SizedBox.square(
      dimension: size,
      child: CustomPaint(
        painter: _Radar(
          warning ? const Color(0xFFFFC89E) : const Color(0xFFF4D598),
          warning,
          empty,
          sweep,
        ),
      ),
    ),
  );
}

class LensBanner extends StatelessWidget {
  const LensBanner({super.key, required this.subtitle});
  final String subtitle;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(24),
        gradient: const LinearGradient(
          colors: [Color(0xFF51432F), Color(0xFF222226)],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
      ),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 20, 12, 20),
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const FittedBox(
                    fit: BoxFit.scaleDown,
                    child: Text(
                      'FraudLens',
                      style: TextStyle(
                        fontSize: 28,
                        fontWeight: FontWeight.w800,
                        letterSpacing: -1,
                        color: Colors.white,
                      ),
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    subtitle,
                    style: const TextStyle(
                      color: Color(0xFFFFF0CF),
                      fontSize: 13,
                      height: 1.4,
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(width: 8),
            LensShield(
              size: MediaQuery.sizeOf(context).width < 360 ? 74 : 100,
              empty: true,
            ),
          ],
        ),
      ),
    );
  }
}

/// Decorative scan rings. No angles or segments represent measured risk.
class _Radar extends CustomPainter {
  const _Radar(this.tint, this.warning, this.empty, this.sweep);
  final double sweep;
  final Color tint;
  final bool warning;
  final bool empty;

  @override
  void paint(Canvas canvas, Size size) {
    canvas.translate(size.width / 2, size.height / 2);
    canvas.scale(size.width / 112);
    final line = Paint()..style = PaintingStyle.stroke;
    for (final r in [32.0, 42.0, 52.0]) {
      canvas.drawCircle(
        Offset.zero,
        r,
        line..color = tint.withValues(alpha: .22),
      );
    }
    final bounds = Rect.fromCircle(center: Offset.zero, radius: 52);
    canvas.save();
    canvas.rotate(sweep);
    canvas.drawArc(
      bounds,
      -1.3,
      1.15,
      true,
      Paint()
        ..shader = SweepGradient(
          startAngle: 0,
          endAngle: 1.15,
          transform: const GradientRotation(-1.3),
          colors: [tint.withValues(alpha: 0), tint.withValues(alpha: .34)],
        ).createShader(bounds),
    );
    canvas.restore();
    for (final a in [-2.4, .55, 2.8]) {
      final point = Offset(math.cos(a), math.sin(a)) * 42;
      canvas.drawCircle(point, 5, Paint()..color = tint.withValues(alpha: .18));
      canvas.drawCircle(point, 2.4, Paint()..color = tint);
    }
    final shield = Path()
      ..moveTo(0, -25)
      ..lineTo(21, -16)
      ..lineTo(21, -3)
      ..quadraticBezierTo(21, 16, 0, 26)
      ..quadraticBezierTo(-21, 16, -21, -3)
      ..lineTo(-21, -16)
      ..close();
    canvas.drawPath(
      shield,
      Paint()
        ..shader = LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Colors.white, tint, tint.withValues(alpha: .62)],
        ).createShader(shield.getBounds()),
    );
    final mark = Paint()
      ..color = warning ? const Color(0xFF6F3120) : const Color(0xFF483314)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 4
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    if (warning) {
      canvas.drawLine(const Offset(0, -10), const Offset(0, 0), mark);
      canvas.drawCircle(
        const Offset(0, 7),
        2.2,
        mark..style = PaintingStyle.fill,
      );
    } else if (empty) {
      canvas.drawCircle(const Offset(-2, -3), 7, mark);
      canvas.drawLine(const Offset(3, 2), const Offset(9, 8), mark);
    } else {
      canvas.drawPath(
        Path()
          ..moveTo(-9, 0)
          ..lineTo(-2, 6)
          ..lineTo(10, -8),
        mark,
      );
    }
  }

  @override
  bool shouldRepaint(_Radar oldDelegate) =>
      sweep != oldDelegate.sweep ||
      tint != oldDelegate.tint ||
      warning != oldDelegate.warning ||
      empty != oldDelegate.empty;
}
