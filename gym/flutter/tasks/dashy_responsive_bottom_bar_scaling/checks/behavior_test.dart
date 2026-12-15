import 'dart:math' as math;

import 'package:dashy/core/navigation/bottom_bar.dart';
import 'package:dashy/core/ui/radial_blur_gradient_widget.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  Widget buildBottomBar({required double screenWidth}) {
    return MaterialApp(
      home: MediaQuery(
        data: MediaQueryData(size: Size(screenWidth, 800)),
        child: Scaffold(
          bottomNavigationBar: BottomBar(currentIndex: 0, onTap: (_) {}),
        ),
      ),
    );
  }

  group('BottomBar responsive scaling', () {
    testWidgets('scales dimensions proportionally on wider screen', (
      tester,
    ) async {
      // Base width = 300, scale = 1.0 -> height = 68, center button = 58
      await tester.pumpWidget(buildBottomBar(screenWidth: 300));
      await tester.pumpAndSettle();

      final size300Radial = tester.getSize(
        find.byType(RadialBlurGradientWidget),
      );
      expect(size300Radial.width, closeTo(58.0, 0.5));
      expect(size300Radial.height, closeTo(58.0, 0.5));

      // Wider screen = 1200 -> sqrt(1200 / 300) = 2.0 -> clamped to 1.5
      // height = 68 * 1.5 = 102, center button = 58 * 1.5 = 87
      await tester.pumpWidget(buildBottomBar(screenWidth: 1200));
      await tester.pumpAndSettle();

      final size1200Radial = tester.getSize(
        find.byType(RadialBlurGradientWidget),
      );
      expect(size1200Radial.width, closeTo(58.0 * 1.5, 0.5));
      expect(size1200Radial.height, closeTo(58.0 * 1.5, 0.5));

      // Narrow screen = 100 -> sqrt(100 / 300) ~= 0.577 -> clamped to 0.8
      // center button = 58 * 0.8 = 46.4
      await tester.pumpWidget(buildBottomBar(screenWidth: 100));
      await tester.pumpAndSettle();

      final size100Radial = tester.getSize(
        find.byType(RadialBlurGradientWidget),
      );
      expect(size100Radial.width, closeTo(58.0 * 0.8, 0.5));
      expect(size100Radial.height, closeTo(58.0 * 0.8, 0.5));
    });
  });
}
