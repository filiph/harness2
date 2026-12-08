# Exhaustive Web Interop & Background Workers Guide

In modern Dart (Dart 3.6+ / 2026+), legacy libraries such as `dart:html`, `dart:js`, and packages like `package:dorker` are deprecated. This manual provides complete patterns for migrating to `package:web`, `dart:js_interop`, Dedicated Web Workers, and multi-platform conditional runners.

---

## 1. Replacing `dart:html` with `package:web` and `dart:js_interop`

### 1.1 Core Replacements Cheat Sheet

| Legacy (`dart:html`) | Modern (`package:web` + `dart:js_interop`) | Notes |
| :--- | :--- | :--- |
| `window.location.hash` | `window.location.hash` | Returns standard `String` |
| `window.onHashChange.listen((e) => ...)` | `window.addEventListener('hashchange', ((Event e) => ...).toJS)` | Wrap callback with `.toJS` |
| `window.localStorage[key]` | `window.localStorage.getItem(key)` | Returns `String?` |
| `window.localStorage[key] = val` | `window.localStorage.setItem(key, val)` | Pass `String` arguments |
| `document.querySelector('#id')` | `document.querySelector('#id')` | Returns `Element?` |
| `window.postMessage(msg, '*')` | `window.postMessage(msg.toJS, '*'.toJS)` | Pass JS-interop typed objects |
| `event.target.value` | `(event.target as JSAny?).isA<web.HTMLInputElement>() ? (event.target as web.HTMLInputElement).value : ''` | Safe JS-interop type testing |
| `event.keyCode == 13` / `event.key` | `(event as web.KeyboardEvent).key == 'Enter'` | Strongly-typed event casting |

---

## 2. Dedicated Web Worker Architecture

When web applications execute heavy tasks (e.g. Monte Carlo simulations, large AST parsing, cryptography, complex computations), running them on the main thread causes UI frame drops and freezes user inputs.

### 2.1 Worker Implementation (`web/worker.dart`)

```dart
import 'dart:js_interop';
import 'package:web/web.dart';
import 'package:my_package/models/result_message.dart';
import 'package:my_package/calculation_engine.dart';

// Declare dedicated worker global scope
@JS('self')
external DedicatedWorkerGlobalScope get scope;

void main() {
  scope.onmessage = ((MessageEvent e) {
    final rawData = e.data.dartify();
    if (rawData is! Map) return;

    final formula = rawData['formula'] as String? ?? '';
    final iterations = rawData['iterations'] as int? ?? 10000;

    try {
      final result = performCalculation(formula, iterations: iterations);
      final response = CalculationResultMessage(result.value, result.summary);
      scope.postMessage(response.toJS);
    } catch (err) {
      final errorResponse = ErrorResultMessage(err.toString());
      scope.postMessage(errorResponse.toJS);
    }
  }).toJS;
}
```

---

## 3. Strongly-Typed Interop Message Codecs

To send data across Web Worker boundaries cleanly using `dart:js_interop`:

```dart
// lib/models/result_message.dart
import 'dart:js_interop';

sealed class ResultMessage {
  JSObject toJS();

  static ResultMessage fromJS(JSAny? jsData) {
    final dartData = jsData.dartify();
    if (dartData is! Map) {
      return ErrorResultMessage('Invalid message payload received');
    }
    final type = dartData['type'] as String?;
    switch (type) {
      case 'success':
        return CalculationResultMessage(
          dartData['value'] as String,
          dartData['summary'] as String,
        );
      case 'error':
        return ErrorResultMessage(dartData['message'] as String);
      default:
        return ErrorResultMessage('Unknown message type: $type');
    }
  }
}

class CalculationResultMessage extends ResultMessage {
  final String value;
  final String summary;

  CalculationResultMessage(this.value, this.summary);

  @override
  JSObject toJS() {
    return {
      'type': 'success',
      'value': value,
      'summary': summary,
    }.jsify()! as JSObject;
  }
}

class ErrorResultMessage extends ResultMessage {
  final String message;

  ErrorResultMessage(this.message);

  @override
  JSObject toJS() {
    return {
      'type': 'error',
      'message': message,
    }.jsify()! as JSObject;
  }
}
```

---

## 4. Multi-Platform Calculation Runner Pattern

To ensure your codebase remains testable in VM / CLI test suites (`dart test`) without breaking due to web-only imports (`package:web` or `Worker`), use conditional imports.

### 4.1 Interface (`lib/components/calculation_runner_interface.dart`)

```dart
import '../models/result_message.dart';

abstract class CalculationRunner {
  Future<ResultMessage> calculate(String formula, int iterations);
  void dispose();
}
```

### 4.2 Web Implementation (`lib/components/calculation_runner_web.dart`)

```dart
import 'dart:async';
import 'dart:js_interop';
import 'package:web/web.dart';
import '../models/result_message.dart';
import 'calculation_runner_interface.dart';

class CalculationRunnerImpl implements CalculationRunner {
  Worker? _worker;
  Completer<ResultMessage>? _pending;

  CalculationRunnerImpl() {
    _worker = Worker('worker.dart.js'.toJS);
    _worker!.onmessage = ((MessageEvent e) {
      final result = ResultMessage.fromJS(e.data);
      _pending?.complete(result);
      _pending = null;
    }).toJS;
  }

  @override
  Future<ResultMessage> calculate(String formula, int iterations) {
    _pending = Completer<ResultMessage>();
    final payload = {
      'formula': formula,
      'iterations': iterations,
    }.jsify()! as JSObject;
    _worker!.postMessage(payload);
    return _pending!.future;
  }

  @override
  void dispose() {
    _worker?.terminate();
    _worker = null;
  }
}
```

### 4.3 VM / Test Implementation (`lib/components/calculation_runner_vm.dart`)

```dart
import 'dart:isolate';
import '../models/result_message.dart';
import 'calculation_runner_interface.dart';
import 'package:my_package/calculation_engine.dart';

class CalculationRunnerImpl implements CalculationRunner {
  @override
  Future<ResultMessage> calculate(String formula, int iterations) async {
    return await Isolate.run(() {
      try {
        final result = performCalculation(formula, iterations: iterations);
        return CalculationResultMessage(result.value, result.summary);
      } catch (e) {
        return ErrorResultMessage(e.toString());
      }
    });
  }

  @override
  void dispose() {}
}
```

### 4.4 Conditional Export (`lib/components/calculation_runner.dart`)

```dart
export 'calculation_runner_vm.dart'
    if (dart.library.js_interop) 'calculation_runner_web.dart';
```
