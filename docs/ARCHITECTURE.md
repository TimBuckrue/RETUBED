# How RETUBED works

Two halves run on the player's machine from the player's own files: the **code half** rebuilds the game's C# assemblies
for the PC, the **content half** converts the game's content for the PC. They meet in an **empty player**: a Unity PC
player built by this project without any game code or content, into which the converted parts are dropped. No Unity
editor runs on the player's machine.

```
 player's headset                               player's PC
 ----------------                               ------------------------------------------------------------------
 com.rustltd.h3vr2.apk  ---+--> verify (SHA-256 of the one supported build, v200609)
                           |
                           |  CODE HALF  (recomp/convert.py; each stage hash-checked, resumable, skipped when done)
                           +--> unpack      libil2cpp.so, global-metadata.dat out of the APK
                           +--> recover     Rewind decompiler, the game's assemblies in one run (about 5 GB RAM)
                           |                -> C# source + Rewind's rebuilt reference DLLs (stubs)
                           +--> derive      recomp/derive: the game data some repairs need (text tables, resource
                           |                bytes, hand poses, assembly attributes), read from the APK and the rebuilt
                           |                DLLs, so the repairs themselves carry no game data
                           +--> sanitize    _analysis/compile_gate/sanitize.py (mechanical clean-up)
                           +--> patch       port/patches/NNN_*.py in number order (the repairs; they are being moved
                           |                to finding the text they change by hash; derived data from `derive`)
                           +--> compile     Roslyn (csc) against the empty player's Unity / package DLLs and the
                           |                .NET Standard 2.1 reference set; Entities source generators
                           +--> ilpp        IL post-processing (Entities ISystem forwarders, type registry) by our host
                           |                -> Footlong*.dll, the tweening library, Sirenix, the localization library, ... (the game's assemblies, rebuilt)
                           |
 footlong.base.hdog  ------+  CONTENT HALF  (recomp/player/convert_content.py)
                           +--> bundles     asset bundles re-targeted Android -> Windows (ASTC -> BC7 / RGBAHalf)
                           +--> resources   the built-in Resources bundle, the loading-scene bundle
                           +--> banks       audio-engine sound banks, copied unchanged
                           |
 vendor downloads  --------+--> vendor      audio-engine integration, spatial-audio plugin, the haptics SDK: from their makers, by the player
                           |
 empty player (download) --+--> assemble    recomp/player/assemble.py: copy the empty player, add the rebuilt
                                            assemblies (ScriptingAssemblies.json, RuntimeInitializeOnLoads.json
                                            written from their metadata), link the content, write the launcher, add
                                            the OpenXR layer (built when a C compiler is found, see BUILDING.md)
                                            -> playable folder, started with RETUBED.cmd
```

## The code half

- **Recover.** Rewind reads `libil2cpp.so` and `global-metadata.dat` and writes C# per assembly. Its output is
  byte-identical run to run and machine to machine (measured), which matters because the repairs find their places by
  exact text. One run covers the game's own assemblies; with the engine's included it would need more than 86 GB of memory.
- **Sanitize and patch.** `sanitize.py` makes the output compilable in bulk; the repairs then restore what the
  decompiler got wrong or left out (see CONTRIBUTING.md). About 280 repairs run, 11 of them guided by compiler errors.
  On the development PC the patched tree is byte-identical to the development tree.
- **Compile and post-process.** Roslyn compiles the 23 game assemblies with the defines, options, and references Unity
  would use (`recomp/assemblies.json`). Unity's IL post-processors are reproduced by our own host
  (`recomp/tools/ilpp/`), with Burst's processor left out on purpose so the game's Burst code runs managed instead of
  calling itself in a loop. The resulting DLLs have the same metadata surface as the editor-built ones.

## The content half

The content container `footlong.base.hdog` (about 2.8 GB, downloaded by the game to the headset) holds the asset
bundles and sound banks. The converter re-targets the bundles to Windows and re-encodes textures the PC cannot use; the
game's shaders stay the Quest's Vulkan programs, which is why the PC build runs on Vulkan. Built-in resources and the
loading scene come from the APK's `data.unity3d`. The audio-engine bank key is derived from the player's files in memory at
every start and never written.

## The empty player

Built by the project once per release with Unity 6000.3.3f1 from the kit (`port/unity_test_kit`) and
`recomp/player/unity_editor`: Unity's runtime, the Unity packages the game uses (Entities, Collections, URP with the
game's tonemapping added, XR Interaction Toolkit, OpenXR, Input System), our kit assemblies (boot, PC VR platform,
controller profiles, RETUBED settings), and the project settings the game's content needs (layer names, physics,
fixed time step, render pipeline values). A preflight refuses to build if any game assembly or vendor plugin would end
up inside. Unity's Mono player loads assemblies listed in `ScriptingAssemblies.json`, so the rebuilt game DLLs are
added after the build.

## The kit

`port/unity_test_kit` holds our C# that runs inside the player: the boot sequence, the PC VR platform layer that takes
the place of the Quest platform, controller profiles for PC headsets, the RETUBED settings (the wrist menu's RETUBED tab
and the ConfiguR pages), the spectator camera,
and the probes (self-tests started with `-porttest-*` flags that log pass / fail lines). Repairs that need PC-side code
call into it by name.

## Game updates

`recomp/supported.json` pins the APK hash, the Rewind version, and the assembly groups. A new game build changes the
recovered source, so every repair's anchors have to be re-checked and the build-specific numbers re-mapped
(`port/patches/000_*` maps addresses between builds). That is a new release of this project.

## Where things are in this repository

| Path | What |
|---|---|
| `recomp/convert.py`, `recomp/recomplib/`, `recomp/tools/` | the code half |
| `recomp/derive/` | the derive stage: game datthe repairs need, from the player's own APK |
| `recomp/player/` | content conversion, assembly, launcher, the empty-player build scripts |
| `recomp/player/xr_layer/` | RETUBED's OpenXR layer for the start on Quest Link / Air Link (C), its build script, and its checks |
| `port/patches/`, `port/REPAIRS.md` | the repairs and their table |
| `port/unity_test_kit/` | the kit (C#, Editor scripts, content tools) |
| `_analysis/compile_gate/` | `sanitize.py` and the compile gate |
| `_analysis/tools/` | reverse-engineering helpers the repairs cite as evidence |
| `recomp/export/` | the export allow-list and the leak scanner that guard what is published |
| `recomp/tests/` | unit tests on synthetic input (no game files needed) |
