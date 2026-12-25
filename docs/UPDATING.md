# Moving to a new game build

For developers. RETUBED supports one build of the game at a time (`recomp/supported.json`). When the game updates,
the recovered source changes, so the repairs have to be replayed and checked against it. This is the order of work,
what each step tells you, and where a mistake stays quiet.

It has been done four times: v200599 to v200609 (2026-12-24, "Update 3 (Meatmas)": 75 source files changed, 6 added,
new firearm mechanisms and a gift spawner; six repairs retired because the game now does the same itself, and three
whole-method rewrites and one hand edit found writing the old logic over the new one or landing in the wrong method),
v200596 to v200599 (2026-12-17, a small patch: 3 source files changed, one of them with new logic, melee hits once per
collider per physics step), v200584 to v200596 (2026-12-10, a patch: 68 source
files changed, 5 added, 1 removed, done in an afternoon with the tools in `_analysis/tools/newbuild/`, record in
`port/REPAIRS.md`), and before that
v200551 to v200584 (2026-12-06, a firearm-handling rework, new enemies, and props; 185 source
files changed, 19 added, 3 removed). The record of that move is in `port/REPAIRS.md`, "Game builds".

## What an update touches

| Part | What changes | How loudly it breaks |
|---|---|---|
| Input checks | hashes, sizes, build and version names, pinned in about twenty places (`check_pins.py` lists them) | loud: every tool refuses the new files; the docs, export lists, and probes that name the build are quiet unless `check_pins.py` reads them |
| Recovered source | changed and new classes; every native address and metadata slot number moves | - |
| Repairs with an exact text or line anchor (about 160 of 304, and the 596 hand-edit blocks) | the text they look for may have shifted | loud: the patch stops |
| Repairs of a file that is gone or renamed (153 patches check for their file first) | nothing to repair | **quiet: exit 0** |
| Global and compiler-guided repairs (about 70) | fewer or more matches | **quiet: a different count is printed** |
| Whole-method replacements (about 65 patches, many hand edits) | the method they replace may have new logic | **quiet: the old logic is written over the new** |
| Repairs that carry numbers of one build (about 30) | addresses, slots, values read from the binary | mapped by patch 000 where the code is unchanged; new code keeps its own numbers |
| PC layer (`port/unity_test_kit/Assets/PortTest`) | game types and members it uses by name | compile error for direct use; **quiet for reflection by string** (264 uses) |
| Content tools | bundle list, scene names, three hand-written layout readers (loading scene, the localization library languages, Unity's shader program blobs for #577) | loud: the first two stop on a layout they do not know; **quiet: #577 counts a program it cannot locate as "not searched" and goes on** (it stops only when it found the out-of-range read and cannot rewrite it). Check with `python recomp/dev/check_tile_clamp.py <footlong.base.hdog>`: "not searched" must be 0; v200599: 6898 vertex programs searched, 36 clamped, 216 reads; v200609: 7018 searched, the same 36 clamped, 216 reads (the content log's "repair #577" line says the same) |

## Before a game update arrives

Keep the tree ready, so that the move starts with the new build's own work:

- `python recomp/dev/check_pins.py` says all pins agree, and `recomp/dev/baselines/` holds the effects and landing
  records of the supported build (`patch_effects.<build>.json`, `landing.<build>.json`).
- Disk and memory: plan on about 25 GB free on the drive of the repository (the new build's files, about 3 GB, its
  decompile, and two converter work folders of about 8 GB each). The recover stage is the part that needs memory; the
  converter runs as many scoped decompiler runs at once as the free memory allows. Never decompile the whole game.
- The engine check: `python recomp/dev/build_diff.py <old build folder> <new build folder>` lists the APK entries that
  differ and says whether `libunity.so` moved. If it did, the empty player, the Unity packages, and
  `recomp/assemblies.json` move first, before anything below.
- Get the files of the new build from the store client's install on the PC or from a headset
  (`python recomp/headset.py extract`; it says the build is not the supported one and copies the files anyway). Keep
  them in a folder named after the build, `vNNNNNN/`. `build_diff.py` also compares every content container,
  including the pre-order pack, which `recomp/headset.py` pins: a different pack needs a look before the release.

## The steps

1. **What the pins have to become.**

       python recomp/dev/check_pins.py --apk vNNNNNN/com.rustltd.h3vr2.apk --data vNNNNNN/com.rustltd.h3vr2/footlong.base.hdog --build vNNNNNN

   It lists every place the build is pinned (the converter, the content conversion, the headset tool, the release
   builder, the launcher manifest, the derived tables, the export allow-list and the leak scanner, the docs that state
   the supported build, the probes that expect the game's menu version, the `.gitignore` lines of the build's folders),
   the value each needs, and the per-build tables that do not exist yet. Change them together at the end (step 9);
   until then work on the developer side, which takes the build from `port/GAME_VERSION` or `PORT_GAME_VERSION`.

2. **Recover and compare first.** Recover the new APK with the pinned decompiler through the converter's own stages
   (`python _analysis/tools/newbuild/convert_as.py vNNNNNN <apk> --work <work> --out <out> --tools <tools.json>
   --stages verify,unpack,recover,sanitize`), then compare the recovered source with the last build's with the build
   numbers masked:

       python _analysis/tools/newbuild/real_diff.py _analysis/<old>/rewind_out/src _analysis/<new>/rewind_out/src _analysis/<new>/real_diff

   The changed, added, and removed files (`summary.tsv`, one diff per file) are what every later step is read against.
   Compare the content too (which bundles changed, `recomp/dev/check_tile_clamp.py` for #577) and read the game's own
   changelog beside the diffs: it names behavior the diffs only hint at, and a line like "fixed X" can mean that a
   repair of ours is now done by the game (step 7).

3. **Split the work into three tracks** that run at the same time, each with its own files:
   - **Repairs and compile** (this file's steps 4 to 9): `port/patches`, `port/src`, `port/REPAIRS.md`, the per-build
     tables, the pins, and the existing PC-layer files.
   - **Content tools**: `recomp/player` (the content conversion, the game settings table
     `port/unity_test_kit/game_settings.<build>.json`, the pre-order pack, #577's counts).
   - **What changed and probes**: a written reading of the diffs (new classes, changed behavior, removed members, the
     save format, a risk map from each changed file to the repairs and probes that touch it) and new probes for the
     new content, as new files under `port/unity_test_kit/Assets/PortTest` with their lines in `selftest.py`.
   Each track commits its own files by path; nobody empties `port/src` while another track reads it.

4. **Map the build's numbers**: `BUILDMAP_VIA=<old> PORT_GAME_VERSION=<new> python
   _analysis/tools/buildmap/make_build_map.py` writes `000_build_map.<build>.tsv`. Every number it cannot map is new
   code's: find each one (a string literal the new code loads goes into `recomp/derive/slots.<build>.json`'s list for
   its table). Then the per-build tables: `recomp/derive/tables.py` writes the derived ones (compare their hashes with
   the last build's), and the third-party body tables are copies only when those assemblies differ in numbers only in
   `real_diff`.

5. **Replay the repairs and keep going**: `python port/patches/apply_all.py --fresh --keep-going --effects
   _analysis/<build>/patch_effects.json --landing _analysis/<build>/landing.json` (or the converter's patch stage with
   `--patch-effects`, which writes both records and takes minutes instead of half an hour). The patches that stop are
   listed; the hand edits that no longer match go to `_analysis/<build>/pipeline_report/`.

6. **Find the repairs that went quiet**, with the two records of the build that works:

       python recomp/dev/patch_effects.py recomp/dev/baselines/patch_effects.<old>.json _analysis/<build>/patch_effects.json
       python recomp/dev/repair_landing.py recomp/dev/baselines/landing.<old>.json _analysis/<build>/landing.json \
              --old-src <old sanitize/src> --new-src <new sanitize/src> --changed _analysis/<build>/real_diff/summary.tsv

   The effects record says what each patch did (files, counts, output): read every line, "already applied" on a file
   the game changed is a finding. The landing record says where each repair landed: MOVED (now in another member or
   overload: an anchor that found the same text elsewhere), WHOLE ON NEW (it writes a whole member, or rewrites an
   async member from its state machine, and the game changed that member), GONE / FEWER and MORE, and the repairs in
   changed files. Every MOVED and WHOLE ON NEW line is read against the game's diff before anything else.

7. **Re-fit, re-derive, or retire.** A repair whose anchor moved is re-anchored (by shape where the decompiler's
   counters are involved). A whole-method repair over changed game code is re-derived on the new code: the game's new
   lines stay as the game has them, and machine-code notes are checked again on the new binary. **A repair the game
   now does itself is retired with a check of the game's own shape**: the patch stays, prints that it is retired, and
   stops if the old shape comes back, so it never passes quietly. Hand edits are re-fitted on a base tree (`python
   _analysis/tools/handedits/make_base.py <dir>`), captured with `capture.py`, anchored, and checked by replaying the
   table on the base and comparing byte for byte with the edited tree.

8. **New code and the PC layer**: compile through the converter's compile stage (all assemblies and the kit), repair
   what the new classes need as new numbered patches with a row in `port/REPAIRS.md`. The reflection by name in the PC
   layer does not fail to compile: check every name against the new source.

9. **Pins, tables, and the record**: `python _analysis/tools/newbuild/move_pins.py <old> <new>` moves every pin it can
   derive from the two builds' files (hashes, sizes, build names, version names, the docs, the export lists, the
   probes' menu version, the `.gitignore` lines); the update's name in the docs is changed by hand. Then
   `check_pins.py` without arguments until it says all agree, `python -m unittest` in `recomp/tests`, the new
   baselines (`<work>/patch/effects.json` and `landing.json` of a clean patch stage, copied to
   `recomp/dev/baselines/` with the build in their names), and the record of the move in `port/REPAIRS.md`, "Game
   builds".

10. **Release candidate**: build the release zip as for a release and rehearse with it, never with the working tree:
    the update path as the window does it (an installed older release updated to the candidate, the built game seen
    as out of date and built again), and a fresh setup from the zip, followed by the whole probe set
    (`recomp/player/selftest.py`). New weapons, enemies, and levels are what no old probe knows about; their probes
    come from the third track.

## What cost time in the v200609 move

About 80 minutes from the new build's files to a clean compile of every assembly, then about three hours of testing
before the release. The testing took longer than the repairs:

- Eight rounds of probe tuning. Most first failures of new probes were their own hand steps (a grip, a hand path, a
  trigger pulled before the gun was readied), not the game.
- Five leads that turned out to be the probes' doing or the game's own behavior: a pause when the test window lost
  focus, pooled effects destroyed by a probe's cleanup, guns spawned with the safety on or the hammer down, and two
  exceptions the game itself raises after an object is destroyed.
- By hand: finding where each repair landed (one rewrite had landed in the wrong overload and applied cleanly, two
  whole-method rewrites had written old logic over new game code), and the pins outside the pin checker (the export
  allow-list, the leak scanner, the docs, a probe's expected menu version).

What was changed because of it: `recomp/dev/repair_landing.py` and its per-build baseline do the landing check, and
`check_pins.py` and `move_pins.py` cover the export lists, the scanner, the docs, the probes' menu version, and the
`.gitignore` lines. `recomp/dev/build_diff.py` answers the engine and content questions in seconds. The withdraw
probe now checks the state it depends on (the pooper idle, the pause blocked) so that its failure names the cause;
probes for new content should do the same for what they act on (safety, hammer, the game paused).

## Probes for a new build

**The lists of new content.** `python recomp/dev/new_content.py <old footlong.base.hdog> <new footlong.base.hdog>`
compares the two builds' content containers entry by entry: new, gone, and changed entries (`--diff` writes them), and
for each new bundle the game classes it carries. It sorts the new items into kinds and writes
`recomp/player/new_items.json`:

- firearms by action: self-loading, pump, pump and semi-automatic, breach loading, revolver, bolt action
- melee items
- gloves and other wearables
- mounts: adapters with a mount of their own, muzzle devices, attachments, bayonets
- store boxes
- plain items (generic parts only)
- rooms and scenes

It also lists the classes that are new in the build's code and the changed scene bundles that now carry them. Each
kind names the probe that takes it, and a class that a dedicated probe is written for routes its bundle to that probe.
An item or a new class that no probe takes is reported as "new kind, not covered": the `newitems` probe fails on it, so
a new mechanism cannot pass untested.

`selftest.py` passes the list (`-porttest-new-items`) to these probes, each with fixed controls of older items put
through the same steps:

- `newguns`: firearms, with a break action, a pump, and a revolver as controls
- `knuckles`: melee items
- `gloves`: wearables, with two older gloves as controls
- `adapters`: mounts
- `newitems`: store boxes and plain items, and the coverage check

A kind the rules do not know gets a rule in `new_content.py` and a probe before the release.

**What the kit guarantees.** The probes for a new build are written on `NewBuildKit.cs`, whose header lists its rules:

- firearms are readied as the game's own spawner readies them
- each chamber gets a round of its own
- hammers are cocked from rest
- a break action is latched only by its own breech type
- no bolt is moved by setting its position (that skips the game's chambering)
- a button goes to the hand the interaction reads
- teardown removes the leaves first and never touches a destroyed root
- the pause is held off for the whole run, with every unpause logged
- every part runs guarded, so one failure names its line and the rest still runs
- the summary line is always written before the run's time is up
- a step that falls back on a direct call says FALLBACK and fails the step it replaced

`recomp/tests/test_probe_kit_rules.py` checks the rules that can be read in the source.

**The fast round.** A change in the probes alone does not need a converter rebuild:

- `python recomp/dev/fast_probes.py swap <game folder> --tools <tools.json>` compiles the probes against that folder's
  own assemblies with the pinned compiler and puts the new `PortTest.Game.dll` in place, with its start-up entries
  regenerated. It takes seconds. It refuses while a program runs from the folder or its test copies, and refuses a
  game a release installed unless told to.
- `python recomp/dev/fast_probes.py check --dlls <work>/compile --player <empty player>/RETUBED_Data/Managed --tools
  <tools.json>` compiles the probes against a new build's assemblies as soon as its repairs compile, so a renamed member
  shows up before any game run.

**What only a headset can check.** The feel of new mechanisms (a pump button, a lever, a friction lock), hand poses,
how new gloves and new items look, sounds, a real hand swipe where a velocity is judged, and anything a person does
with two hands at once. List them in the release notes' test plan.

**The rule.** A probe is never made to pass by removing a check. A check that cannot be met on the desktop is
replaced by one that tests the same thing another way, or it stays and fails with the reason.

**What we got wrong in the v200609 move, and what prevents it now.**

- The probes' hand steps were tuned in the game one round at a time, each round waiting for a full rebuild:
  `fast_probes.py` compiles against the new build's assemblies at once and swaps the probes in seconds.
- New probes did their own readying, loading, and teardown and met the game's quirks one by one (a shared round object,
  a hammer never raised, a compound root destroyed under them): the kit does these one way, and its rules are checked.
- The list of new content was made by hand: `new_content.py` makes it, and an item no probe covers fails the run.

## Publishing the release so players can update

`build_release.py` writes `RETUBED-update.json` beside the zip (version, the game build it converts, the zip's name,
size, and SHA-256, and the changelog's bullet points for the version: they are shown with the update question, so
write the version's entry in `CHANGELOG.md` before building). Upload both to the release. A player's RETUBED reads
the newest release that carries that file (by itself once a day when the player checked "Check for updates
automatically" in the window, or with "Check for updates now" in its Options), fetches the files
that differ from the release it has out of the zip on the release page (the whole zip only where that fails), checks
every file against the release's own list, and swaps the release in; the player's built game is then seen to be
from another release and is built again, stage by stage only where something changed. Raise `--version` for every release: a release with the same version is only
offered when its files differ and it was built later.

The changed files come out of the zip by HTTP Range requests. GitHub's file server refuses a request for the last bytes
of a file (`bytes=-n`) with 501 and serves a range that names both ends. Updaters up to 0.2.12 asked for the last
bytes, so every update from them downloads the whole zip. From 0.2.13 every request names both ends, and the zip's
size comes from `RETUBED-update.json`. Releases 0.2.9, 0.2.10, and 0.2.11 differ from 0.2.12 by 49 to 85 files and
about 2.5 MB of downloads in a 206 MB zip. Those files are the converter's text, the two file lists, the notices, and
`RETUBED.exe`. Python, .NET, and the tools stay the same and are copied from the player's own folder.

What the player goes through for a new game build: update RETUBED (drag the zip onto `RETUBED.exe`), connect the
Quest with the updated game, wait for the copy and the build. Saves and settings are untouched. Say in the release
notes which game build the release is for, and whether saves made by the older build load in it.

## What makes the next move cheaper

- Write a repair so that it fails when its target is missing. `if not os.path.exists(...): sys.exit(0)` is right for
  an assembly that is not in the tree at all, and wrong for a single file.
- Prefer a rule over the tree, or a compiler-guided loop, to an exact text; prefer an exact text to a whole-method
  replacement; when a whole method is replaced, say in the patch which build's method it was compared with.
- Keep numbers of a build (addresses, slots) out of patch code where a name will do; where they are needed, they are
  written in the numbering patch 000 maps to.
- In the PC layer, reach game members by direct reference where the access level allows, so the compiler checks them.
