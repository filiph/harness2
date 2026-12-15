import 'package:dashy/core/navigation/parallax_background.dart';
import 'package:dashy/core/shaders/rounded_squares_shader.dart';
import 'package:dashy/core/user/settings.dart';
import 'package:dashy/core/user/user_view_model.dart';
import 'package:dashy/features/profile/graphics_settings_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

void main() {
  group('ShaderPerformanceVariant.none setting', () {
    test('GraphicsSettings JSON serialization supports none', () {
      final json = {'shaderVariant': 'none'};
      final settings = GraphicsSettings.fromJson(json);
      expect(settings.shaderVariant, equals(ShaderPerformanceVariant.none));

      final serialized = settings.toJson();
      expect(serialized['shaderVariant'], equals('none'));
    });

    test(
      'RoundedSquares asserts if created with ShaderPerformanceVariant.none',
      () {
        expect(
          () => RoundedSquares(
            performanceVariant: ShaderPerformanceVariant.none,
            child: const SizedBox.expand(),
          ),
          throwsA(isA<AssertionError>()),
        );
      },
    );

    testWidgets('GraphicsSettingsScreen includes None option in dropdown', (
      tester,
    ) async {
      final userViewModel = UserViewModel();
      await tester.pumpWidget(
        MaterialApp(
          home: ChangeNotifierProvider<UserViewModel>.value(
            value: userViewModel,
            child: const GraphicsSettingsScreen(),
          ),
        ),
      );

      expect(
        find.byType(DropdownButtonFormField<ShaderPerformanceVariant>),
        findsOneWidget,
      );

      await tester.tap(
        find.byType(DropdownButtonFormField<ShaderPerformanceVariant>),
      );
      await tester.pumpAndSettle();

      expect(find.text('None'), findsOneWidget);

      await tester.tap(find.text('None').last);
      await tester.pumpAndSettle();

      expect(
        userViewModel.graphicsSettings.value.shaderVariant,
        equals(ShaderPerformanceVariant.none),
      );
    });

    testWidgets(
      'ParallaxBackground renders fallback gradient and not RoundedSquares when none',
      (tester) async {
        final userViewModel = UserViewModel();
        userViewModel.updateGraphicsSettings(
          const GraphicsSettings(shaderVariant: ShaderPerformanceVariant.none),
        );

        final controller = PageController();

        await tester.pumpWidget(
          MaterialApp(
            home: ChangeNotifierProvider<UserViewModel>.value(
              value: userViewModel,
              child: ParallaxBackground(controller: controller),
            ),
          ),
        );

        expect(find.byType(RoundedSquares), findsNothing);
        expect(find.byType(DecoratedBox), findsWidgets);

        final decoratedBoxes = tester
            .widgetList<DecoratedBox>(find.byType(DecoratedBox))
            .toList();
        final hasGradient = decoratedBoxes.any((box) {
          final decoration = box.decoration;
          return decoration is BoxDecoration &&
              decoration.gradient is LinearGradient;
        });
        expect(
          hasGradient,
          isTrue,
          reason: 'Expected DecoratedBox with LinearGradient for none variant',
        );
      },
    );
  });
}
