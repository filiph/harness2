import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:dashy/core/user/settings.dart';
import 'package:dashy/core/user/user_view_model.dart';
import 'package:dashy/features/profile/assistant_settings_screen.dart';

class _FakeUserViewModel extends ChangeNotifier implements UserViewModel {
  @override
  final ValueNotifier<AssistantSettings> assistantSettings =
      ValueNotifier<AssistantSettings>(
        const AssistantSettings(
          model: 'legacy-model-v0',
          thinking: true,
          images: false,
          showFunctionCalls: false,
          systemPrompt: '',
        ),
      );

  @override
  void updateAssistantSettings(AssistantSettings settings) {
    assistantSettings.value = settings;
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  testWidgets(
    'AssistantSettingsScreen renders without crash when model is not in modelChoices',
    (tester) async {
      final fakeVm = _FakeUserViewModel();

      await tester.pumpWidget(
        MaterialApp(
          home: ChangeNotifierProvider<UserViewModel>.value(
            value: fakeVm,
            child: const AssistantSettingsScreen(),
          ),
        ),
      );

      expect(find.text('Assistant Settings'), findsOneWidget);
      expect(find.text('legacy-model-v0'), findsWidgets);
      expect(tester.takeException(), isNull);
    },
  );
}
