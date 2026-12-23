import 'package:flutter/material.dart';

/// A speech bubble with a pair of eyes, shared by navigation and chat.
class RichieMark extends StatelessWidget {
  const RichieMark({super.key, this.size = 26});
  final double size;

  @override
  Widget build(BuildContext context) {
    return ExcludeSemantics(
      child: SizedBox.square(
        dimension: size,
        child: const CustomPaint(painter: _RichiePainter()),
      ),
    );
  }
}

class _RichiePainter extends CustomPainter {
  const _RichiePainter();

  @override
  void paint(Canvas canvas, Size size) {
    canvas.scale(size.width / 32);
    final bubble = Path()
      ..moveTo(6, 22)
      ..quadraticBezierTo(1, 19, 1, 14)
      ..cubicTo(1, -2, 31, -2, 31, 14)
      ..quadraticBezierTo(31, 27, 15, 26)
      ..lineTo(6, 30)
      ..close();
    canvas.drawPath(
      bubble,
      Paint()
        ..shader = const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color(0xFFFFF0C9), Color(0xFFD4A85D)],
        ).createShader(bubble.getBounds()),
    );
    final eye = Paint()
      ..color = const Color(0xFF322719)
      ..strokeWidth = 3.6
      ..strokeCap = StrokeCap.round;
    for (final x in [11.5, 20.5]) {
      canvas.drawLine(Offset(x, 12), Offset(x, 16), eye);
    }
  }

  @override
  bool shouldRepaint(_RichiePainter oldDelegate) => false;
}
