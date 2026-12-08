#!/usr/bin/env bash
#
# Build one APK Pair (Variant APK + Bridge APK) for a Benchmarkhor Session and
# stage it in a Session Directory.
#
#   build_pair.sh <variant-name> <target-dart-file> <session-dir>
#
#   variant-name      the key this Variant will have in session.json, e.g. "baseline"
#   target-dart-file  the Trial, e.g. integration_test/scroll_trial_test.dart
#   session-dir       where to stage the pair; created if absent
#
# Run once per Variant, from the root of the Flutter app, arranging the git state
# you want BETWEEN invocations. This script is deliberately git-blind: it builds
# whatever is in the tree right now. Git manipulation stays in the caller's hands
# and stays visible, because a build takes minutes and stashing someone's working
# tree behind their back loses work rather than merely data.
#
# What it does enforce is the invariant that makes a comparison valid: the
# harness must be byte-identical across every Variant in one Session. It hashes
# the harness on each run and refuses to build if the hash moved. If it refuses,
# do not work around it — something changed that invalidates the comparison.
#
# See http://monoclub.taile76d72.ts.net:60106/llms.txt for why each build flag
# below is what it is. Do not "tidy" them.

set -euo pipefail

die() { printf 'build_pair.sh: %s\n' "$*" >&2; exit 1; }
note() { printf '\n==> %s\n' "$*"; }

[ $# -eq 3 ] || die "usage: build_pair.sh <variant-name> <target-dart-file> <session-dir>"

variant="$1"
target="$2"
session_dir="$3"

case "$variant" in
  *[^a-zA-Z0-9_-]*) die "variant name '$variant' must be [a-zA-Z0-9_-] only: it becomes a JSON key and two filenames" ;;
esac

[ -f pubspec.yaml ] || die "run this from the root of the Flutter app (no pubspec.yaml here)"
[ -f "$target" ] || die "target Trial '$target' not found"
[ -x android/gradlew ] || die "android/gradlew not found or not executable"
command -v flutter >/dev/null || die "flutter not on PATH"

# ---------------------------------------------------------------------------
# The harness-identity check.
#
# Only these files are hashed. Other Trials in integration_test/ are irrelevant
# to this Variant, and hashing them would produce false refusals. Everything
# listed here, by contrast, changes what is measured or how it is launched.
# ---------------------------------------------------------------------------

sha() {
  if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi
}

harness_files=("$target" integration_test/frame_recorder.dart android/app/build.gradle.kts)
while IFS= read -r f; do harness_files+=("$f"); done < <(
  find android/app/src/androidTest test_driver -type f 2>/dev/null | sort
)

for f in "${harness_files[@]}"; do
  [ -f "$f" ] || die "harness file '$f' is missing; the harness must go in before any Variant is built"
done

# Hash each file individually and then hash the concatenation, so the result is
# independent of argument order but sensitive to any file's content or name.
# Looped rather than xargs'd because paths can contain spaces.
harness_hash="$(
  {
    while IFS= read -r f; do sha "$f"; done < <(printf '%s\n' "${harness_files[@]}" | sort -u)
  } | sha | cut -d' ' -f1
)"

mkdir -p "$session_dir"
hash_file="$session_dir/.benchmarkhor-harness-hash"

if [ -f "$hash_file" ]; then
  previous="$(cut -d' ' -f1 "$hash_file")"
  if [ "$previous" != "$harness_hash" ]; then
    printf 'build_pair.sh: REFUSING TO BUILD.\n' >&2
    printf '  The harness changed since the previous Variant in %s.\n' "$session_dir" >&2
    printf '  Variants built from different harnesses are not comparable, and\n' >&2
    printf '  nothing downstream would warn anyone.\n' >&2
    printf '    was: %s\n    now: %s\n' "$previous" "$harness_hash" >&2
    printf '  Either restore the harness, or start a fresh Session Directory and\n' >&2
    printf '  rebuild every Variant.\n' >&2
    printf '  Hashed: %s\n' "${harness_files[*]}" >&2
    exit 1
  fi
fi
# The hash is recorded only after a Variant is actually staged (see the end of
# this script), so a build that fails before staging anything does not lock the
# Session Directory to a harness it never used.

# ---------------------------------------------------------------------------
# Provenance. A Variant IS a git state, and session.json's `source` field is the
# only record of which one. It is documentation, not a reference — nothing
# resolves it — which is exactly why leaving it empty produces a Session nobody
# can interpret later.
# ---------------------------------------------------------------------------

if git rev-parse --git-dir >/dev/null 2>&1; then
  commit="$(git rev-parse --short HEAD 2>/dev/null || echo 'no-commits')"
  if [ -n "$(git status --porcelain 2>/dev/null)" ]; then
    source_desc="git $commit + uncommitted changes at $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  else
    source_desc="git $commit"
  fi
else
  source_desc="not a git repository, built $(date -u +%Y-%m-%dT%H:%M:%SZ)"
fi

# ---------------------------------------------------------------------------
# The build. Three flags here are load-bearing; /llms.txt explains each.
# ---------------------------------------------------------------------------

note "Cleaning (Gradle rewrites the APK zip in place and leaves dead space otherwise)"
flutter clean >/dev/null

note "Building Variant APK for '$variant' from $target"
flutter build apk --profile --target-platform android-arm64 -t "$target"

note "Building Bridge APK (assembleProfileAndroidTest, NOT assembleAndroidTest)"
(cd android && ./gradlew app:assembleProfileAndroidTest)

variant_apk=build/app/outputs/flutter-apk/app-profile.apk
bridge_apk=build/app/outputs/apk/androidTest/profile/app-profile-androidTest.apk
[ -f "$variant_apk" ] || die "expected Variant APK at $variant_apk"
[ -f "$bridge_apk" ] || die "expected Bridge APK at $bridge_apk"

# Flat in the Session Directory: the server resolves APK names relative to it and
# does not look in subdirectories.
cp "$variant_apk" "$session_dir/$variant.apk"
cp "$bridge_apk" "$session_dir/$variant-test.apk"

printf '%s  %s\n' "$harness_hash" "${harness_files[*]}" > "$hash_file"
printf '%s\t%s\n' "$variant" "$source_desc" >> "$session_dir/.benchmarkhor-sources.tsv"

note "Staged $variant"
ls -lh "$session_dir/$variant.apk" "$session_dir/$variant-test.apk" | sed 's/^/    /'
cat <<EOF

Put this into session.json under "variants":

    "$variant": {
      "apk": "$variant.apk",
      "test_apk": "$variant-test.apk",
      "source": "$source_desc"
    }

The Bridge APK holds no Dart and no Variant — it is byte-identical for every
Variant, and copied per Variant only so the Session Directory is self-contained.
EOF
