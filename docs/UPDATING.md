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
| Input checks | hashes, sizes, and build names, pinned in ten places | loud: every tool refuses the new files |
| Recovered source | changed and new classes; every native address and metadata slot number moves | - |
| Repairs with an exact text or line anchor (about 160 of 304, and the 596 hand-edit blocks) | the text they look for may have shifted | loud: the patch stops |
| Repairs of a file that is gone or renamed (153 patches check for their file first) | nothing to repair | **quiet: exit 0** |
| Global and compiler-guided repairs (about 70) | fewer or more matches | **quiet: a different count is printed** |
| Whole-method replacements (about 65 patches, many hand edits) | the method they replace may have new logic | **quiet: the old logic is written over the new** |
| Repairs that carry numbers of one build (about 30) | addresses, slots, values read from the binary | mapped by patch 000 where the code is unchanged; new code keeps its own numbers |
| PC layer (`port/unity_test_kit/Assets/PortTest`) | game types and members it uses by name | compile error for direct use; **quiet for reflection by string** (264 uses) |
| Content tools | bundle list, scene names, three hand-written layout readers (loading scene, the localization library languages, Unity's shader program blobs for #577) | loud: the first two stop on a layout they do not know; **quiet: #577 counts a program it cannot locate as "not searched" and goes on** (it stops only when it found the out-of-range read and cannot rewrite it). Check with `python recomp/dev/check_tile_clamp.py <footlong.base.hdog>`: "not searched" must be 0; v200599: 6898 vertex programs searched, 36 clamped, 216 reads; v200609: 7018 searched, the same 36 clamped, 216 reads (the content log's "repair #577" line says the same) |

## The steps

1. **Get the files** of the new build from a headset: `python recomp/headset.py extract` (it will say the build is
   not the supported one; the files are still copied). Keep them in a folder named after the build, `vNNNNNN/`.

2. **See what the pins have to become.**

       python recomp/dev/check_pins.py --apk vNNNNNN/com.rustltd.h3vr2.apk --data vNNNNNN/com.rustltd.h3vr2/footlong.base.hdog --build vNNNNNN

   It lists every place the build is pinned, the value each needs, and the per-build tables that do not exist yet.
   Change them together at the end (step 9); until then work on the developer side, which takes the build from
   `port/GAME_VERSION` or `PORT_GAME_VERSION`.

3. **Decompile** the new APK with the pinned Rewind (scoped `--assembly` runs, never the whole game) into
   `_analysis/<build>/rewind_out`, and compare it with the last build's (`_analysis/tools/tree_diff.py`): the list
   of changed, added, and removed files is what every later step is read against. If the engine changed (a new Unity
   version: `libunity.so` differs), stop here: the empty player, the Unity packages, and `recomp/assemblies.json` have
   to move first.

4. **Map the build's numbers**: `_analysis/tools/buildmap/make_build_map.py` writes `000_build_map.<build>.tsv`
   (native addresses and slot numbers of the new build, mapped to the numbering the patches are written in);
   `_analysis/tools/literals/make_tables.py` and `recomp/derive` make the string-literal tables.

5. **Replay the repairs and keep going**: tell the other sessions first (a fresh replay empties `port/src`), then

       python port/patches/apply_all.py --fresh --keep-going --effects _analysis/<build>/patch_effects.json

   The patches that stop are listed; the hand edits that no longer match go to
   `_analysis/<build>/pipeline_report/`, and `_analysis/tools/handedits/why_failed.py` shows the first line that
   differs for each.

6. **Find the repairs that went quiet.** This is the step that did not exist for the last move.

       python recomp/dev/patch_effects.py recomp/dev/baselines/patch_effects.v200609.json _analysis/<build>/patch_effects.json

   The baseline is what every patch did on the build that works: the files it changed and what it printed. The
   comparison lists, worst first, the patches that failed, did nothing, skipped, touched fewer files, or printed
   other counts. Read every line of it; "did nothing" on a file that still exists under another name is a repair
   that has to be pointed at the new name. (`convert.py --patch-effects` writes the same record to
   `<work>/patch/effects.json` once the converter accepts the build.)

7. **Check the replaced methods against the changed files.** A patch or hand edit that writes a whole method applies
   cleanly over a method whose logic changed. Cross-check the methods they replace with the changed-file list of
   step 3; `_analysis/tools/handedits/async_drift.py` does it for the state machines. Machine-code notes in
   `port/REPAIRS.md` (58 rows cite addresses) were made on the build named there: a repair whose method changed has
   to be compared with the new machine code again.

8. **New code**: compile (`python _analysis/compile_gate/ugate.py portsrc_gate`), repair what the new classes need
   as new numbered patches with a row in `port/REPAIRS.md`, capture the hand edits. Then the PC layer: it compiles
   against the game, so renamed types show up as errors; the reflection by name does not. Search
   `port/unity_test_kit/Assets/PortTest` for `GetField(`, `GetMethod(`, `GetProperty(`, and `Type.GetType(` and check
   each name against the new source (`ShaderWarmup.cs`, `RecompPage.cs`, `RecompSpectatorFx.cs`, `RecompShowcase.cs`
   hold most of them).

9. **Converter and release side**: change the pins `check_pins.py` listed, add the per-build tables, run
   `check_pins.py` again without arguments until it says all agree. Build from scratch, then:
   - `python -m unittest` over `recomp/tests` (the hashes of the derived tables in `test_derive.py` are per build);
   - the self-tests (`recomp/player/selftest.py <game folder>`) and the probes;
   - a new baseline for the next move: build with `--patch-effects` and copy `<work>/patch/effects.json` to
     `recomp/dev/baselines/patch_effects.<build>.json`;
   - play it. New enemies, weapons, and levels are exactly what no probe knows about yet.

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
