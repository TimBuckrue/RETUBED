"""RETUBED self-test: the desktop probes against an assembled game folder, one command, one summary.

    python selftest.py <assembled folder> [--only boot,bootflow,fade,strings,withdraw,lodrender,comparers] [--report <dir>]
                       [--list] [--launcher-data <dir>] [--only mods --mods <dir> --mod-plugin <ModTest.dll>]

Runs the player (no headset: the OpenXR runtime is hidden from it, as the kit's run_boot.py does) once per probe, with
the game's own boot and the kit's probes (port/unity_test_kit/Assets/PortTest/Game):
  boot       60 s from the game's opening: a scene becomes active, no crash
  bootflow   the opening as a player goes through it (save slot, Continue, Hub)       "bootflow: N passed, 0 failed"
  fade       Hub: ViewFade / scene-transition fades on the rendered picture          "fade: 9 passed, 0 failed" (today)
  strings    Hub, indoor range, StartScreen: localized texts                          "strings: N passed, 0 failed"
  langdanish, langturkish, langfrench (on request): the Hub started as a system set to Danish (da-DK), Turkish
             (tr-TR), or French (fr-FR) (a stand-in, Windows' settings untouched): the texts through I2's current
             language (the VendO's SpawnR and ChipR texts, every LocalizedString in the Hub, the drawn texts) read in
             English, English, and French, a term the game pins to English stays English, numbers keep the system's
             format, no language choice is saved (port/REPAIRS.md #575)            "strings: N passed, 0 failed"
             langdanishbefore: Danish without the fix (-porttest-no-i2-english), the comparison: texts show their keys
                                                                                    "strings: N passed, M failed"
  withdraw   a Facility run's Vendo resource withdraw buttons                          "withdraw: N passed, 0 failed"
  lodrender  a Facility run: LOD / mip rendering of props at distances                "lodrender: RESULT p/t PASS"
  comparers  the projectile hit comparer agrees with itself, sorts without throwing    "comparers: 3 passed, 0 failed"
  facility   a campaign run from the Hub's panel; the vending machines are in Hub mode in the Hub and not in the
             run (chip-unlocked items are Hub-only, as on Quest)                    "hubmode: 2 passed, 0 failed"
  fingercurl, psvr2, foveation, controllers, focuspause: the Recomp features, each with its own summary line
  trackingguard  Hub: an upside-down tracking space from the runtime (made-up head poses) is turned upright in the
             same frame and the turn comes off when the runtime's space is upright again  "trackingguard: 12 passed, 0 failed"
  cursorhide  Hub: the mouse pointer over the game window is hidden after two seconds without mouse movement or a
             button (a made-up mouse), comes back on movement, and stays with -pcvr-cursor-hide off
                                                                                    "cursorhide: 8 passed, 0 failed"
  uiinput    Hub: the game's menus take the headset's controllers only (RecompUiInput), with a made-up gamepad and
             mouse on the game's own UI module (XRUIInputModule): without the limit a mouse click on the game window
             presses the Recomp tab's Window Mode row seen through the camera (a player's report), the stick moves the
             row and the south button presses the VSync button; with the limit (the probe stands in for "a headset is
             in use") none of them does, XR input stays on; without a headset nothing is limited
                                                                                    "uiinput: 10 passed, 0 failed"
  hapticclips  Hub: the game's haptic clips played as their amplitude envelope without Meta's haptics runtime
             (RecompHapticClips, port/REPAIRS.md #571), recorded instead of sent: up to four firearms of different
             cartridges fired by the trigger (the clip their shot profile names, its envelope, the same for every
             cartridge as on Quest), a hand letting go mid-clip, a burst, both hands, StopHaptics and pausing, no work
             when idle, the old fixed pulse with the hooks unset, and the impulses against the envelope's mean and
             area at 72 / 90 / 120 / 144 fps, also across the hammer clip's hand-over to the shot clip; the
             comparison variants (-pcvr-haptic-render frequency / pcm, -pcvr-haptic-update hold) at the same rates,
             PCM sample by sample against the probe's own model of the Touch Plus renderer; the default render per
             simulated controller (Touch and Touch Plus: frequency; Index and a PS VR2 Sense seen as Touch: amplitude)
                                                                                    "hapticclips: 19 passed, 0 failed"
  indexsqueeze  Hub: a held powerup on simulated controllers (RecompIndexSqueeze): on an Index controller a hard
             squeeze (force 0.8 or more for 0.15 s) pops it in either hand, also a grab kept that hard from the start;
             a short spike, a capacitive hold, and a light squeeze (0.6) do not; the game's own condition (three
             of grip, trigger, face buttons, stick press) still pops on Index and on Touch; a hard grip on Touch and on
             a PS VR2 Sense seen as Touch does nothing extra; -pcvr-index-squeeze off stops it
                                                                                    "indexsqueeze: 11 passed, 0 failed"
  xrlost    Hub: the VR-loss guard (RecompXrLossGuard) with a made-up clock, a made-up stopped main thread, and the
             exit replaced by a recorder: it acts only after the plug-in's "Shutting down OpenXR." line in a session
             with VR, not when the main thread moves on or the game quits; it ends the game once, with its reason line,
             marker, and exit code, after the stop time, and in debug mode not before the launcher's stall snapshot
                                                                                    "xrlost: 10 passed, 0 failed"
  texquality  Hub, started with Texture Quality saved as Half Res (a recomp_settings.json written into its save folder,
             -porttest-keep-recomp). Content not built for it (the fallback: the build's texture stage failed or was
             stopped, so recomp_mipgroups.json is missing or stale; recomp/player/mipgroups.py): nothing applies, the
             Recomp Graphics row (Eighth Res to Full Res, left to right) is greyed out and moving it changes nothing
                                                                                    "texquality: 4 passed, 0 failed"
             Built (every build does it): the saved choice applies at start through the RecompWorld group's offset
             (the global limit stays); each bar position sets it; a world texture in the group, read through a
             point-sampled blit at full size,
             is smaller at Half Res and changes live both ways; an item icon, a scope reticle, the UI atlas, and an
             in-world screen are identical at Half Res and Full Res; the choice is saved
                                                                                    "texquality: 10 passed, 0 failed"
  texmem     on request only (--only texmem): one start per Texture Quality value (-pcvr-texture-quality full, half,
             quarter, eighth), each in the Hub and then the first Facility level of a campaign run: the process's
             dedicated graphics memory (DXGI) in each, as a table; the content must be built for Texture Quality
             (every build does it: convert.py's texture stage), else the switch is ignored
                                                                                    "texmem: 1 passed, 0 failed" x 4
  patrol     on request only (--only patrol): a Facility free-play level (default FLevel_Bunker1_InfectedReach;
             --player-arg=-porttest-patrol-level --player-arg=FLevel_Bunker4_Habs for Habs): the nav mesh is built
             with the game's agent settings, every patrol route is connected, unalerted hall patrols and squads of
             Greydogs and Operators walk their routes and engage an enemy they see (port/REPAIRS.md #565, #566)
                                                                                    "patrol: N passed, 0 failed"
  scopezoom  Hub: every variable scope's zoom, turned by a hand (left hand holds the scope, the right grabs the zoom
             ring or throw lever and turns about its axis): the ring follows, reaches both ends of the zoom curve, keeps
             the 5 degree deadzone; the lever changes and keeps its setting (port/REPAIRS.md #563)
                                                                                    "scopezoom: N passed, 0 failed"
  scopedof   Hub: the spectator's Depth of Field while looking through the 1-4x scope (spawned as scopezoom does, held on
             the head's axis at its eye relief, time frozen): the scope renders its picture, the lens region is as sharp
             with Depth of Field on as with it off (the effect is off in scope view), and with the scope lowered the
             effect is back                                                      "scopedof: 3 passed, 0 failed"
             (on request, and NOT VALID yet, 2026-12-17: the probe holds the scope the wrong way round and its two
             pictures are of a scene that moved, so it fails with and without the rule. To repair with the proper fix.)
             scopedofbefore (on request): the same with -porttest-no-scope-dof-off, the comparison: the lens picture is
             blurred                                                             "scopedof: 2 passed, 1 failed"
  challengetargets  the small challenges range: every range challenge's target groups spawned by the game's own
             Challenge.StartGroup; each target carries its definition's score / hit / multi-hit type and score target,
             no-shoot targets drawn as no-shoot, and a made-up target set (port/REPAIRS.md #564)
                                                                                    "challengetargets: N passed, 0 failed"
  attachdestroy  Hub: an item's handler chains on a compound go on and come off one handler at a time
             (port/REPAIRS.md #570): on pure delegates, every reachable state runs the same handlers in the same order
             as the original's whole-chain add and remove, without its InvalidOperationException; with the game's own
             affix and unaffix (an M1911A1 and its magazine), destroying the firearm, joined or after the magazine is
             released, logs no exception and the compound's Throwable takes all its handlers off
                                                                                    "attachdestroy: N passed, 0 failed"
  melee      Hub: a melee weapon hits a collider once per physics step (game build v200599 on): the Hammer is an
             UpdateManager FixedUpdate behaviour while enabled and not while disabled, the colliders it touched are
             forgotten at the next physics step, and thrown at a probe target with each collision delivered twice in the
             same step it deals one blunt hit per step (v200609 has no log line of the hit any more: none may appear),
             and hits again on a later throw
                                                                                    "melee: 6 passed, 0 failed"
  muzzlelight     Hub: the muzzle flash light as the game makes it (port/REPAIRS.md #573): the shared muzzle profile at
             the derringer's .357 strengths shows its flash and smoke and reports the light flash it asks for; the light
             is on in a render after it and after a direct CreateLightFlash, never for a .22-like flash, and off again
             when switched on from outside with no flash                     "muzzlelight: 8 passed, 0 failed"
  muzzlelightoff  the same with -no-muzzle-flash: the flash and smoke as before, the flashes reported, the light off in
             every render                                                    "muzzlelight: 8 passed, 0 failed"
  muzzlelighttiny  the same with -muzzle-light-tiny: the light on as in the game, its range 0.01 m in every lit render
                                                                             "muzzlelight: 8 passed, 0 failed"
  muzzlelightdark  the same with -muzzle-light-dark: the light on as in the game, its intensity 0.0001 in every lit
             render                                                          "muzzlelight: 8 passed, 0 failed"
  muzzlelightfacility  on request only (--only muzzlelightfacility): the muzzlelight probe in the first Facility level
             of a campaign run instead of the Hub (-porttest-facility -porttest-muzzlelight-facility):
             the light comes on there, where the AMD reports happen (with a validation layer in the environment, the
             closest desktop run of that case)                                "muzzlelight: 8 passed, 0 failed"
  muzzlepicture, muzzlepicturefacility  on request only: the muzzlelight probe (Hub, or the Facility as above) and then
             a picture: the ambient particles (Shader Graphs/ParticleScattering, the shader repair #577 changes) found,
             logged with their place, frozen in one state, the light on at the probe's spot, two pictures from the
             head's view one frame apart in <report>/pictures_<probe> (muzzle_picture_a.png, _b.png; their
             difference is the run's noise). Run on content without the repair and with it: the before / after pair
                                                                             "muzzlelight: 9 passed, 0 failed"
  lightlimits     Hub: URP's light limits as the game's shaders were compiled (the Quest's, port/REPAIRS.md #574):
             the limits at start, the light tiles of a 1280x720 and a 2016x2224 picture against the
             shaders' 4096 words with the Quest's limits and with URP's desktop limits, the probe's own light rendered
             with each (pictures and porttest_lightlimits_table.txt in the report)  "lightlimits: 5 passed, 0 failed"
  lightlimitsoff  the same with -pc-light-limits: the desktop limits at start, the same pictures and table
                                                                             "lightlimits: 5 passed, 0 failed"
  vismesh    Hub: URP's post-processing kept off the runtime's lens mesh (port/REPAIRS.md #578): the switch, URP's
             gate where the code expects it, the flag off from boot, a set and read round trip, the lens mesh passes
             of the uber post and final post shaders in the build, no eye line without a headset
                                                                             "vismesh: 6 passed, 0 failed"
  wrist      Hub: RETUBED's page on the wrist menu (RecompWrist), the menu held open in front of the head camera and
             pressed as the player does: the RETUBED tab left of the game's tabs and never in their row, RETUBED's
             sections in order, the camera row alone while the spectator camera is off, a press of it in RecompSettings
             and on the ConfiguR row, rows with no gap where a hidden row is, a LOD Distance step both ways between the
             wrist and ConfiguR, Reset to Quest Defaults alone on its screen, every label of every screen fitting its
             control, the list paged with three test pages; pictures of the tab, the list, and every screen of each
             section in <report>/pictures_wrist                             "wrist: N passed, 0 failed"
  wristyield  Hub: RETUBED gives its wrist tab up to a TubeKit that draws its own: a stand-in object named as TubeKit's
             tab takes RETUBED's tab and page off (none 6 s later), back once it is gone; a made-up TubeKit assembly with
             the client marker keeps the tab, one without it takes it off, WristHandshake.Claim brings it back
                                                                             "wristyield: 10 passed, 0 failed"
  wristhook  Hub: the public wrist hook a mod uses without TubeKit (Retubed.WristMenu): a test page and action button
             after RETUBED's sections, the button pressed once, a toggle, a choice, and a step calling set and showing
             their texts, a list rebuilt while open, an action row, a label, a hidden row with no gap, a dimmed row with
             its reason taking no change, a reason asked when drawn, a throwing get said once, buttons by order, a
             button opening a page (PortShowPage), WristHandshake version 2 by reflection (claim, ordered button
             opening its page, a reason asked when drawn), and PortRemove
                                                                             "wristhook: 30 passed, 0 failed"
  mods       on request only (--only mods): BepInEx as RETUBED starts it with mods on (winhttp.dll beside the game
             program of a test copy of its own, <folder>_selftest_mods; BepInEx outside it, <report>/mods/BepInEx, with
             core from --mods and the test plugin --mod-plugin, recomp/player/modtest/ModTest.cs built by
             build_modtest.py; only the two --doorstop-* arguments): the plugin loads, patches two game methods, and
             sees both run, in the Hub                                                  "mods: 5 passed, 0 failed"
             (in the game's log and in BepInEx's LogOutput.log, which must also show the plugin loaded)
  h3mods     on request only (--only h3mods): Quest mods compiled by recomp/h3mod.py and staged into a test copy's
             content folder (h3mod.py stage): Hub; the game's content system has each mod's bundles and asset GUIDs,
             its new definitions under their content IDs, its icons load, its items spawn with meshes, supported
             shaders, and PC texture formats, its re-encoded textures load as compiled (BC7), and the fields the
             recipes set hold the compiled values (h3mods.json beside the modules lists them)
                                                                                    "h3mods: N passed, 0 failed"
  h3modsave, h3modload  on request only, in this order, with the same --report: a save that names an item of a Quest
             mod that was removed afterwards (port/unity_test_kit/Assets/PortTest/Game/H3ModSavesProbe.cs).
             h3modsave on a folder made by h3mod.py stage (the mods compiled in), in the Hub: vault entries (a mod item alone,
             a game gun with the mod's magazine, a game gun with the mod's rounds, two made by the probe with a part
             whose content ID no content has) and the Hub's saved player state (a mod item in the left hand, a game gun
             with the mod's magazine in the right, the mod's round and a magazine of them in pockets), copied to
             <report>/h3modsaves/userdata, and its own save folder is put back.
             h3modload on the same game without the mods, its save folder begun as a copy of that copy: what Player.Start
             and the game's next save do with the saved state, each part restored alone, each vault entry restored, and
             the VendO's vault page in the Indoor Range (the text each entry's page ends on, a Load press)
             (findings: <report>/h3modsaves/load_findings.txt)       "h3modsave: N passed, 0 failed", "h3modload: ..."
  debuglog  Play (Debug)'s log (-recomp-debug): Hub, a deliberate 2 s main-thread stall (-porttest-debug-stall); the
             log has its header, heartbeats, the stall (start, while, end), the slow frame, Unity's messages; the
             heartbeat's graphics memory (used > 0, within the budget) and XR frames (the game's frames counted), and
             the one-time "Graphics memory is full" line (made to appear) once in the debug and engine logs; shots by
             others (made-up shooters through the game's own paths: a Sosig gun's shot event with its muzzle light, a
             turret through EventTracker, two projectiles one line, 25 in a frame: 20 lines and a "more" line); the
             engine log's VR lines: a made-up OpenXR error mirrored as XR once, harmless lines not, and a warning
             through Unity's own log not repeated; the heartbeat's parts of the frame (they add up to the frame time,
             and the mark at the start of the player loop splits the time after rendering into the end of the frame
             and the start of the next), the log's own cost in every heartbeat with the Sosig count under 1 ms, and
             the Sosig count from the game's own list against a search of the scene
                                                                                    "debuglog: 28 passed, 0 failed"
             (its file: <report>/debug_selftest_debuglog.log; with the debug start's engine switches, -timestamps
             and -log-memory-performance-stats, so its engine log lines begin with a time: its exceptions count 0)
  Game build v200609 (the Meatmas update), each "<name>: N passed, 0 failed"; the shared parts are NewBuildKit.cs:
  spas       Hub: the SPAS-12 spawns with its pump handle and action lock, loads, both safeties by hand (on, then off),
             fires and gas-cycles with the pump forward; the left hand on the pump with B/Y slides it back into pump mode (gas port closed), a shot does
             not cycle, racking the pump chambers a round, it fires again; the A/X lever, a save in pump mode, and back
  newguns    Hub: controls first (CoachGun12g, Model37, PythonRevolver), then AKMS, AKS74, AKS74U, CivFlattopAR15,
             CortariShotgun_12Gauge, CoachGun12g_Full and _SawedOff: each spawns, loads and is readied as the game's
             spawner readies a firearm, fires, is ready again (gas, a traced hand stroke on a pump, or its next barrel),
             fires again;
             the AR-15 stock's friction lock (its saved state, the stock lever opens it, B/Y moves the hand to it)
  fcgrewrite Hub: the rewritten selector and bolt catch on old firearms (M4A1, AKM, M1911A1; G17Gen3, M4A1): one B/Y
             press is one selector step, safe blocks the trigger, the last shot locks the action open, B/Y releases it
  carrierholdopen  Hub: the magazine carrier's hold-open (SPAS12 and others that have one): engaged when empty,
             PressHoldOpen, the hand release trigger, the hold-open button on B/Y, and a round on the carrier
  knuckles   Hub: both brass knuckles are melee weapons: a held punch and a throw deal one blunt hit per physics step
  gloves     Hub: the new gloves put in the player's glove slots are worn on both hands and drawn
  meatmas    Hub: the Meatmas gift spawner's boxes, opening one (its items, no exception), the opened list saved and
             read back, a gift opened in the hand, the MeatmasBox item and its material randomizer (scratch save folder)
  adapters   Hub: the four muzzle rail adapters and the bayonet adapter mount on a firearm, hold an attachment of their
             own through a fall, and survive a save
  saveformat Hub: ScoreableLoot in saved objects, a save without it (the v200599 shape) loads, the new savable parts
             (pump, friction lock, material pick) survive a save file, SaveSceneState and the scene file round trip
  facilitychanges  a campaign run (as facility): no run in progress in the Hub, the Facility panel's daily run menu, the
             run saved as in progress at the level's start, loot marked scoreable and the player's own items not, then
             the extraction with loot in a pocket (scored once), the scoreboard scene, no run in progress after it
  newitems   Hub: the coverage gate of the new build's item list (every new item and every new class has a probe; a
             new kind not covered fails), the new store boxes (filled and opened) and plain items (held)
  The new-build probes newguns, knuckles, gloves, adapters, newitems take their subjects from the new build's item list
  (recomp/dev/new_content.py; default recomp/player/new_items.json, --new-items FILE): -porttest-new-items <file>.
  spasfeed   on request only: the SPAS-12's feeding in semi-automatic measured (failures to feed by round, display and
             frame rate, uneven frames, and left-hand case; the load crossing of every cycle), with box-fed controls;
             -porttest-spasfeed-crossing off|on|both turns repair #586 off or on for each case (both: each case twice)
  sweeprepairs  Hub, then the certification range: proof of the sweep's repairs 600 to 610 (the sosig filter, the
             break-open sound, InVentO's page direction, the WienRpedia's definitions, the settings dropdowns' captions,
             the lessons' step buttons, and a quick part for the packages' pure-logic repairs: I2's plurals, spreadsheet
             import, query result, and file load, Odin's NaN comparers, the motor's NaN velocity, the hit effect, the plug
             tween), each check meant to fail on a game without the repair
  sweeprepairsfacility  on request only: repair 601 in a Facility run (the 3D map built in one call)
  save       on request only: the Hub's save and restore end to end (SaveRoundTripProbe.cs, port/REPAIRS.md #160-#165)
Each probe passes when its summary line says 0 failed (lodrender: p == t), the player exits without "Crash!!!", and
(boot) a scene became active. Exceptions in the log are counted and shown.

Saves: the player writes its saves under %USERPROFILE%/AppData/LocalLow/<company>/<product>. So that a self-test never
touches the player's own saves, it runs a test copy of the folder (<folder>_selftest, hard links; only
globalgamemanagers is a real copy) whose product name is changed to one of the same length (e.g. RETZTST): its
saves go to their own folder, which is left in place (this tool never deletes anything under AppData).
RECOMPLAUNCHER_DATA is removed from the player's environment; --launcher-data <dir> sets it to <dir> instead, as
RecompLauncher does: the saves then go to <dir>/userdata (port/REPAIRS.md #550), and an extra "userdata" row checks
that the game wrote SaveData there and nothing under the test product's LocalLow folder.
RETUBED_SELFTEST_TIME_SCALE=<x> (an environment variable, 1 to 100, default 1): every probe's time and time limit are
multiplied by x (the player's -porttest-auto time too), and the player gets -porttest-time-scale x, which stretches the
muzzle light probe's wait for its scene (boot mode's own 180 s wait for the first scene is in the base player and stays:
past it boot mode waits its -porttest-auto time, which is scaled). For runs that are slow on purpose: a GPU-assisted
validation layer in the environment.
Logs and probe images: <report> (default <folder>_selftest/report). The FMOD bank key is derived as the launcher does
and passed in the player's environment only.
"""
import os, re, sys, json, time, shutil, struct, argparse, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))

HUB = 'extref://footlong.base/SceneDef_Hub'
PICTURES = '<pictures>'     # in a probe's flags: <report>/pictures_<probe> (run_probe puts the folder in)
PROBES = {   # name: (scene ref or None, extra flags, seconds, timeout, summary regex)
    'boot': (None, [], 60, 300, None),
    'bootflow': (None, ['-porttest-bootflow'], 150, 330, r'\[PortTest\] bootflow: (\d+) passed, (\d+) failed'),
    'fade': (HUB, ['-porttest-fade'], 60, 300, r'\[PortTest\] fade: (\d+) passed, (\d+) failed'),
    'strings': (HUB, ['-porttest-strings'], 600, 900, r'\[PortTest\] strings: (\d+) passed, (\d+) failed'),
    # on request only: the strings probe's language mode (port/REPAIRS.md #575), the Hub started as a system set to
    # another language (-porttest-device-language stands in for Windows' display language, -porttest-culture for its
    # format); langdanishbefore is the comparison run without the fix (it fails: texts show their keys)
    'langdanishbefore': (HUB, ['-porttest-strings', '-porttest-strings-language', 'English', '-porttest-device-language', 'Danish',
                               '-porttest-culture', 'da-DK', '-porttest-no-i2-english'], 420, 720, r'\[PortTest\] strings: (\d+) passed, (\d+) failed'),
    'langdanish': (HUB, ['-porttest-strings', '-porttest-strings-language', 'English', '-porttest-device-language', 'Danish',
                         '-porttest-culture', 'da-DK'], 420, 720, r'\[PortTest\] strings: (\d+) passed, (\d+) failed'),
    'langturkish': (HUB, ['-porttest-strings', '-porttest-strings-language', 'English', '-porttest-device-language', 'Turkish',
                          '-porttest-culture', 'tr-TR'], 420, 720, r'\[PortTest\] strings: (\d+) passed, (\d+) failed'),
    'langfrench': (HUB, ['-porttest-strings', '-porttest-strings-language', 'French', '-porttest-device-language', 'French',
                         '-porttest-culture', 'fr-FR'], 420, 720, r'\[PortTest\] strings: (\d+) passed, (\d+) failed'),
    'withdraw': (HUB, ['-porttest-facility', '-porttest-withdraw'], 300, 480, r'\[PortTest\] withdraw: (\d+) passed, (\d+) failed'),
    'lodrender': (HUB, ['-porttest-facility', '-porttest-lodrender'], 300, 480, r'\[PortTest\] lodrender: RESULT (\d+)/(\d+)'),
    'comparers': (None, ['-porttest-comparers'], 40, 240, r'\[PortTest\] comparers: (\d+) passed, (\d+) failed'),
    'fingercurl': (HUB, ['-porttest-fingercurl'], 60, 200, r'\[PortTest\] fingercurl: (\d+) passed, (\d+) failed'),
    'psvr2': (HUB, ['-porttest-psvr2'], 110, 300, r'\[PortTest\] psvr2: (\d+) passed, (\d+) failed'),
    'foveation': (HUB, ['-porttest-foveation'], 45, 200, r'\[PortTest\] foveation: (\d+) passed, (\d+) failed'),
    # (with the PlayStation VR2 Sense thumb checks: about 30 s of hand poses more than before)
    'controllers': (HUB, ['-porttest-controllers'], 130, 300, r'controllers: SUMMARY (\d+) PASS, (\d+) FAIL'),
    'focuspause': (HUB, ['-porttest-focuspause'], 60, 200, r'\[PortTest\] focuspause: (\d+) passed, (\d+) failed'),
    'trackingguard': (HUB, ['-porttest-trackingguard'], 60, 200, r'\[PortTest\] trackingguard: (\d+) passed, (\d+) failed'),
    'cursorhide': (HUB, ['-porttest-cursorhide'], 60, 200, r'\[PortTest\] cursorhide: (\d+) passed, (\d+) failed'),
    'uiinput': (HUB, ['-porttest-uiinput'], 90, 300, r'\[PortTest\] uiinput: (\d+) passed, (\d+) failed'),
    'hapticclips': (HUB, ['-porttest-hapticclips'], 120, 300, r'\[PortTest\] hapticclips: (\d+) passed, (\d+) failed'),
    'indexsqueeze': (HUB, ['-porttest-indexsqueeze'], 120, 300, r'\[PortTest\] indexsqueeze: (\d+) passed, (\d+) failed'),
    'xrlost': (HUB, ['-porttest-xrlost'], 60, 200, r'\[PortTest\] xrlost: (\d+) passed, (\d+) failed'),
    'scopezoom': (HUB, ['-porttest-scopezoom'], 240, 480, r'\[PortTest\] scopezoom: (\d+) passed, (\d+) failed'),
    'scopedof': (HUB, ['-porttest-scopedof'], 120, 300, r'\[PortTest\] scopedof: (\d+) passed, (\d+) failed'),
    # on request only: the comparison run without the scope view rule (it fails: the lens picture is blurred)
    'scopedofbefore': (HUB, ['-porttest-scopedof', '-porttest-no-scope-dof-off'], 120, 300, r'\[PortTest\] scopedof: (\d+) passed, (\d+) failed'),
    'challengetargets': ('extref://footlong.base/SceneDef_ChallengesRange', ['-porttest-challengetargets'], 120, 360,
                         r'\[PortTest\] challengetargets: (\d+) passed, (\d+) failed'),
    'attachdestroy': (HUB, ['-porttest-attachdestroy'], 120, 300, r'\[PortTest\] attachdestroy: (\d+) passed, (\d+) failed'),
    'melee': (HUB, ['-porttest-melee'], 90, 300, r'\[PortTest\] melee: (\d+) passed, (\d+) failed'),
    'muzzlelight': (HUB, ['-porttest-muzzlelight'], 60, 240, r'\[PortTest\] muzzlelight: (\d+) passed, (\d+) failed'),
    'muzzlelightoff': (HUB, ['-porttest-muzzlelight', '-no-muzzle-flash'], 60, 240, r'\[PortTest\] muzzlelight: (\d+) passed, (\d+) failed'),
    'muzzlelighttiny': (HUB, ['-porttest-muzzlelight', '-muzzle-light-tiny'], 60, 240, r'\[PortTest\] muzzlelight: (\d+) passed, (\d+) failed'),
    'muzzlelightdark': (HUB, ['-porttest-muzzlelight', '-muzzle-light-dark'], 60, 240, r'\[PortTest\] muzzlelight: (\d+) passed, (\d+) failed'),
    # on request only: the same probe in a Facility free-play level (for a run under a validation layer)
    'muzzlelightfacility': (HUB, ['-porttest-facility', '-porttest-muzzlelight', '-porttest-muzzlelight-facility'], 300, 600, r'\[PortTest\] muzzlelight: (\d+) passed, (\d+) failed'),
    # on request only: the same with the picture of the ambient particles lit by the light (port/REPAIRS.md #577)
    'muzzlepicture': (HUB, ['-porttest-muzzlelight', '-porttest-muzzlelight-picture', PICTURES], 60, 240, r'\[PortTest\] muzzlelight: (\d+) passed, (\d+) failed'),
    'muzzlepicturefacility': (HUB, ['-porttest-facility', '-porttest-muzzlelight', '-porttest-muzzlelight-facility',
                                    '-porttest-muzzlelight-picture', PICTURES], 300, 600, r'\[PortTest\] muzzlelight: (\d+) passed, (\d+) failed'),
    'lightlimits': (HUB, ['-porttest-lightlimits'], 60, 240, r'\[PortTest\] lightlimits: (\d+) passed, (\d+) failed'),
    'lightlimitsoff': (HUB, ['-porttest-lightlimits', '-pc-light-limits'], 60, 240, r'\[PortTest\] lightlimits: (\d+) passed, (\d+) failed'),
    'vismesh': (HUB, ['-porttest-vismesh'], 45, 200, r'\[PortTest\] vismesh: (\d+) passed, (\d+) failed'),
    'wrist': (HUB, ['-porttest-wrist', '-porttest-wrist-pictures', PICTURES], 120, 300, r'\[PortTest\] wrist: (\d+) passed, (\d+) failed'),
    'wristyield': (HUB, ['-porttest-wristyield'], 90, 240, r'\[PortTest\] wristyield: (\d+) passed, (\d+) failed'),
    'wristhook': (HUB, ['-porttest-wristhook'], 90, 240, r'\[PortTest\] wristhook: (\d+) passed, (\d+) failed'),
    'facility': (HUB, ['-porttest-facility'], 150, 300, r'\[PortTest\] hubmode: (\d+) passed, (\d+) failed'),
    'patrol': (HUB, ['-porttest-facility', '-porttest-facility-mode', 'free', '-porttest-patrol'], 900, 1200,
               r'\[PortTest\] patrol: (\d+) passed, (\d+) failed'),
    # on request only (--only mods, with --mods and --mod-plugin): BepInEx through UnityDoorstop, see run_mods_probe
    'mods': (HUB, [], 180, 360, r'\] mods: (\d+) passed, (\d+) failed'),
    # on request only (--only h3mods): a folder whose Content has compiled Quest mods (recomp/h3mod.py stage)
    'h3mods': (HUB, ['-porttest-h3mods'], 240, 480, r'\[PortTest\] h3mods: (\d+) passed, (\d+) failed'),
    # on request only, h3modsave first (a folder with the Quest mods staged), then h3modload (the same game without them)
    'h3modsave': (HUB, ['-porttest-h3modsave'], 240, 480, r'\[PortTest\] h3modsave: (\d+) passed, (\d+) failed'),
    'h3modload': (HUB, ['-porttest-h3modload'], 300, 600, r'\[PortTest\] h3modload: (\d+) passed, (\d+) failed'),
    'debuglog': (HUB, ['-recomp-debug', '-porttest-debug-stall', '-timestamps', '-log-memory-performance-stats'], 120, 300, r'\[PortTest\] debuglog: (\d+) passed, (\d+) failed'),
    'texquality': (HUB, ['-porttest-texquality', '-porttest-keep-recomp'], 90, 240, r'\[PortTest\] texquality: (\d+) passed, (\d+) failed'),
    # game build v200609 (the Meatmas update): its new and changed parts (port/unity_test_kit/Assets/PortTest/Game, NewBuildKit.cs)
    'spas': (HUB, ['-porttest-spas'], 120, 300, r'\[PortTest\] spas: (\d+) passed, (\d+) failed'),
    'newguns': (HUB, ['-porttest-newguns'], 420, 720, r'\[PortTest\] newguns: (\d+) passed, (\d+) failed'),
    'fcgrewrite': (HUB, ['-porttest-fcgrewrite'], 180, 400, r'\[PortTest\] fcgrewrite: (\d+) passed, (\d+) failed'),
    'carrierholdopen': (HUB, ['-porttest-carrierholdopen'], 120, 300, r'\[PortTest\] carrierholdopen: (\d+) passed, (\d+) failed'),
    'knuckles': (HUB, ['-porttest-knuckles'], 90, 240, r'\[PortTest\] knuckles: (\d+) passed, (\d+) failed'),
    'gloves': (HUB, ['-porttest-gloves'], 90, 240, r'\[PortTest\] gloves: (\d+) passed, (\d+) failed'),
    'meatmas': (HUB, ['-porttest-meatmas'], 90, 240, r'\[PortTest\] meatmas: (\d+) passed, (\d+) failed'),
    'adapters': (HUB, ['-porttest-adapters'], 120, 300, r'\[PortTest\] adapters: (\d+) passed, (\d+) failed'),
    'saveformat': (HUB, ['-porttest-saveformat'], 90, 240, r'\[PortTest\] saveformat: (\d+) passed, (\d+) failed'),
    'newitems': (HUB, ['-porttest-newitems'], 90, 240, r'\[PortTest\] newitems: (\d+) passed, (\d+) failed'),
    # on request only: the SPAS-12's feeding measured in semi-automatic (long at the default sizes; the plan, rates, and
    # sizes are set with --player-arg pairs, -porttest-spasfeed-plan sweep,jitter,table and the others in SpasFeedProbe.cs;
    # -porttest-spasfeed-crossing off|on|both turns repair #586 off or on for each case, both runs each case twice)
    'spasfeed': (HUB, ['-porttest-spasfeed'], 9000, 9600, r'\[PortTest\] spasfeed: (\d+) passed, (\d+) failed'),
    # the sweep's repairs 600 to 610 (SweepRepairsProbe.cs): the Hub checks, then a transition to the certification range
    'sweeprepairs': (HUB, ['-porttest-sweeprepairs'], 300, 540, r'\[PortTest\] sweeprepairs: (\d+) passed, (\d+) failed'),
    # on request only: repair 601 in a Facility run started by FacilityAutopilot
    'sweeprepairsfacility': (HUB, ['-porttest-facility', '-porttest-sweeprepairs', '-porttest-sweeprepairs-facility'], 600, 900,
                             r'\[PortTest\] sweeprepairs: (\d+) passed, (\d+) failed'),
    'facilitychanges': (HUB, ['-porttest-facility', '-porttest-facilitychanges'], 600, 900, r'\[PortTest\] facilitychanges: (\d+) passed, (\d+) failed'),
    # on request only: the Hub's save and restore end to end (SaveRoundTripProbe.cs, port/REPAIRS.md #160-#165)
    'save': (HUB, ['-porttest-save'], 120, 300, r'\[PortTest\] save: (\d+) passed, (\d+) failed'),
    # on request only (--only texmem): four starts, see run_texmem_probe
    'texmem': (HUB, ['-porttest-texmem'], 240, 420, r'\[PortTest\] texmem: (\d+) passed, (\d+) failed'),
}
# the probes of a new build take their subjects from the new build's item list (recomp/dev/new_content.py writes it,
# default recomp/player/new_items.json; --new-items overrides): -porttest-new-items <file> is added for them
NEW_ITEMS = os.path.join(HERE, 'new_items.json')
NEW_ITEM_PROBES = {'newguns', 'knuckles', 'gloves', 'adapters', 'newitems'}
# a probe's recomp_settings.json, written into its save folder before it starts (the game reads it at boot)
SEED_SETTINGS = {'texquality': {'version': 1, 'textureQuality': 1}}
TEXMEM_LEVELS = ('full', 'half', 'quarter', 'eighth')
# two-run probes: the second run's save folder begins as a copy of what the first left in the report (never the first
# run's own folder), and the first run's output there is cleared before it starts
SEED_FROM = {'h3modload': os.path.join('h3modsaves', 'userdata')}
FIRST_OUT = {'h3modsave': 'h3modsaves'}
ON_REQUEST = {'mods', 'patrol', 'h3mods', 'texmem', 'h3modsave', 'h3modload',
              'langdanishbefore', 'langdanish', 'langturkish', 'langfrench', 'scopedof', 'scopedofbefore',
              'muzzlelightfacility', 'muzzlepicture', 'muzzlepicturefacility', 'save', 'spasfeed',
              'sweeprepairsfacility'}   # never in the default list nor in probes_for(): mods needs files staged for it;
                                  # texmem starts the game four times and runs a Facility level each time (about 10 minutes);
                                  # patrol takes 7 minutes and depends on the AI's own timing (run it for releases)
                                  # h3mods needs compiled Quest mods staged in the folder's Content (h3mod.py stage)
                                  # h3modsave / h3modload: two runs on two folders (with the mods, then without)
# A run ends as soon as its result is in the log, not when its time is up (--full-time: as before). For a probe with
# a summary line that is the line; for the two without one it is this line, then a while longer to see it holds.
DONE = {
    'boot': (r"\[PortTest\] boot: scene '.*' active", 20),
}
GRACE = 3      # seconds between the result line and ending the player (what follows the line is still logged)
# Side by side (--jobs): the game opens its content files for itself alone while it reads their tables at the start,
# so two players starting in the same moment fail with "Sharing violation". One start at a time: the next player
# begins when this line of the one before is in its log (or after START_WAIT seconds).
STARTED = r'\[Content\] (Finished registering assets from modules|System failed to initialize)'
START_WAIT = 90
import threading
START_LOCK = threading.Lock()


def probes_for(changed):
    """The probes worth running for a set of changed files (repo paths, forward slashes): what only the window,
    the documents, the release tools or their tests can reach needs one start of the game (boot); anything that
    goes into the game or its conversion needs them all. A release always runs them all."""
    outside = ('recomp/release/', 'recomp/docs/', 'recomp/tests/', 'recomp/export/', 'recomp/headset.py', 'private/',
               'README', 'docs/', '.github/')
    changed = [c.replace('\\', '/') for c in changed]
    if changed and all(c.startswith(outside) for c in changed):
        return ['boot']
    return [n for n in PROBES if n not in ON_REQUEST]
EXC = re.compile(r'^[A-Za-z.]+Exception\b|^[A-Za-z.]+Exception:')


def test_copy(folder, cfg, suffix='_selftest'):
    """<folder>_selftest: hard links of the player files (copies if the volume refuses), a real copy of
    globalgamemanagers with the product name changed (same length) so saves go to a folder of their own"""
    dst = os.path.normpath(folder) + suffix
    exe = cfg['exe']; product = exe[:-4]; data = product + '_Data'
    for dp, dns, fns in os.walk(folder):
        rel = os.path.relpath(dp, folder)
        if rel.split(os.sep)[0] in ('Content', 'logs'): continue
        os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for f in fns:
            s, d = os.path.join(dp, f), os.path.join(dst, rel, f)
            if os.path.exists(d): os.remove(d)
            if f == 'globalgamemanagers' and os.path.basename(dp) == data:
                shutil.copy2(s, d); continue
            try: os.link(s, d)
            except OSError: shutil.copy2(s, d)
    ggm = os.path.join(dst, data, 'globalgamemanagers')
    raw = bytearray(open(ggm, 'rb').read())
    old = product.encode('utf-8')
    new = (product[:max(1, len(product) - 4)] + 'ZTST')[:len(product)].encode('utf-8')
    pat = struct.pack('<I', len(old)) + old
    hits = [m.start() for m in re.finditer(re.escape(pat), bytes(raw))]
    if not hits: sys.exit(f'{ggm}: product name {product!r} not found')
    # PlayerSettings stores companyName before productName: with company == product the second hit is the product
    i = hits[1] if len(hits) >= 2 else hits[0]
    raw[i + 4:i + 4 + len(new)] = new
    open(ggm, 'wb').write(bytes(raw))
    return dst, new.decode()


def fmod_key(cfg):
    try:
        sys.path.insert(0, cfg['kit_tools'])
        import fmod_key as fk
        return fk.read_key(cfg['apk'], cfg['container']).encode('latin1').decode('utf-8')
    except Exception as e:
        print('FMOD key not available (silent run):', e.__class__.__name__)
        return None


TIME_SCALE_ENV = 'RETUBED_SELFTEST_TIME_SCALE'


def time_scale(env):
    """RETUBED_SELFTEST_TIME_SCALE from env: a number from 1 to 100 (clamped); 1 when absent or not a number"""
    try:
        x = float(env.get(TIME_SCALE_ENV, '') or 1)
    except ValueError:
        return 1.0
    return 1.0 if x != x else min(100.0, max(1.0, x))


def scaled(extra, seconds, timeout, scale):
    """(extra flags, seconds, timeout) for a time scale: both times multiplied, and -porttest-time-scale for the player"""
    if scale <= 1.0:
        return list(extra), seconds, timeout
    return list(extra) + ['-porttest-time-scale', f'{scale:g}'], int(round(seconds * scale)), int(round(timeout * scale))


def run_probe(name, exe, content, report, env, full_time=False, own_saves=True, seed=None):
    scene, extra, seconds, timeout, rx = PROBES[name]
    scale = time_scale(env)
    extra, seconds, timeout = scaled(extra, seconds, timeout, scale)
    if scale > 1.0:
        print(f'[{name}] time scale {scale:g} ({TIME_SCALE_ENV}): {seconds} s, limit {timeout} s', flush=True)
    log = os.path.join(report, f'boot_selftest_{name}.log')
    if os.path.exists(log): os.remove(log)
    cmd = [exe, '-force-vulkan', '-porttest-boot', '-footlong-content', content, '-porttest-content', report,
           '-porttest-auto', str(seconds), '-logFile', log, '-screen-fullscreen', '0', '-screen-width', '960',
           '-screen-height', '540', '-porttest-gap-continue'] + (['-porttest-scene-ref', scene] if scene else []) + extra
    # add-on modules in the content folder (the pre-order pack, converted Quest modules): launcher.py's own rule
    from launcher import content_modules
    addons = content_modules(content)
    if addons and '-footlong-modules' not in cmd: cmd += ['-footlong-modules', ','.join(addons)]
    cmd = [os.path.join(report, f'pictures_{name}') if x == PICTURES else x for x in cmd]
    if '-recomp-debug' in extra:                     # Play (Debug)'s log: where the launcher's debug start puts it
        cmd += ['-recomp-debug-log', os.path.join(report, f'debug_selftest_{name}.log')]
    if own_saves:
        # a save folder of its own (port/REPAIRS.md #550): no probe sees another's saves, so they can run side by side
        mine = os.path.join(report, 'userdata', name)
        shutil.rmtree(mine, ignore_errors=True)
        if name in FIRST_OUT:
            shutil.rmtree(os.path.join(report, FIRST_OUT[name]), ignore_errors=True)
        if name in SEED_FROM:
            # the second run of a two-run probe: a copy of the first run's copy (the probe reports it when there is none)
            first = os.path.join(report, SEED_FROM[name])
            if os.path.isdir(first):
                shutil.copytree(first, mine)
            else:
                print(f'[{name}] no {first}: run the first half with the same --report first', flush=True)
        elif seed and os.path.isdir(os.path.join(seed, 'SaveData')):
            # it starts from the saves the test product has (a played profile: some probes need one), as a copy
            shutil.copytree(os.path.join(seed, 'SaveData'), os.path.join(mine, 'SaveData'))
        cmd += ['-recomp-userdata', mine]
    seeded = None
    base = name.split('-')[0]
    if base in SEED_SETTINGS:
        folder = mine if own_saves else os.path.join(env.get('RECOMPLAUNCHER_DATA', ''), 'userdata')
        if own_saves or env.get('RECOMPLAUNCHER_DATA'):
            os.makedirs(folder, exist_ok=True)
            seeded = os.path.join(folder, 'recomp_settings.json')
            with open(seeded, 'w', encoding='utf-8') as f:
                json.dump(SEED_SETTINGS[base], f)
    t0 = time.time()
    done_rx, hold = (rx, GRACE) if rx else DONE.get(name, (None, 0))
    START_LOCK.acquire()
    starting = True
    t0 = time.time()                                 # its own time starts when it does, not while it waited its turn
    proc = subprocess.Popen(cmd, env=env)
    rc, seen, ended = None, None, False

    def started():
        try:
            with open(log, encoding='utf-8', errors='replace') as f:
                return bool(re.search(STARTED, f.read()))
        except OSError:
            return False
    while True:
        if starting and (proc.poll() is not None or time.time() - t0 > START_WAIT or started()):
            starting = False
            START_LOCK.release()
        try:
            rc = proc.wait(timeout=0.5)
            break
        except subprocess.TimeoutExpired:
            pass
        now = time.time()
        if now - t0 > timeout:
            proc.kill(); proc.wait(); rc = 'TIMEOUT'
            break
        if full_time or not done_rx:
            continue
        if seen is None:
            try:
                with open(log, encoding='utf-8', errors='replace') as f:
                    if re.search(done_rx, f.read()): seen = now
            except OSError:
                pass
        elif now - seen >= hold:
            proc.kill(); proc.wait(); rc, ended = 0, True      # the result is in: the rest of its time adds nothing
            break
    if starting: START_LOCK.release()
    if seeded and not own_saves:
        try: os.remove(seeded)              # a shared save folder: the next probe starts without it
        except OSError: pass
    txt = open(log, encoding='utf-8', errors='replace').read() if os.path.exists(log) else ''
    crash = 'Crash!!!' in txt
    exc = sum(1 for l in txt.splitlines() if EXC.match(l.strip()))
    scene_ok = bool(re.search(r"\[PortTest\] boot: scene '.*' active", txt))
    m = re.findall(rx, txt) if rx else []
    if rx:
        a_, b_ = (int(x) for x in m[-1]) if m else (0, -1)
        ok = bool(m) and (a_ == b_ if name == 'lodrender' else b_ == 0)
        result = (f'{a_}/{b_} PASS' if name == 'lodrender' else f'{a_} passed, {b_} failed') if m else 'no summary line'
    else:
        ok, result = scene_ok, 'scene active' if scene_ok else 'no scene became active'
    ok = ok and not crash and rc != 'TIMEOUT'
    return dict(probe=name, ok=ok, result=result, rc=rc, crash=crash, exceptions=exc, seconds=round(time.time() - t0),
                log=log)


PLUGIN_NAME = 'RETUBED ModTest'          # recomp/player/modtest/ModTest.cs's [BepInPlugin] name


def stage_mods(mods, plugin, report):
    """the BepInEx folder the mods probe starts with, <report>/mods/BepInEx: BepInEx's core from --mods (RETUBED's
    <data>/mods, or the BepInEx zip unpacked), the test plugin in plugins, no log of an earlier run. Returns (that
    folder, the winhttp.dll of --mods). Nothing in --mods is changed."""
    core = next((d for d in (os.path.join(mods, 'BepInEx', 'core'), os.path.join(mods, 'core'))
                 if os.path.isfile(os.path.join(d, 'BepInEx.Preloader.dll'))), None)
    proxy = next((p for p in (os.path.join(mods, 'doorstop', 'winhttp.dll'), os.path.join(mods, 'winhttp.dll'))
                  if os.path.isfile(p)), None)
    if not core or not proxy:
        sys.exit(f'--mods {mods}: no BepInEx core (BepInEx\\core\\BepInEx.Preloader.dll) or winhttp.dll in it')
    root = os.path.join(report, 'mods', 'BepInEx')
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(core, os.path.join(root, 'core'))
    os.makedirs(os.path.join(root, 'plugins'))
    shutil.copy2(plugin, os.path.join(root, 'plugins', os.path.basename(plugin)))
    return root, proxy


def run_mods_probe(exe, content, report, env, mods, plugin, **kw):
    """BepInEx in the game as RETUBED starts it with mods on: winhttp.dll beside the game program (of a test copy of its
    own), the BepInEx folder outside the game folder, the two doorstop arguments, and no console window. Passes when the probe's
    summary line says 0 failed in the game's log and in BepInEx's own LogOutput.log, which also shows the plugin loaded."""
    root, proxy = stage_mods(mods, plugin, report)
    beside = os.path.join(os.path.dirname(exe), 'winhttp.dll')
    if os.path.exists(beside):
        os.remove(beside)                # a hard link into the game folder: never written through
    shutil.copyfile(proxy, beside)
    plain = PROBES['mods']
    target = os.path.join(root, 'core', 'BepInEx.Preloader.dll')
    # --enable-console false: BepInEx's own override of [Logging.Console] Enabled, so the probe opens no console window
    PROBES['mods'] = (plain[0], list(plain[1]) + ['--doorstop-enabled', 'true', '--doorstop-target-assembly', target,
                                                  '--enable-console', 'false']) + plain[2:]
    try:
        r = run_probe('mods', exe, content, report, env, **kw)
    finally:
        PROBES['mods'] = plain
        try:
            os.remove(beside)
        except OSError:
            pass
    bep_log = os.path.join(root, 'LogOutput.log')
    txt = ''
    if os.path.isfile(bep_log):
        with open(bep_log, encoding='utf-8', errors='replace') as f:
            txt = f.read()
    loaded = f'Loading [{PLUGIN_NAME} ' in txt
    m = re.findall(plain[4], txt)
    passed = bool(m) and m[-1][1] == '0'
    r['ok'] = r['ok'] and loaded and passed
    r['result'] += ('; LogOutput.log: ' + ('no such file' if not txt else ('plugin loaded' if loaded else 'plugin NOT loaded')
                                           + (f', {m[-1][0]} passed, {m[-1][1]} failed' if m else ', no summary')))
    r['bepinex_log'] = bep_log
    return r


TEXMEM_RESULT = re.compile(r'\[PortTest\] texmem: RESULT (\d) (\S+) hub (-?\d+) facility (-?\d+) textures (-?\d+)')


def run_texmem_probe(exe, content, report, env, **kw):
    """Texture Quality's graphics memory: one start per value (-pcvr-texture-quality), each its own log
    (boot_selftest_texmem-<value>.log); the Hub and a Facility level's dedicated memory per value, as a table, and what
    each step frees against Full Res. Passes when every start took both readings."""
    plain = PROBES['texmem']
    rows, runs = [], []
    try:
        for level in TEXMEM_LEVELS:
            name = f'texmem-{level}'
            PROBES[name] = (plain[0], list(plain[1]) + ['-pcvr-texture-quality', level]) + tuple(plain[2:])
            try:
                r = run_probe(name, exe, content, report, env, **kw)
            finally:
                PROBES.pop(name, None)
            runs.append(r)
            txt = open(r['log'], encoding='utf-8', errors='replace').read() if os.path.exists(r['log']) else ''
            m = TEXMEM_RESULT.findall(txt)
            rows.append((level, int(m[-1][2]), int(m[-1][3])) if m else (level, -1, -1))
            print(f'[texmem] {level}: {r["result"]}', flush=True)
    finally:
        PROBES['texmem'] = plain
    full = rows[0] if rows and rows[0][1] > 0 else None
    lines = ['Texture Quality   Hub MB   Facility MB   freed in Hub   freed in Facility']
    for level, hub, fac in rows:
        fh = str(full[1] - hub) if full and hub > 0 else '-'
        ff = str(full[2] - fac) if full and full[2] > 0 and fac > 0 else '-'
        lines.append(f'{level:16s} {hub:7d}   {fac:11d}   {fh:>12s}   {ff:>17s}')
    table = '\n'.join(lines)
    print(table, flush=True)
    with open(os.path.join(report, 'texmem.txt'), 'w', encoding='utf-8') as f:
        f.write(table + '\n')
    ok = all(r['ok'] for r in runs) and len(runs) == len(TEXMEM_LEVELS)
    return dict(probe='texmem', ok=ok, result=f'{sum(1 for r in runs if r["ok"])} of {len(TEXMEM_LEVELS)} starts measured',
                rc=[r['rc'] for r in runs], crash=any(r['crash'] for r in runs), exceptions=sum(r['exceptions'] for r in runs),
                seconds=sum(r['seconds'] for r in runs), log=[r['log'] for r in runs])


def userdata_check(data, product, since):
    """--launcher-data: the game wrote into <data>/userdata, and nothing under LocalLow/<company>/<product> (the test
    product's own folder) was made or changed during the run"""
    userdata = os.path.join(data, 'userdata')
    wrote = sorted(n for n in os.listdir(userdata)) if os.path.isdir(userdata) else []
    locallow = os.path.join(os.environ.get('USERPROFILE', os.path.expanduser('~')), 'AppData', 'LocalLow')
    touched = []
    for d in (os.path.join(locallow, c, product) for c in (os.listdir(locallow) if os.path.isdir(locallow) else [])):
        if not os.path.isdir(d):
            continue
        for dp, dns, fns in os.walk(d):
            for x in [dp] + [os.path.join(dp, f) for f in fns]:
                try:
                    if os.path.getmtime(x) >= since - 1:
                        touched.append(x)
                except OSError:
                    pass
    ok = 'SaveData' in wrote and not touched
    result = (f'userdata has {", ".join(wrote) or "nothing"}; LocalLow/*/{product}: '
              + (f'{len(touched)} path(s) written, e.g. {touched[0]}' if touched else 'untouched'))
    return dict(probe='userdata', ok=ok, result=result, rc=0, crash=False, exceptions=0, seconds=0, log='')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('folder'); ap.add_argument('--only', default=''); ap.add_argument('--report')
    ap.add_argument('--list', action='store_true', help='print the probes and exit (starts nothing)')
    ap.add_argument('--jobs', type=int, default=1, help='probes run side by side (each has its own save folder)')
    ap.add_argument('--full-time', action='store_true', help='let every probe run its whole time, as before')
    ap.add_argument('--changed', metavar='FILE', action='append', default=[],
                    help='a changed file (repeat): run only the probes such changes can affect (see probes_for)')
    ap.add_argument('--seed-saves', metavar='DIR', help='the folder (holding SaveData) each probe\'s saves begin as a copy of '
                                                        '(default: the test product\'s folder in LocalLow)')
    ap.add_argument('--player-arg', action='append', default=[], help='one more argument for the player (repeat)')
    ap.add_argument('--new-items', metavar='FILE', default=NEW_ITEMS,
                    help='the new build\'s item list for newguns, knuckles, gloves, adapters, newitems (recomp/dev/new_content.py)')
    ap.add_argument('--launcher-data', metavar='DIR',
                    help='run as RecompLauncher does (RECOMPLAUNCHER_DATA=DIR): the saves go to DIR/userdata, and the '
                         'test product\'s LocalLow folder must stay untouched (port/REPAIRS.md #550)')
    ap.add_argument('--mods', metavar='DIR', help='the mods probe: a folder with BepInEx\\core and winhttp.dll (RETUBED\'s '
                                                  '<data>\\mods, or the BepInEx zip unpacked); only read')
    ap.add_argument('--mod-plugin', metavar='DLL', help='the mods probe: ModTest.dll (build_modtest.py)')
    a = ap.parse_args()
    if a.list:
        for k, v in PROBES.items(): print(f'{k:10s} scene={v[0] or "(opening)"} flags={" ".join(v[1]) or "-"} {v[2]} s')
        return
    folder = os.path.abspath(a.folder)
    cfg_path = os.path.join(folder, 'recomp_player.json')
    if not os.path.exists(cfg_path): sys.exit(f'{folder}: no recomp_player.json (not an assemble.py output)')
    cfg = json.load(open(cfg_path, encoding='utf-8'))
    names = [n for n in a.only.split(',') if n] or (probes_for(a.changed) if a.changed else
                                                    [n for n in PROBES if n not in ON_REQUEST])
    bad = [n for n in names if n not in PROBES]
    if bad: sys.exit(f'unknown probe(s) {bad}; known: {", ".join(PROBES)}')
    if a.launcher_data and any(n in SEED_FROM or n in FIRST_OUT for n in names):
        sys.exit('h3modsave and h3modload write saves: they run only with save folders of their own (leave out --launcher-data)')
    if 'mods' in names and not (a.mods and a.mod_plugin and os.path.isfile(a.mod_plugin)):
        sys.exit('the mods probe needs --mods <folder with BepInEx\\core and winhttp.dll> and --mod-plugin <ModTest.dll> '
                 '(build_modtest.py makes it)')
    content = os.path.normpath(os.path.join(folder, cfg['content']))
    test_dir, test_product = test_copy(folder, cfg)
    if os.path.isfile(os.path.join(test_dir, 'winhttp.dll')):
        os.remove(os.path.join(test_dir, 'winhttp.dll'))       # the probes run the game as built, without mods
    # the mods probe: a test copy of its own, so winhttp.dll beside its game program meets no other probe
    mods_exe = os.path.join(test_copy(folder, cfg, '_selftest_mods')[0], cfg['exe']) if 'mods' in names else None
    report = os.path.abspath(a.report or os.path.join(test_dir, 'report')); os.makedirs(report, exist_ok=True)
    env = dict(os.environ); env.update(cfg.get('env', {}))
    # a self-test never writes into a RecompLauncher folder by accident (#550: the game follows RECOMPLAUNCHER_DATA)
    env.pop('RECOMPLAUNCHER_DATA', None)
    if a.launcher_data:
        env['RECOMPLAUNCHER_DATA'] = os.path.abspath(a.launcher_data)
        os.makedirs(env['RECOMPLAUNCHER_DATA'], exist_ok=True)
    env['XR_RUNTIME_JSON'] = os.path.join(report, 'no_openxr_runtime_for_automated_runs.json')   # missing file: no headset
    k = fmod_key(cfg)
    if k: env['PORTTEST_FMOD_KEY'] = k
    exe = os.path.join(test_dir, cfg['exe'])
    print(f'self-test of {folder}\n  test copy {test_dir} (product {test_product}: saves in LocalLow/<company>/{test_product})\n'
          f'  content {content}\n  report {report}')
    results = []
    t_start = time.time()
    # the saves each probe starts from: the test product's own folder (what the probes wrote there over time)
    locallow = os.path.join(os.environ.get('USERPROFILE', os.path.expanduser('~')), 'AppData', 'LocalLow')
    seed = a.seed_saves or next((d for d in (os.path.join(locallow, c, test_product) for c in
                                             (os.listdir(locallow) if os.path.isdir(locallow) else []))
                                 if os.path.isdir(os.path.join(d, 'SaveData'))), None)
    print(f'  saves: each probe has its own folder under {os.path.join(report, "userdata")}'
          + (f', begun as a copy of {seed}' if seed else ', begun empty'))
    for extra in a.player_arg:
        for n in names: PROBES[n] = (PROBES[n][0], list(PROBES[n][1]) + [extra]) + tuple(PROBES[n][2:])
    wanted_list = [n for n in names if n in NEW_ITEM_PROBES]
    if wanted_list:
        if not os.path.isfile(a.new_items):
            print(f'  no new-items list at {a.new_items}: {", ".join(wanted_list)} will fail (make it with recomp/dev/new_content.py)')
        for n in wanted_list:
            PROBES[n] = (PROBES[n][0], list(PROBES[n][1]) + ['-porttest-new-items', os.path.abspath(a.new_items)]) + tuple(PROBES[n][2:])

    def one(n):
        print(f'[{n}] running ...', flush=True)
        if n == 'mods':
            r = run_mods_probe(mods_exe, content, report, env, os.path.abspath(a.mods), os.path.abspath(a.mod_plugin),
                               full_time=a.full_time, own_saves=not a.launcher_data, seed=seed)
        elif n == 'texmem':
            r = run_texmem_probe(exe, content, report, env, full_time=a.full_time, own_saves=not a.launcher_data, seed=seed)
        else:
            r = run_probe(n, exe, content, report, env, full_time=a.full_time, own_saves=not a.launcher_data, seed=seed)
        print(f'[{n}] {"PASS" if r["ok"] else "FAIL"}: {r["result"]}; rc={r["rc"]} crash={r["crash"]} '
              f'exceptions={r["exceptions"]} {r["seconds"]} s', flush=True)
        return r
    if a.jobs > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(a.jobs) as pool:
            results = list(pool.map(one, names))
    else:
        results = [one(n) for n in names]
    print(f'{len(names)} probes in {time.time() - t_start:.0f} s' + (f' ({a.jobs} at a time)' if a.jobs > 1 else ''))
    if a.launcher_data:
        r = userdata_check(env['RECOMPLAUNCHER_DATA'], test_product, t_start); results.append(r)
        print(f'[userdata] {"PASS" if r["ok"] else "FAIL"}: {r["result"]}')
    json.dump(results, open(os.path.join(report, 'selftest_summary.json'), 'w'), indent=1)
    print('\nRETUBED self-test summary')
    for r in results:
        print(f'  {r["probe"]:10s} {"PASS" if r["ok"] else "FAIL"}  {r["result"]:28s} exceptions {r["exceptions"]:3d}  {r["seconds"]:4d} s')
    failed = [r['probe'] for r in results if not r['ok']]
    print('ALL PASS' if not failed else f'FAILED: {", ".join(failed)}')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
