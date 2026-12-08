# Choosing how to produce the Variants

Read this when the git strategy is not obvious, or when the app already has
variants sitting side by side in the source tree and you need to know whether to
follow that pattern. (Short answer: no.)

The rule itself (one Trial, N git states, harness first, harness byte-identical
across builds) is in `SKILL.md`. This file is only about *how* to produce the
differing trees.

## Strategy A: quick comparison, nothing committed

For "did that help?", where the answer is needed now and will not be quoted at
anyone. Cheapest path, and the one to reach for by default.

**If the change does not exist yet**, the tree never needs disturbing:

1. Add the harness to the working tree. It need never be committed.
2. `build_pair.sh baseline <trial> <session-dir>` — the tree as it is.
3. Make the change.
4. `build_pair.sh improved <trial> <session-dir>` — the tree with the change.

**If the change already exists** — the common case, since the user usually made
it before asking — build it first and stash second, per `SKILL.md` step 5. Never
stash first: that leaves their work in a stash across two multi-minute builds
instead of one.

The cost is worth stating to the user rather than glossing: **these results are
not reproducible.** `source` will read "uncommitted changes at <timestamp>",
which is a note, not a reference. Nobody can rebuild these APKs next month, so
if the answer might be quoted or revisited, use Strategy B instead.

## Strategy B: rigorous, worktrees per ref

For PR-vs-main, for anything that will be repeated, and for anything whose answer
will be shown to other people.

1. Commit the harness onto a base that every ref under comparison contains —
   usually the merge base, or `main` if you are comparing branches off it. This
   is the step that makes the rest possible: the Trial must *exist* in every git
   state you are about to build.
2. For each ref, materialise it somewhere disposable:

   ```sh
   git worktree add /tmp/bench-<name> <ref>
   ```

3. Build in each worktree, staging into the same session directory:

   ```sh
   cd /tmp/bench-<name> && /path/to/build_pair.sh <name> <trial> <session-dir>
   ```

4. `git worktree remove /tmp/bench-<name>` for each when done.

Two reasons to prefer worktrees over `git checkout` or `git stash` in place, and
they both matter:

**It never touches the tree the user is working in.** A build takes minutes. An
agent that runs `git stash`, builds, and then hits an error has left someone's
uncommitted work in a stash they did not create and may not find.

**Each Variant's provenance is a real commit.** `build_pair.sh` records
`git <sha>` with no dirty flag, so the Session Directory can be rebuilt exactly,
later, by anyone.

Caveat worth checking rather than assuming: a worktree needs its own
`flutter pub get`, and if the refs differ in dependencies they will resolve
differently — which is a genuine difference between the Variants, and may or may
not be the difference you meant to measure. Say which it is.

## Strategy C: variants side by side in the tree — avoid

You will occasionally meet an app that has `foo.dart` and `foo_optimized.dart`,
with two near-identical Trials to drive them. Do not extend that pattern, and do
not create it.

What it costs: a permanent fork of the code under study, plus two Trial files
that must be kept in sync by hand. Nothing checks that invariant. When they
drift, the Variants stop being comparable and *nothing warns anyone* — you get
numbers, they look fine, and they are answering a question nobody asked.

What it buys: one buildable checkout with no git manoeuvring, and a diff you can
read side by side. Real, but not worth the silent failure mode.

**The one legitimate exemption** is Benchmarkhor's own `example_apk`. It is a
test fixture for the rig itself, and it must produce an APK Pair per Variant from
a single clone, with no git history to lean on, so that anyone can exercise the
server. Read it as a fixture, never as the recommended shape for a real app's
harness — and note its own README admits the sync hazard. The reasoning is
recorded in that repo as ADR 0005, "A Variant is a git state".

If a user insists on this shape for a real app, make the cost explicit and then
do what they ask — but put the shared workload in one Variant-agnostic function
that both entrypoints call, so the two Trial files cannot drift.

## More than two Variants

Nothing special: N entries in `variants`, N calls to `build_pair.sh`, N pairs of
APKs flat in the session directory. Each **Round** runs every Variant once in
randomised order, so a third Variant multiplies wall-clock time by 1.5 at the
same `rounds`. Say the new total out loud before the user commits the device to
it.
