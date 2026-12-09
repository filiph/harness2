In `lib/features/food/cart/order_sent_screen.dart`, inside `_ConfirmedLayer.build`, creating `CurvedAnimation` instances inside a `build()` method creates internal listeners attached to the animation controller that are never disposed, triggering memory leaks detected by `leak_tracker`.

Refactor `_ConfirmedLayer.build` in `lib/features/food/cart/order_sent_screen.dart`:
1. Do not instantiate `CurvedAnimation` in `build()`.
2. Use `CurveTween` chained into `Tween` instead:
   - For `opacity`:
     ```dart
     final opacity = Tween(begin: 0.0, end: 1.0)
         .chain(
           CurveTween(curve: const Interval(0.3, 1.0, curve: Curves.easeIn)),
         )
         .animate(fadeInAnimation);
     ```
   - For `scale`:
     ```dart
     final scale = Tween(begin: 0.8, end: 1.0)
         .chain(
           CurveTween(
             curve: const Interval(0.3, 1.0, curve: Curves.easeOutBack),
           ),
         )
         .animate(fadeInAnimation);
     ```

Ensure static analysis (`dart analyze`) passes cleanly without warnings or errors.
