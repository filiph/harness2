# Component Migration Patterns: Legacy to Jaspr

This guide details converting legacy web templates (AngularDart `@Component`, HTML templates, legacy DOM event handlers) into idiomatic Jaspr components while maintaining design fidelity and CSS integration.

---

## 1. Hybrid Client Island Mounting

In the Hybrid Client Island architecture, static HTML pages (articles, documentation, marketing pages) contain a placeholder container element where the interactive Jaspr component mounts.

### 1.1 HTML Container (`web/index.html`)

```html
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>Interactive Article</title>
  <link rel="stylesheet" href="styles.css">
  <!-- Load the Jaspr client entrypoint -->
  <script defer src="main.client.dart.js"></script>
</head>
<body>
  <article>
    <h1>Article Title</h1>
    <p>Static prose that renders immediately for SEO and fast initial paint...</p>

    <!-- Interactive Jaspr Island Container -->
    <div id="interactive-widget"></div>

    <p>Concluding static prose...</p>
  </article>
</body>
</html>
```

### 1.2 Client Entrypoint (`lib/main.client.dart`)

```dart
import 'package:jaspr/jaspr.dart';
import 'components/interactive_widget.dart';

void main() {
  Jaspr.initializeApp();

  // Mount directly to the specified DOM selector
  runApp(
    attachToSelector: '#interactive-widget',
    const InteractiveWidget(),
  );
}
```

---

## 2. Converting Legacy Templates to Jaspr

### 2.1 AngularDart to Jaspr Mapping Cheat Sheet

| AngularDart Syntax | Jaspr Equivalent |
| :--- | :--- |
| `*ngIf="condition"` | `if (condition) ...[ ... ]` inside Jaspr child lists |
| `*ngFor="let item of items"` | `for (var item in items) ...[ ... ]` |
| `(click)="handleClick()"` | `onClick: () => handleClick()` event handler |
| `[(ngModel)]="text"` / `(input)="onInput($event)"` | `onInput: (value) => setState(() => text = value)` |
| `[class.active]="isActive"` | `classes: 'btn ${isActive ? "active" : ""}'` |
| `<div [ngStyle]="{'color': color}">` | `styles: Styles(color: Color.hex(color))` |

---

## 3. Stateful Jaspr Component Recipe

```dart
// lib/components/interactive_widget.dart
import 'package:jaspr/jaspr.dart';
import 'package:web/web.dart' as web;
import 'calculation_runner.dart';

class InteractiveWidget extends StatefulComponent {
  const InteractiveWidget({super.key});

  @override
  State<InteractiveWidget> createState() => _InteractiveWidgetState();
}

class _InteractiveWidgetState extends State<InteractiveWidget> {
  final CalculationRunner _runner = CalculationRunnerImpl();
  String _input = '100 ~ 200 + 50';
  String _result = '';
  bool _calculating = false;

  @override
  void initState() {
    super.initState();
    _loadFromUrlHash();
    _calculate();
  }

  void _loadFromUrlHash() {
    final hash = web.window.location.hash;
    if (hash.startsWith('#')) {
      final decoded = Uri.decodeComponent(hash.substring(1)).trim();
      if (decoded.isNotEmpty) {
        _input = decoded;
      }
    }
  }

  Future<void> _calculate() async {
    setState(() => _calculating = true);
    final response = await _runner.calculate(_input, 50000);
    setState(() {
      _calculating = false;
      _result = response.value;
    });
  }

  @override
  Iterable<Component> build(BuildContext context) sync* {
    yield div(classes: 'calculator-card', [
      div(classes: 'input-row', [
        input(
          type: InputType.text,
          value: _input,
          onInput: (val) {
            _input = val;
            _calculate();
          },
        ),
      ]),
      if (_calculating)
        div(classes: 'spinner', [text('Calculating...')])
      else
        div(classes: 'result-display', [
          span(classes: 'result-label', [text('Result: ')]),
          strong([text(_result)]),
        ]),
    ]);
  }

  @override
  void dispose() {
    _runner.dispose();
    super.dispose();
  }
}
```

---

## 4. Form and Event Handling Best Practices

### 4.1 Avoiding Page Reloads on `<form>` Submission
In AngularDart and legacy SPAs, `<form (ngSubmit)="onSubmit()">` intercepted submissions automatically. In Jaspr client islands:
- **Do not wrap client inputs in `<form>`** unless you specifically need native browser form features. An unhandled `<form>` will trigger a full browser page reload when the user hits Enter inside an `<input>`.
- If a `<form>` is necessary, always attach an `onSubmit` or `keydown` handler that invokes `event.preventDefault()`.

### 4.2 Typed DOM Events with `dart:js_interop`
Jaspr component event listeners receive dynamic event parameters. Always cast them to strongly-typed `package:web` objects and use JS interop type checks rather than dynamic member access:

```dart
import 'dart:js_interop';
import 'package:web/web.dart' as web;

input(
  type: InputType.text,
  value: _input,
  onInput: (val) => _input = '$val',
  events: {
    'keydown': (dynamic event) {
      final kbEvent = event as web.KeyboardEvent;
      if (kbEvent.key == 'Enter') {
        kbEvent.preventDefault();
        final target = kbEvent.target;
        if ((target as JSAny?).isA<web.HTMLInputElement>()) {
          final inputElement = target as web.HTMLInputElement;
          _input = inputElement.value;
        }
        _calculate();
      }
    },
  },
)
```
