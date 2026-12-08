import 'package:flutter_test/flutter_test.dart';
import 'package:dashy/features/food/order_tracking/simulated_order_tracking.dart';
import 'package:dashy/features/food/order_tracking/tracking_status.dart';
import 'package:dashy/features/food/cart/cart_state.dart';
import 'package:dashy/features/food/food_view_model.dart';

void main() {
  test('SimulatedOrderTracking transitions through stages according to delivery thresholds', () {
    TrackerState? latestState;
    final tracking = SimulatedOrderTracking(
      onUpdate: (state) => latestState = state,
      cart: const ConfirmedCart(
        items: [],
        restaurant: Restaurant(id: 'r1', name: 'Test Resto'),
        orderId: 'order123',
      ),
    );

    tracking.start();
    expect(latestState, isA<TrackingActive>());
    var active = latestState as TrackingActive;
    expect(active.status, TrackingStatus.orderReceived);

    // After 35 seconds (35 / 300 = ~11.6% > 10%), status should be cooking
    tracking.debugJumpAheadTime(seconds: 35);
    active = latestState as TrackingActive;
    expect(active.status, TrackingStatus.cooking);

    // After another 120 seconds (total 155s / 300s = ~51.6% > 50%), status should be onTheWay
    tracking.debugJumpAheadTime(seconds: 120);
    active = latestState as TrackingActive;
    expect(active.status, TrackingStatus.onTheWay);

    // After another 150 seconds (total > 300s), status should be delivered
    tracking.debugJumpAheadTime(seconds: 150);
    active = latestState as TrackingActive;
    expect(active.status, TrackingStatus.delivered);

    tracking.dispose();
  });
}
