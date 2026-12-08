---
name: filiph-jaspr-static-migration
description: Guide for migrating legacy Dart web applications (AngularDart, dart:html) into high-performance Jaspr client islands embedded within static HTML pages.
disable-model-invocation: true
---

## When to Use This Skill

Use this skill when:
- Migrating legacy Dart web applications (e.g. AngularDart, raw `dart:html`, or deprecated `dorker` setups) to modern Dart 3.6+ and Jaspr.
- Embedding interactive Dart UI components into existing static HTML articles or documentation (the **Hybrid Client Island** pattern).
- Offloading intensive browser calculations (simulations, AST parsing, cryptography) to dedicated Web Workers using modern `package:web` and `dart:js_interop`.

---

## Migration Decision Tree & Workflow

```
1. Architecture Selection
   └── Is there existing static prose / documentation / SEO content?
       ├── YES → Use Hybrid Client Island (Static web/index.html + Jaspr Island)
       └── NO  → Standalone Jaspr Application

2. Dependency & Tooling Setup
   ├── Add jaspr: ^0.23.5, web: ^1.1.1
   ├── Add dev dependencies: build_runner, build_web_compilers, jaspr_builder
   ├── Configure pubspec.yaml jaspr: { mode: client, uses-flutter: false, styles: standalone }
   └── Create build.yaml with dart2js compiler options (-O1 / -O4)

3. Compute & Worker Boundary Isolation
   ├── Heavy compute (>16ms execution)?
   │   ├── YES → Create web/worker.dart + DedicatedWorkerGlobalScope + Conditional CalculationRunner
   │   └── NO  → In-component async execution
   └── Replace all dart:html references with package:web / dart:js_interop

4. Component Translation & Mounting
   ├── Place <div id="target-island"></div> in web/index.html
   ├── Convert AngularDart / HTML templates into Jaspr StatefulComponent
   └── Mount via runApp(attachToSelector: '#target-island', Component()) in lib/main.client.dart
```

---

## Core Migration Rules & Anti-Patterns (Pitfall Catalog)

To avoid common migration failures and friction, strictly adhere to these rules:

### 1. ❌ DO NOT Import Deprecated Web Libraries
- **Mistake**: Importing `dart:html`, `dart:js`, or `package:dorker`.
- **Correction**: Use `package:web` and `dart:js_interop`. See [reference/web-interop-and-workers.md](reference/web-interop-and-workers.md).

### 2. ❌ DO NOT Rewrite Entire Static Pages into Jaspr SSR / SPA
- **Mistake**: Converting all static prose, headers, images, and article text into Jaspr component trees. This degrades SEO, complicates editing, and breaks standard static builds.
- **Correction**: Keep `web/index.html` as static HTML. Mount Jaspr only into the designated container via `runApp(attachToSelector: '#island-id', ...)`. See [reference/component-migration.md](reference/component-migration.md).

### 3. ❌ DO NOT Skip `build.yaml` Dart2JS Configuration
- **Mistake**: Relying on default build_web_compilers settings, resulting in multi-megabyte dev bundles or Web Worker compilation failures.
- **Correction**: Always provide `build.yaml` configuring `dart2js` with `-O1` (or `-O4` for production). See [reference/build-and-tooling.md](reference/build-and-tooling.md).

### 4. ❌ DO NOT Freeze the UI Thread with Heavy Computations
- **Mistake**: Running Monte Carlo loops or intensive calculations synchronously or via microtasks in the main Dart thread.
- **Correction**: Offload to `web/worker.dart` using a dedicated Web Worker and strongly-typed JS interop messages.

### 5. ❌ DO NOT Break CLI & VM Unit Tests with Direct Web Imports
- **Mistake**: Directly importing `package:web` or `Worker` in shared business logic or calculation runners, causing `dart test` on the VM to fail.
- **Correction**: Use conditional imports (`export 'runner_vm.dart' if (dart.library.js_interop) 'runner_web.dart';`).

### 6. ❌ DO NOT Omit `styles: standalone` in Client Mode
- **Mistake**: Omitting `styles` in `pubspec.yaml`, triggering `[WARNING] jaspr.styles option "null" is not supported in client mode` during builds.
- **Correction**: Set `styles: standalone` under `jaspr:` in `pubspec.yaml` (client mode only supports standalone styles / external CSS).

### 7. ❌ DO NOT Wrap Interactive Inputs in Unhandled `<form>` Elements
- **Mistake**: Placing input fields inside `<form>` elements without intercepting submit events, causing the browser to trigger a full page reload when pressing Enter.
- **Correction**: Remove unnecessary `<form>` wrappers on client islands or explicitly call `preventDefault()` on Enter/submit events.

### 8. ❌ DO NOT Access DOM Event Properties Dynamically
- **Mistake**: Accessing `.key` or `.target.value` directly on dynamic Jaspr event objects, causing JS interop runtime failures or missed events.
- **Correction**: Cast event objects to typed `package:web` classes (`event as web.KeyboardEvent`) and check targets with `(target as JSAny?).isA<web.HTMLInputElement>()`.

---

## Detailed Reference Guides

For complete implementation templates, codecs, and build configurations, consult the modular references:

1. **[Build & Tooling Guide](reference/build-and-tooling.md)**: `pubspec.yaml`, `build.yaml`, dual-track `webdev`/`build_runner` vs `jaspr_cli` workflows.
2. **[Web Interop & Background Workers Guide](reference/web-interop-and-workers.md)**: `package:web` cheat sheet, Dedicated Web Workers, strongly-typed JS interop codecs, and multi-platform conditional runners.
3. **[Component Migration Guide](reference/component-migration.md)**: AngularDart template syntax translation, stateful component recipes, URL hash routing, and CSS integration.
