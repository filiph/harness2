# Substrate App Seed Files

This directory contains untracked seed files and overlay dependencies copied into temporary workspaces during task staging (configured via `seed = "seed/<app>"` in `gym/flutter/apps/<app>.toml`).

## Sensitive Files & Gitignore Policy

Any file containing API keys, service credentials, tokens, or platform configs is ignored by `.gitignore` to prevent secret leakage:
- `firebase_options.dart`
- `credentials.json`, `service_account*.json`
- `google-services.json`, `GoogleService-Info.plist`
- `*.env*`, `*.key`, `*.secret`, `*.pem`

## Recreating Substrate App Seeds

If you clone `harness2` onto a new machine and need to run tasks for apps requiring local credentials:

### 1. Dashy (`seed/dashy`)
- **Required file**: `gym/flutter/seed/dashy/lib/firebase_options.dart`
- **Purpose**: Required by Dashy's `lib/main.dart` to compile.
- **Structure**:
  ```dart
  import 'package:firebase_core/firebase_core.dart' show FirebaseOptions;
  import 'package:flutter/foundation.dart' show defaultTargetPlatform, kIsWeb, TargetPlatform;

  class DefaultFirebaseOptions {
    static FirebaseOptions get currentPlatform {
      if (kIsWeb) return web;
      switch (defaultTargetPlatform) {
        case TargetPlatform.android: return android;
        case TargetPlatform.iOS: return ios;
        case TargetPlatform.macOS: return macos;
        default: throw UnsupportedError('Platform not supported');
      }
    }

    static const FirebaseOptions web = FirebaseOptions(
      apiKey: '...',
      appId: '1:185906263450:web:4931fcaaf62b0884df3623',
      messagingSenderId: '185906263450',
      projectId: 'dashy-demo',
      authDomain: 'dashy-demo.firebaseapp.com',
      storageBucket: 'dashy-demo.firebasestorage.app',
    );
    // Include macos, ios, android FirebaseOptions configs similarly.
  }
  ```
- **Note**: Unit and widget tests do not make live network calls to Firebase; dummy/mock keys or the rotated development credentials work fine.

### 2. Giant Robot (`seed/giant_robot`)
- Contains generated Steamworks C FFI initializers and interface bindings under `lib/steamworks/generated/`. These are tracked in git as they contain no credentials.

### 3. Bespoke (`seed/bespoke`)
- Contains `pubspec_overrides.yaml` for local package path resolution. Tracked in git.
