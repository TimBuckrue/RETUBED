"""Play the current PC build by hand (headset on, OpenXR runtime running: Quest Link / Air Link, or SteamVR).

    python play.py                 the game's own opening, as on Quest: logo screens, main menu, save slots, then the Hub
    python play.py hub             straight into the Hub (shortcut; skips the main menu and the save selector)
    python play.py range           indoor range sandbox (shortcut)
    python play.py --replay-void   as above, and the next Facility run uses the level and seed of the 2026-12-07 run
    python play.py --stop          stop at the first unrecovered piece of code instead of skipping it (default: skip and list)
    python play.py hub -- <extra player flags>
    python play.py --record [hub|range]   DEVELOPMENT build (unity/PortRun/Builds/PortTest_dev/PortTest.exe): record the
                                   Vulkan pipeline states you meet into port/unity_test_kit_out_full/shader_warmup/
                                   vulkan.graphicsstate (appended; the "Compiling shaders…" warm-up replays it)
    python play.py --perf [hub|range]     extreme performance logging (nothing changes in the headset): DEVELOPMENT build
                                   (PortTest_dev) with -porttest-perf-extreme - every frame's timings, every slow frame in
                                   detail, plus an outside sampler (CPU / GPU / encoder / network / processes / headset
                                   thermals) next to the game. Session folder: port/unity_test_kit_out_full/perf_sessions/
                                   <time>/; at the end it prints the folder and the report command
                                   (port/unity_test_kit/tools/perf_report.py <folder>)
    python play.py --perf --raw [...]     also Unity's own profiler stream in rolling segments (development build; heavier)
    python play.py --perf --release [...] the same logging on the RELEASE build (rules the development build out)

Unity keeps its Vulkan pipeline cache in temporaryCachePath (%TEMP%/DefaultCompany/PortTest), which Windows disk
clean-up empties. The game is started with TMP / TEMP pointing at port/unity_test_kit_out_full/player_tmp instead (child
environment only), so the cache (and the warm-up stamp next to it) survive; the first launch after this change starts
cold once.

Runs until you close the game window (Alt+F4). The log is port/unity_test_kit_out_full/boot_play_<time>.log and a
summary of its errors is printed when the game exits. The FMOD bank key is passed in the child's environment only.
The opening's logo screens need builtin_loadingscene*.unity3d / .json in the content folder
(_analysis/work/bootflow/tools/build_loadingscene_bundle.py --out port/unity_test_kit_out_full); without them the
placeholder text screens are shown and the rest of the opening is the same.
"""
import os, sys, subprocess, time
ROOT = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(ROOT, 'port', 'unity_test_kit', 'tools')
sys.path.insert(0, TOOLS)
# shortcuts for testing; no name = the game's own start (StartupLoadingScreen -> SceneDef_StartScreen)
SCENES = {'hub': 'extref://footlong.base/SceneDef_Hub', 'range': 'extref://footlong.base/Scene/Sandbox_IndoorRange'}

args = sys.argv[1:]
if '-h' in args or '--help' in args or '/?' in args:
    print(__doc__); sys.exit(0)   # never start the game for a help request (an agent did, 2026-12-08)
KNOWN = {'--stop', '--replay-void', '--record', '--perf', '--raw', '--release', '--no-sampler'}
bad = [x for x in (args[:args.index('--')] if '--' in args else args) if x.startswith('-') and x not in KNOWN]
if bad:
    sys.exit('unknown option(s): ' + ' '.join(bad) + '  (player flags go after --)')
own = args[:args.index('--')] if '--' in args else args
perf = '--perf' in own
if ('--raw' in own or '--release' in own) and not perf:
    sys.exit('--raw and --release go with --perf (python play.py --perf --raw | --perf --release)')
if '--raw' in own and '--release' in own:
    sys.exit('--raw needs the development build: use either --raw or --release')
if perf and '--record' in own:
    sys.exit('--perf and --record cannot be combined (the PSO recording changes what is measured)')
extra = []
if '--' in args:
    i = args.index('--'); extra = args[i + 1:]; args = args[:i]
stop = '--stop' in args
# --replay-void: the next Facility run you start generates Upper Reach with the seed of the 2026-12-07 run (missing
# segment at the start, laggy derringer from the supply pod)
if '--replay-void' in args:
    extra += ['-porttest-force-level', 'extref://footlong.base/FLevel_Bunker1_UpperReach', '1963772889']
names = [a for a in args if not a.startswith('--')]
scene = None
if names:
    scene = SCENES.get(names[0])
    if scene is None:
        sys.exit('scene must be one of: ' + ', '.join(SCENES) + ' (or nothing, for the main menu)')
record = '--record' in args
dev_build = record or (perf and '--release' not in args)
exe = os.path.join(ROOT, 'unity', 'PortRun', 'Builds', 'PortTest_dev' if dev_build else 'PortTest', 'PortTest.exe')
content = os.path.join(ROOT, 'port', 'unity_test_kit_out_full')
if not os.path.exists(exe):
    sys.exit('no build at ' + exe + (' (--record / --perf need a development build copied there; --perf --release uses the release build)' if dev_build else ''))
if record:
    extra += ['-porttest-pso-record']
session = None
if perf:
    # wp-perf: the session folder; the game writes frames.bin / slow.jsonl / events.jsonl there, the sampler its files
    session = os.path.join(content, 'perf_sessions', time.strftime('%Y%m%d_%H%M%S'))
    os.makedirs(session, exist_ok=True)
    extra = ['-porttest-perf-extreme', '-porttest-perf-dir', session] + (['-porttest-perf-raw'] if '--raw' in args else []) + extra
tag = 'play_' + time.strftime('%m%d_%H%M%S')
log = os.path.join(content, f'boot_{tag}.log')
env = dict(os.environ)
try:
    from fmod_key import read_key
    env['PORTTEST_FMOD_KEY'] = read_key().encode('latin1').decode('utf-8')
except Exception as e:
    print('FMOD key not available (no sound):', e.__class__.__name__)
# wp-hitch: a temp folder Windows does not clean, for Unity's vulkan_pso_cache.bin (Application.temporaryCachePath)
player_tmp = os.path.join(content, 'player_tmp')
os.makedirs(player_tmp, exist_ok=True)
env['TMP'] = env['TEMP'] = player_tmp
# RETUBED's OpenXR layer for the Vulkan start, by the launchers' rule (Quest Link / Air Link only, RETUBED_XR_LAYER=on|off
# wins), when the build folder has it: recomp/player/xr_layer/build_xr_layer.py --out <tmp> --game <build folder>
import importlib.util
_spec = importlib.util.spec_from_file_location('retubed_launcher', os.path.join(ROOT, 'recomp', 'player', 'launcher.py'))
_launcher = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_launcher)
if _launcher.xr_layer_env(env, content, tag, folder=os.path.join(os.path.dirname(exe), _launcher.XR_LAYER_DIR)):
    print('OpenXR layer for the Vulkan start: on, log', env['RETUBED_XR_LAYER_LOG'])
cmd = [exe, '-force-vulkan', '-porttest-boot', '-porttest-content', content, '-footlong-content', content,
       '-logFile', log]
if scene:
    cmd += ['-porttest-scene-ref', scene]
if not stop:
    cmd.append('-porttest-gap-continue')
if not perf:
    # (--perf records all of this and more per frame; these two would only add log volume to what it measures)
    cmd.append('-porttest-heldperf-watch')   # passive: per-second frame times and what each hand holds; flags slow seconds
    cmd.append('-porttest-loopwatch')        # passive: names the player-loop stage that held the time in each slow frame (65 s stutter hunt)
cmd += extra
print('starting the game' + (f' in {names[0]}' if scene else ' (main menu)') + '; close its window to finish. Log:', log)
if not perf:
    rc = subprocess.run(cmd, env=env).returncode
    print('game exited, code', rc)
    subprocess.run([sys.executable, os.path.join(TOOLS, 'summarize_player_log.py'), log])
    sys.exit(0)

# ---------------------------------------------------------------- --perf: game + outside sampler + session facts
import json, shutil
started = time.strftime('%Y-%m-%d %H:%M:%S')
def session_facts(**more):
    f = {'started': started, 'build': 'development' if dev_build else 'release',
         'exe': os.path.relpath(exe, ROOT), 'scene': names[0] if names else 'main menu', 'raw_profiler': '--raw' in args,
         'switches': [a if not os.path.isabs(a) else '<path>' for a in cmd[1:]],
         'link': 'inferred by perf_report.py from the sampler (busiest adapter, the Streamer\'s sockets, Meta USB devices)'}
    try:
        from perf_sampler import openxr_runtime
        f['openxr_runtime'] = openxr_runtime()
    except Exception as e:
        f['openxr_runtime'] = 'unknown: ' + e.__class__.__name__
    try:
        f['gpu'] = subprocess.run(['nvidia-smi', '--query-gpu=name,driver_version', '--format=csv,noheader'], capture_output=True,
                                  text=True, timeout=10).stdout.strip() or None
    except Exception:
        f['gpu'] = None
    f.update(more)
    with open(os.path.join(session, 'session.json'), 'w', encoding='utf-8') as fh:
        json.dump(f, fh, indent=1)
session_facts()
stop_file = os.path.join(session, 'sampler.stop')
game = subprocess.Popen(cmd, env=env)
sampler = None
try:
    if '--no-sampler' in args: raise RuntimeError('--no-sampler given')
    sampler = subprocess.Popen([sys.executable, os.path.join(TOOLS, 'perf_sampler.py'), '--out', session, '--pid', str(game.pid),
                                '--stop-file', stop_file])
except Exception as e:
    print('outside sampler not started:', e)
try:
    rc = game.wait()
except KeyboardInterrupt:
    rc = game.wait()
print('game exited, code', rc)
open(stop_file, 'w').close()
if sampler:
    try:
        sampler.wait(timeout=60)   # it writes sampler_end.json (VD OpenXR log lines, USB devices) before leaving
    except subprocess.TimeoutExpired:
        sampler.terminate()
try:
    os.remove(stop_file)
except OSError:
    pass
try:
    shutil.copyfile(log, os.path.join(session, 'player.log'))
except OSError as e:
    print('player log not copied:', e)
session_facts(ended=time.strftime('%Y-%m-%d %H:%M:%S'), exit_code=rc)
subprocess.run([sys.executable, os.path.join(TOOLS, 'summarize_player_log.py'), log])
print()
print('perf session folder:', session)
try:
    tool = os.path.relpath(os.path.join(TOOLS, 'perf_report.py'), os.getcwd())
except ValueError:   # another drive
    tool = os.path.join(TOOLS, 'perf_report.py')
print(f'report:  python "{tool}" "{session}"')
