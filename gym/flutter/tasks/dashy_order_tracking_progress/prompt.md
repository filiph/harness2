In `lib/features/food/order_tracking/simulated_order_tracking.dart`, the simulated order tracking status calculation currently divides progress evenly across all enum values instead of reflecting the actual delivery stages.

Update `_updateStatus()` to implement the following behavior:
1. Progress should be computed from elapsed time and clamped between `0.0` and `1.0`.
2. Map progress to `TrackingStatus` using specific thresholds:
   - `progress >= 1.0` -> `TrackingStatus.delivered`
   - `progress >= 0.5` -> `TrackingStatus.onTheWay`
   - `progress >= 0.1` -> `TrackingStatus.cooking`
   - Otherwise -> `TrackingStatus.orderReceived`
3. When computing `moveProgress` for the motorcycle location, ensure `((progress - 0.5) * 2)` is clamped between `0.0` and `1.0`.

Ensure static analysis (`dart analyze`) passes cleanly without warnings or errors.
