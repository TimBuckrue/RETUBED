"""AOT Burst compilation helper (bcl.exe from com.unity.burst) for RETUBED.

Compiles all [BurstCompile] entry points across the player's package assemblies and RETUBED's
recovered game assemblies into a unified native `lib_burst_generated.dll` so ballistics, AI, and
occlusion Burst jobs execute natively instead of falling back to Mono JIT.
"""
import ctypes
import importlib.util
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RECOMP_DIR = os.path.normpath(os.path.join(HERE, '..'))
PE_META_PATH = os.path.join(RECOMP_DIR, 'player', 'pe_meta.py')


def _load_pe_meta():
    spec = importlib.util.spec_from_file_location('retubed_pe_meta', PE_META_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def find_bcl(explicit=None, unity_packages=None, empty_player=None):
    """Locate bcl.exe from an explicit path, --unity-packages, or <empty-player>_buildtools."""
    candidates = []
    if explicit:
        ap = os.path.abspath(explicit)
        if os.path.isfile(ap):
            return ap
        candidates.extend([
            os.path.join(ap, 'bcl.exe'),
            os.path.join(ap, '.Runtime', 'bcl.exe'),
        ])
    if empty_player:
        bt = os.path.abspath(empty_player).rstrip('\\/') + '_buildtools'
        candidates.extend([
            os.path.join(bt, 'burst', 'bcl.exe'),
            os.path.join(bt, 'bcl.exe'),
        ])
    if unity_packages:
        pk = os.path.abspath(unity_packages)
        burst_dir = os.path.join(pk, 'com.unity.burst')
        candidates.extend([
            os.path.join(burst_dir, '.Runtime', 'bcl.exe'),
            os.path.join(burst_dir, 'bcl.exe'),
        ])
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    for base in (explicit, unity_packages):
        if base and os.path.isdir(base):
            for dp, _, fns in os.walk(base):
                if 'bcl.exe' in fns:
                    return os.path.join(dp, 'bcl.exe')
    return None


def find_burst_codegen(unity_packages=None, ilpp_codegen=None, empty_player=None):
    """Locate Unity.Burst.CodeGen.dll."""
    candidates = []
    if ilpp_codegen:
        candidates.append(os.path.join(os.path.abspath(ilpp_codegen), 'Unity.Burst.CodeGen.dll'))
    if empty_player:
        bt = os.path.abspath(empty_player).rstrip('\\/') + '_buildtools'
        candidates.append(os.path.join(bt, 'ilpp-codegen', 'Unity.Burst.CodeGen.dll'))
    if unity_packages:
        candidates.append(os.path.join(os.path.abspath(unity_packages), 'com.unity.burst', 'Unity.Burst.CodeGen', 'Unity.Burst.CodeGen.dll'))
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def find_root_assemblies(dll_dirs):
    """Return paths to assemblies across dll_dirs that reference Unity.Burst (or contain Burst attributes)."""
    pe_meta = _load_pe_meta()
    by_name = {}
    for d in dll_dirs:
        if not d or not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if fn.lower().endswith('.dll'):
                by_name[fn] = os.path.join(d, fn)
    roots = []
    for fn in sorted(by_name):
        p = by_name[fn]
        if fn == 'Unity.Burst.dll':
            roots.append(p)
            continue
        try:
            asm = pe_meta.Assembly.load(p)
        except Exception:
            continue
        refs = {r for r, _ in asm.references}
        if 'Unity.Burst' in refs:
            roots.append(p)
    return roots


def _rsp_opt(flag, value):
    """Format a Burst response-file option, quoting values that contain whitespace."""
    if ' ' in value or '\t' in value:
        return f'{flag}="{value}"'
    return f'{flag}={value}'


def detect_host_target():
    """Return the best single Windows x64 Burst target supported by the current CPU."""
    if sys.platform == 'win32':
        try:
            k32 = ctypes.windll.kernel32
            if k32.IsProcessorFeaturePresent(40):  # PF_AVX2_INSTRUCTIONS_AVAILABLE
                return 'AVX2'
            if k32.IsProcessorFeaturePresent(38):  # PF_SSE4_2_INSTRUCTIONS_AVAILABLE
                return 'X64_SSE4'
        except (AttributeError, OSError):
            pass
    return 'X64_SSE2'


def resolve_targets(raw):
    """Resolve Burst CPU targets ('auto' picks the host CPU's best single target)."""
    if raw is None:
        return (detect_host_target(),)
    if isinstance(raw, str):
        items = [t.strip() for t in raw.split(',') if t.strip()]
    else:
        items = [str(t).strip() for t in raw if str(t).strip()]
    if not items or (len(items) == 1 and items[0].lower() == 'auto'):
        return (detect_host_target(),)
    return tuple(items)


def copy_burst_windows_x64(src_dir, dst_dir):
    """Copy only the Windows x64 Burst AOT runtime and CodeGen sources needed for player builds."""
    src_dir = os.path.abspath(src_dir)
    dst_dir = os.path.abspath(dst_dir)
    copied = 0
    cg_src = os.path.join(src_dir, 'Unity.Burst.CodeGen')
    if os.path.isdir(cg_src):
        for dp, _, fns in os.walk(cg_src):
            for fn in fns:
                rel = os.path.relpath(os.path.join(dp, fn), src_dir)
                q = os.path.join(dst_dir, rel)
                os.makedirs(os.path.dirname(q), exist_ok=True)
                shutil.copy2(os.path.join(dp, fn), q)
                copied += 1
    for fn in ('package.json', 'LICENSE.md', 'Third Party Notices.md', '.recomp_pin.json'):
        s = os.path.join(src_dir, fn)
        if os.path.isfile(s):
            q = os.path.join(dst_dir, fn)
            os.makedirs(os.path.dirname(q), exist_ok=True)
            shutil.copy2(s, q)
            copied += 1
    rt_src = os.path.join(src_dir, '.Runtime')
    rt_dst = os.path.join(dst_dir, '.Runtime')
    if os.path.isdir(rt_src):
        os.makedirs(rt_dst, exist_ok=True)
        for fn in sorted(os.listdir(rt_src)):
            s = os.path.join(rt_src, fn)
            if not os.path.isfile(s):
                continue
            low = fn.lower()
            if low.endswith(('.so', '.dylib')):
                continue
            if any(tok in low for tok in ('arm64', '-hostosx', '-hostlinux', 'burst-llvm-b4b9', 'burst-llvm-43ff', 'libburst-')):
                continue
            shutil.copy2(s, os.path.join(rt_dst, fn))
            copied += 1
        rtl = os.path.join(rt_src, 'libs', 'burstRTL_w64.lib')
        if os.path.isfile(rtl):
            os.makedirs(os.path.join(rt_dst, 'libs'), exist_ok=True)
            shutil.copy2(rtl, os.path.join(rt_dst, 'libs', 'burstRTL_w64.lib'))
            copied += 1
    return copied


def build_response_file(
    root_assemblies,
    assembly_folders,
    output_base,
    cache_dir,
    targets=('X64_SSE2',),
    backend='burst-llvm-19',
    safety_checks='Off',
):
    """Build lines for a bcl.exe response file targeting Windows x64."""
    lines = [
        '--platform=Windows',
        f'--backend={backend}',
        '--float-precision=Standard',
        f'--global-safety-checks-setting={safety_checks}',
        '--target-framework=NetFramework',
        '--disable-warnings=BC1370',
        _rsp_opt('--output', output_base),
    ]
    clean_targets = [t.strip() for t in targets if t.strip()]
    for t in clean_targets:
        lines.append(f'--target={t}')
    for folder in assembly_folders:
        if folder:
            lines.append(_rsp_opt('--assembly-folder', os.path.abspath(folder)))
    for root in root_assemblies:
        lines.append(_rsp_opt('--root-assembly', os.path.abspath(root)))
    return '\n'.join(lines) + '\n'


def stage_managed_set(base_managed, override_dirs, dest_managed):
    """Assemble a clean unified Managed directory (game + vendor DLLs overriding base player DLLs)."""
    if os.path.isdir(dest_managed):
        shutil.rmtree(dest_managed)
    os.makedirs(dest_managed, exist_ok=True)
    for d in [base_managed] + list(override_dirs):
        if not d or not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if fn.lower().endswith(('.dll', '.pdb')):
                shutil.copy2(os.path.join(d, fn), os.path.join(dest_managed, fn))
    return dest_managed


def compile_aot(
    bcl_exe,
    base_managed,
    override_dirs,
    work_dir,
    targets=('X64_SSE2',),
    log=print,
):
    """Run bcl.exe across the merged Managed directory to produce lib_burst_generated.dll."""
    if not bcl_exe or not os.path.isfile(bcl_exe):
        raise SystemExit(f'burst: bcl.exe not found ({bcl_exe})')
    managed = stage_managed_set(base_managed, override_dirs, os.path.join(work_dir, 'managed'))
    out_dir = os.path.join(work_dir, 'out')
    cache_dir = os.path.join(work_dir, 'cache')
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(cache_dir, exist_ok=True)
    roots = find_root_assemblies([managed])
    if not roots:
        raise SystemExit(f'burst: no assemblies referencing Unity.Burst found in {managed}')
    output_base = os.path.join(out_dir, 'lib_burst_generated')
    rsp_path = os.path.join(work_dir, 'burst.rsp')
    rsp_text = build_response_file(roots, [managed], output_base, cache_dir, targets=targets)
    with open(rsp_path, 'w', encoding='utf-8') as f:
        f.write(rsp_text)
    log_path = os.path.join(work_dir, 'burst.log')
    log(f'burst: compiling {len(roots)} Burst-enabled assemblies with {os.path.basename(bcl_exe)} ({",".join(targets)})')
    with open(log_path, 'w', encoding='utf-8') as lf:
        rc = subprocess.run([bcl_exe, '@' + rsp_path], cwd=work_dir, stdout=lf, stderr=subprocess.STDOUT).returncode
    dll_path = os.path.join(out_dir, 'lib_burst_generated.dll')
    if rc != 0 or not os.path.isfile(dll_path):
        tail = ''
        if os.path.isfile(log_path):
            with open(log_path, encoding='utf-8', errors='replace') as lf:
                tail = lf.read()[-1500:]
        raise SystemExit(f'burst: bcl.exe failed (exit {rc}); see {log_path}\n{tail}')
    return dll_path, len(roots)
