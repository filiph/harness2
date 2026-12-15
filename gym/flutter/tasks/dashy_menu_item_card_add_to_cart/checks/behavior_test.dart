import 'dart:async';

import 'package:dashy/core/events/app_event.dart';
import 'package:dashy/core/events/pub_sub.dart';
import 'package:dashy/features/food/cart/cart.dart';
import 'package:dashy/features/food/cart/price.dart';
import 'package:dashy/features/food/food_view_model.dart';
import 'package:dashy/features/food/repository/food_repository.dart';
import 'package:dashy/features/food/repository/restaurants.dart';
import 'package:dashy/features/food/restaurant/menu_item.dart';
import 'package:dashy/features/food/restaurant/restaurant.dart';
import 'package:dashy/features/food/restaurant/restaurant_detail_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  group('Restaurant Detail Screen Add to Cart Hit Target', () {
    late FoodRepository fakeFoodRepository;
    late FoodViewModel foodViewModel;

    setUp(() {
      SharedPreferences.setMockInitialValues({});
      fakeFoodRepository = _TestFoodRepository();
      foodViewModel = FoodViewModel(
        appEventBus: PubSub<AppEvent>(),
        foodRepository: fakeFoodRepository,
      );
    });

    tearDown(() {
      foodViewModel.dispose();
    });

    testWidgets('tapping menu card image adds item to cart', (tester) async {
      final item = MenuItem(
        id: 'item1',
        name: 'Burger',
        description: 'Delicious burger',
        price: Price.fromDollars(9.99),
        assetKey: 'assets/photos/food/items/Top_down_shot_of_a_fried_chicken_sandwich_with_coleslaw_on_a__24aee540-0f5c-4e7d-afc6-dfa2cf76f5fa_2.jpg',
      );
      final r = Restaurant(
        id: '1',
        name: 'Restaurant 1',
        byline: 'Test',
        starRating: '4.0',
        deliveryTime: '30-40 min',
        assetKey: 'assets/photos/food/restaurants/stateless_kitchen.jpg',
        menu: [item],
      );

      await tester.pumpWidget(
        MaterialApp(
          home: MultiProvider(
            providers: [Provider<FoodViewModel>.value(value: foodViewModel)],
            child: RestaurantDetailScreen(restaurant: r),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(foodViewModel.cartItems.value, isEmpty);

      // Tap the top-left area of the AspectRatio item card (the image)
      final aspectRatioFinder = find.byType(AspectRatio);
      expect(aspectRatioFinder, findsWidgets);

      await tester.tapAt(
        tester.getTopLeft(aspectRatioFinder.first) + const Offset(20, 20),
      );
      await tester.pumpAndSettle();

      expect(foodViewModel.cartItems.value, isNotEmpty);
      expect(foodViewModel.cartItems.value.first.item.id, equals('item1'));
      expect(foodViewModel.cartItems.value.first.quantity, equals(1));

      // Tap the image again
      await tester.tapAt(
        tester.getTopLeft(aspectRatioFinder.first) + const Offset(20, 20),
      );
      await tester.pumpAndSettle();

      expect(foodViewModel.cartItems.value.first.quantity, equals(2));
    });
  });
}

class _TestFoodRepository implements FoodRepository {
  @override
  Future<List<Restaurant>> getRestaurants() async {
    return restaurants;
  }

  @override
  Future<void> placeOrder(Cart cart) async {}

  @override
  Future<void> clear() async {}
}
