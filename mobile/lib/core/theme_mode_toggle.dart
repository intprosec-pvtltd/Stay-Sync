import 'package:flutter/material.dart';

/// Compact two-state Home control. The selected segment reflects the effective
/// theme (including a legacy System preference), not a guessed preference.
class ThemeModeToggle extends StatelessWidget {
  const ThemeModeToggle({super.key, required this.dark, required this.onPressed});
  final bool dark;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    Widget segment(IconData icon, bool active) => AnimatedContainer(
      duration: MediaQuery.of(context).disableAnimations
          ? Duration.zero : const Duration(milliseconds: 150),
      width: 27, height: 27,
      decoration: BoxDecoration(
        color: active ? scheme.primary : Colors.transparent,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Icon(icon, size: 17,
        color: active ? scheme.onPrimary : scheme.onSurfaceVariant),
    );
    return Tooltip(
      message: 'App theme',
      excludeFromSemantics: true,
      child: Semantics(
        label: dark ? 'Switch to light mode' : 'Switch to dark mode',
        value: dark ? 'Dark' : 'Light',
        button: true,
        enabled: onPressed != null,
        onTap: onPressed,
        child: ExcludeSemantics(
          child: Material(
            type: MaterialType.transparency,
            child: InkWell(
              borderRadius: BorderRadius.circular(30),
              onTap: onPressed,
              child: SizedBox(width: 66, height: 48, child: Center(
                child: Container(
                  padding: const EdgeInsets.all(3),
                  decoration: BoxDecoration(
                    color: scheme.surface,
                    borderRadius: BorderRadius.circular(30),
                    border: Border.all(color: scheme.outlineVariant),
                  ),
                  child: Row(mainAxisSize: MainAxisSize.min, children: [
                    segment(Icons.light_mode_outlined, !dark),
                    segment(Icons.dark_mode_outlined, dark),
                  ]),
                ),
              )),
            ),
          ),
        ),
      ),
    );
  }
}
