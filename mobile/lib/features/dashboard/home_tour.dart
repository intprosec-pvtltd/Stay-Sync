import 'dart:math' as math;
import 'package:flutter/material.dart';

class TourStep {
  const TourStep(this.key, this.title, this.description);
  final GlobalKey key;
  final String title, description;
}

Future<void> presentHomeTour(BuildContext context, List<TourStep> steps) async {
  if (steps.isEmpty) return;
  await showGeneralDialog<void>(
    context: context,
    barrierLabel: 'Close home tour',
    barrierDismissible: true,
    barrierColor: Colors.transparent,
    transitionDuration: Duration.zero,
    pageBuilder: (_, __, ___) => _TourOverlay(steps: steps),
  );
}

class _TourOverlay extends StatefulWidget {
  const _TourOverlay({required this.steps});
  final List<TourStep> steps;
  @override
  State<_TourOverlay> createState() => _TourOverlayState();
}

class _TourOverlayState extends State<_TourOverlay>
    with WidgetsBindingObserver {
  final GlobalKey _viewport = GlobalKey();
  int index = 0, _measurement = 0;
  Rect? target;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _scheduleMeasure();
  }

  @override
  void didChangeMetrics() => _scheduleMeasure();

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  void _scheduleMeasure() {
    final request = ++_measurement;
    WidgetsBinding.instance.addPostFrameCallback((_) => _measure(request));
  }

  Future<void> _measure(int request) async {
    try {
      if (!mounted || request != _measurement) return;
      final ctx = widget.steps[index].key.currentContext;
      if (ctx == null) return;
      // Scroll to the actual feature, without coupling guide progress to a
      // successful animation on the page underneath the overlay.
      await Scrollable.ensureVisible(
        ctx,
        alignment: .25,
        duration: const Duration(milliseconds: 150),
        curve: Curves.easeOut,
      ).timeout(const Duration(milliseconds: 600));
      if (!mounted || request != _measurement || !ctx.mounted) return;
      final render = ctx.findRenderObject();
      final viewport = _viewport.currentContext?.findRenderObject();
      if (render is RenderBox &&
          render.attached &&
          render.hasSize &&
          viewport is RenderBox &&
          viewport.attached &&
          viewport.hasSize) {
        final origin = viewport.globalToLocal(
          render.localToGlobal(Offset.zero),
        );
        final bounds = (origin & render.size)
            .inflate(4)
            .intersect(Offset.zero & viewport.size);
        setState(() => target = bounds.isEmpty ? null : bounds);
      }
    } catch (_) {
      // The bubble stays usable even if a role-specific target disappears.
    }
  }

  void _close() => Navigator.of(context).pop();

  void _go(int next) {
    if (next >= widget.steps.length) {
      _close();
      return;
    }
    if (next < 0) return;
    setState(() {
      index = next;
      target = null;
    });
    _scheduleMeasure();
  }

  @override
  Widget build(BuildContext context) {
    final step = widget.steps[index];
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final safe = MediaQuery.paddingOf(context);
    final inset = MediaQuery.viewInsetsOf(context);
    return Scaffold(
      backgroundColor: Colors.transparent,
      resizeToAvoidBottomInset: true,
      body: LayoutBuilder(
        builder: (context, size) {
          final placement = _TourPlacement(
            Size(size.maxWidth, size.maxHeight),
            safe,
            target,
            inset.bottom > 0,
          );
          return Stack(
            key: _viewport,
            fit: StackFit.expand,
            children: [
              Positioned.fill(
                child: IgnorePointer(
                  child: CustomPaint(
                    painter: _Spotlight(target, colors.primary),
                  ),
                ),
              ),
              Positioned.fill(
                child: CustomSingleChildLayout(
                  delegate: placement,
                  child: CustomPaint(
                    foregroundPainter: _TourPointer(placement, colors.surface),
                    child: Padding(
                      padding: const EdgeInsets.all(
                        _TourPlacement.pointerSpace,
                      ),
                      child: Material(
                        key: const ValueKey('home-tour-panel'),
                        color: colors.surface,
                        elevation: 8,
                        borderRadius: BorderRadius.circular(16),
                        clipBehavior: Clip.antiAlias,
                        child: Padding(
                          padding: const EdgeInsets.fromLTRB(13, 8, 13, 10),
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              Row(
                                children: [
                                  Expanded(
                                    child: Text(
                                      '${index + 1} / ${widget.steps.length}',
                                      style: theme.textTheme.labelSmall
                                          ?.copyWith(
                                            color: colors.onSurfaceVariant,
                                            fontWeight: FontWeight.w700,
                                          ),
                                    ),
                                  ),
                                  IconButton(
                                    tooltip: 'Close guide',
                                    onPressed: _close,
                                    icon: const Icon(
                                      Icons.close_rounded,
                                      size: 20,
                                    ),
                                    constraints: const BoxConstraints.tightFor(
                                      width: 40,
                                      height: 40,
                                    ),
                                    padding: EdgeInsets.zero,
                                  ),
                                ],
                              ),
                              LinearProgressIndicator(
                                value: (index + 1) / widget.steps.length,
                                minHeight: 3,
                                borderRadius: BorderRadius.circular(3),
                              ),
                              const SizedBox(height: 10),
                              Flexible(
                                child: SingleChildScrollView(
                                  child: Column(
                                    mainAxisSize: MainAxisSize.min,
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Text(
                                        step.title,
                                        style: theme.textTheme.titleMedium
                                            ?.copyWith(
                                              fontWeight: FontWeight.w800,
                                            ),
                                      ),
                                      const SizedBox(height: 5),
                                      Text(
                                        step.description,
                                        style: theme.textTheme.bodySmall
                                            ?.copyWith(
                                              color: colors.onSurfaceVariant,
                                            ),
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                              const SizedBox(height: 8),
                              Wrap(
                                alignment: WrapAlignment.end,
                                crossAxisAlignment: WrapCrossAlignment.center,
                                spacing: 4,
                                runSpacing: 2,
                                children: [
                                  TextButton(
                                    onPressed: _close,
                                    style: _secondaryStyle(),
                                    child: const Text('Skip'),
                                  ),
                                  if (index > 0)
                                    TextButton(
                                      onPressed: () => _go(index - 1),
                                      style: _secondaryStyle(),
                                      child: const Text('Back'),
                                    ),
                                  FilledButton(
                                    key: const ValueKey('home-tour-next'),
                                    onPressed: () => _go(index + 1),
                                    style: FilledButton.styleFrom(
                                      minimumSize: const Size(66, 44),
                                      padding: const EdgeInsets.symmetric(
                                        horizontal: 14,
                                      ),
                                      shape: RoundedRectangleBorder(
                                        borderRadius: BorderRadius.circular(12),
                                      ),
                                      tapTargetSize:
                                          MaterialTapTargetSize.shrinkWrap,
                                    ),
                                    child: Text(
                                      index == widget.steps.length - 1
                                          ? 'Finish'
                                          : 'Next',
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            ],
          );
        },
      ),
    );
  }

  ButtonStyle _secondaryStyle() => TextButton.styleFrom(
    minimumSize: const Size(44, 44),
    padding: const EdgeInsets.symmetric(horizontal: 8),
    tapTargetSize: MaterialTapTargetSize.shrinkWrap,
  );
}

/// Position the guide beside the feature whenever there is room. On a narrow
/// device it goes directly below or above the target, not at a fixed screen edge.
class _TourPlacement extends SingleChildLayoutDelegate {
  _TourPlacement(this.viewport, EdgeInsets insets, this.target, bool keyboard)
    : safe = Rect.fromLTRB(
        insets.left + 6,
        insets.top + 6,
        math.max(insets.left + 7, viewport.width - insets.right - 6),
        math.max(
          insets.top + 7,
          viewport.height - (keyboard ? 0 : insets.bottom) - 6,
        ),
      );
  static const double pointerSpace = 9;
  static const double gap = 3;
  final Size viewport;
  final Rect? target;
  final Rect safe;

  double get width => math.min(322.0, safe.width);
  double get leftRoom => target == null ? 0 : target!.left - safe.left - gap;
  double get rightRoom => target == null ? 0 : safe.right - target!.right - gap;
  double get aboveRoom => target == null ? 0 : target!.top - safe.top - gap;
  double get belowRoom =>
      target == null ? 0 : safe.bottom - target!.bottom - gap;

  @override
  BoxConstraints getConstraintsForChild(BoxConstraints constraints) {
    final sideRoom = math.max(leftRoom, rightRoom);
    final useSide = sideRoom >= 252;
    final chosenWidth = useSide ? math.min(width, sideRoom) : width;
    // Bound the panel by the available region if possible. A short screen may
    // require overlap; preserve close/next controls rather than squeezing to 0.
    final verticalRoom = math.max(aboveRoom, belowRoom);
    final height = target == null || useSide || verticalRoom < 200
        ? safe.height
        : math.min(safe.height, verticalRoom);
    return BoxConstraints(
      minWidth: chosenWidth,
      maxWidth: chosenWidth,
      maxHeight: math.max(1.0, height),
    );
  }

  double _clamp(double value, double lower, double upper) =>
      value.clamp(lower, math.max(lower, upper)).toDouble();

  Offset position(Size child) {
    final t = target;
    final rightLimit = safe.right - child.width;
    final bottomLimit = safe.bottom - child.height;
    if (t == null)
      return Offset(
        _clamp(safe.center.dx - child.width / 2, safe.left, rightLimit),
        _clamp(safe.center.dy - child.height / 2, safe.top, bottomLimit),
      );
    if (rightRoom >= child.width && rightRoom >= leftRoom) {
      return Offset(
        t.right + gap,
        _clamp(t.center.dy - child.height / 2, safe.top, bottomLimit),
      );
    }
    if (leftRoom >= child.width) {
      return Offset(
        t.left - gap - child.width,
        _clamp(t.center.dy - child.height / 2, safe.top, bottomLimit),
      );
    }
    final x = _clamp(t.center.dx - child.width / 2, safe.left, rightLimit);
    if (belowRoom >= child.height) return Offset(x, t.bottom + gap);
    if (aboveRoom >= child.height) return Offset(x, t.top - gap - child.height);
    // Wide highlighted tiles can fill most of the viewport. In that case
    // choose the least intrusive edge with the entire panel still reachable.
    return Offset(
      x,
      belowRoom >= aboveRoom ? math.max(safe.top, bottomLimit) : safe.top,
    );
  }

  @override
  Offset getPositionForChild(Size size, Size childSize) => position(childSize);
  @override
  bool shouldRelayout(covariant _TourPlacement old) =>
      old.viewport != viewport || old.target != target || old.safe != safe;
}

class _TourPointer extends CustomPainter {
  _TourPointer(this.placement, this.color);
  final _TourPlacement placement;
  final Color color;
  @override
  void paint(Canvas canvas, Size size) {
    final target = placement.target;
    if (target == null || size.width < 48 || size.height < 48) return;
    final offset = placement.position(size);
    final bounds = offset & size;
    final card = (Offset.zero & size).deflate(_TourPlacement.pointerSpace);
    final targetX = (target.center.dx - offset.dx)
        .clamp(card.left + 14, card.right - 14)
        .toDouble();
    final targetY = (target.center.dy - offset.dy)
        .clamp(card.top + 14, card.bottom - 14)
        .toDouble();
    final path = Path();
    if (bounds.top >= target.bottom) {
      path.moveTo(targetX - 7, card.top + 1);
      path.lineTo(targetX, 0);
      path.lineTo(targetX + 7, card.top + 1);
    } else if (bounds.bottom <= target.top) {
      path.moveTo(targetX - 7, card.bottom - 1);
      path.lineTo(targetX, size.height);
      path.lineTo(targetX + 7, card.bottom - 1);
    } else if (bounds.left >= target.right) {
      path.moveTo(card.left + 1, targetY - 7);
      path.lineTo(0, targetY);
      path.lineTo(card.left + 1, targetY + 7);
    } else if (bounds.right <= target.left) {
      path.moveTo(card.right - 1, targetY - 7);
      path.lineTo(size.width, targetY);
      path.lineTo(card.right - 1, targetY + 7);
    } else {
      return;
    }
    canvas.drawPath(path..close(), Paint()..color = color);
  }

  @override
  bool shouldRepaint(covariant _TourPointer old) =>
      old.color != color || placement.shouldRelayout(old.placement);
}

class _Spotlight extends CustomPainter {
  _Spotlight(this.rect, this.color);
  final Rect? rect;
  final Color color;
  @override
  void paint(Canvas canvas, Size size) {
    final path = Path()
      ..fillType = PathFillType.evenOdd
      ..addRect(Offset.zero & size);
    if (rect != null)
      path.addRRect(RRect.fromRectAndRadius(rect!, const Radius.circular(13)));
    canvas.drawPath(path, Paint()..color = Colors.black.withValues(alpha: .38));
    if (rect != null)
      canvas.drawRRect(
        RRect.fromRectAndRadius(rect!, const Radius.circular(13)),
        Paint()
          ..color = color
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2.5,
      );
  }

  @override
  bool shouldRepaint(covariant _Spotlight old) =>
      old.rect != rect || old.color != color;
}
