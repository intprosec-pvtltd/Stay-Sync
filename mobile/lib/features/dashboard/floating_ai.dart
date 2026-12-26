import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// A true overlay: only the button occupies the hit-test area, and the
/// scrolling home content continues beneath it. Position is stored as
/// fractions of the available SafeArea so rotations and screen sizes work.
class FloatingAiOverlay extends StatefulWidget {
  const FloatingAiOverlay({
    super.key,
    required this.child,
    required this.button,
    required this.preferenceKey,
  });

  final Widget child;
  final Widget button;
  final String preferenceKey;

  @override
  State<FloatingAiOverlay> createState() => _FloatingAiOverlayState();
}

class _FloatingAiOverlayState extends State<FloatingAiOverlay> {
  Offset position = const Offset(1, 1);
  bool interacted = false;
  int generation = 0;

  @override
  void initState() {
    super.initState();
    restore();
  }

  @override
  void didUpdateWidget(covariant FloatingAiOverlay oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.preferenceKey != widget.preferenceKey) {
      position = const Offset(1, 1);
      interacted = false;
      restore();
    }
  }

  Future<void> restore() async {
    final request = ++generation;
    try {
      final prefs = await SharedPreferences.getInstance();
      final values = prefs.getStringList(widget.preferenceKey);
      if (!mounted ||
          interacted ||
          request != generation ||
          values == null ||
          values.length != 2) {
        return;
      }
      final x = double.tryParse(values[0]);
      final y = double.tryParse(values[1]);
      if (x == null || y == null || !x.isFinite || !y.isFinite) return;
      setState(() => position = Offset(unit(x), unit(y)));
    } catch (_) {
      // A storage failure must never disable an accessible AI shortcut.
    }
  }

  double unit(double value) => value.clamp(0.0, 1.0).toDouble();

  Future<void> save() async {
    final key = widget.preferenceKey;
    final value = position;
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setStringList(key, ['${value.dx}', '${value.dy}']);
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, box) {
        if (box.maxWidth < 48 || box.maxHeight < 48) return widget.child;
        final size = math.min(56.0, math.min(box.maxWidth, box.maxHeight));
        final horizontal = math.max(0.0, box.maxWidth - size);
        final vertical = math.max(0.0, box.maxHeight - size);
        final insetX = math.min(12.0, horizontal / 2);
        final insetY = math.min(10.0, vertical / 2);
        final travelX = horizontal - insetX * 2;
        final travelY = vertical - insetY * 2;
        return Stack(
          fit: StackFit.expand,
          children: [
            widget.child,
            Positioned(
              left: insetX + position.dx * travelX,
              top: insetY + position.dy * travelY,
              width: size,
              height: size,
              child: GestureDetector(
                key: const ValueKey('home-ai-drag-handle'),
                behavior: HitTestBehavior.opaque,
                onPanStart: (_) => interacted = true,
                onPanUpdate: (event) => setState(() {
                  interacted = true;
                  position = Offset(
                    unit(
                      position.dx +
                          (travelX > 0 ? event.delta.dx / travelX : 0),
                    ),
                    unit(
                      position.dy +
                          (travelY > 0 ? event.delta.dy / travelY : 0),
                    ),
                  );
                }),
                onPanEnd: (_) => save(),
                onPanCancel: () => save(),
                child: widget.button,
              ),
            ),
          ],
        );
      },
    );
  }
}
