import 'package:flutter/material.dart';

/// Unlike showDialog's pop future, TransitionRoute.completed resolves after
/// the closing animation and removal of the dialog overlay. Keep field
/// controllers alive until that point.
Future<T?> showManagedDialog<T>({required BuildContext context,
    required WidgetBuilder builder}) async {
  final navigator = Navigator.of(context, rootNavigator: true);
  final route = DialogRoute<T>(context: context, builder: builder,
    themes: InheritedTheme.capture(from: context, to: navigator.context));
  final result = await navigator.push<T>(route);
  await route.completed;
  return result;
}
