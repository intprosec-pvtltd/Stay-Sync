import 'package:flutter/material.dart';

/// Original Stay Sync AI identity: two interlocking, open S-curves.
class StaySyncAiMark extends StatelessWidget {
  const StaySyncAiMark({super.key, this.size = 32});
  final double size;
  @override
  Widget build(BuildContext context) => SizedBox.square(
    dimension: size,
    child: const CustomPaint(painter: _StaySyncAiPainter()),
  );
}

class _StaySyncAiPainter extends CustomPainter {
  const _StaySyncAiPainter();

  @override
  void paint(Canvas canvas, Size size) {
    canvas.save();
    canvas.scale(size.width / 40, size.height / 40);
    final rect = const Rect.fromLTWH(3, 3, 34, 34);
    final stroke = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 4.8
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round
      ..shader = const LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [Color(0xffef73dc), Color(0xff8b4fe9), Color(0xff456cf1), Color(0xff36b9e4)],
      ).createShader(rect);

    // A distinctive diagonal S motif; not a copied assistant logo.
    final top = Path()
      ..moveTo(32, 11)
      ..cubicTo(27, 3, 15, 3, 9, 11)
      ..cubicTo(3, 19, 9, 26, 17, 24)
      ..cubicTo(22, 23, 24, 17, 28, 17);
    final lower = Path()
      ..moveTo(8, 29)
      ..cubicTo(13, 37, 25, 37, 31, 29)
      ..cubicTo(37, 21, 31, 14, 23, 16)
      ..cubicTo(18, 17, 16, 23, 12, 23);
    canvas.drawPath(top, stroke);
    canvas.drawPath(lower, stroke);
    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _StaySyncAiPainter oldDelegate) => false;
}
