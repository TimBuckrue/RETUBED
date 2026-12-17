"""Build Unity's IL post-processor assemblies (Unity.Entities.CodeGen, Unity.Collections.CodeGen) from their package
source, without the editor: the editor normally compiles them into Library/ScriptAssemblies.

References: the player's Managed folder (UnityEngine modules, Unity.Entities / Collections / Burst / Properties), the
.NET Standard reference set, Mono.Cecil (com.unity.nuget.mono-cecil), Unity.Cecil.Awesome (inside com.unity.entities),
our stand-ins for Unity.CompilationPipeline.Common and UnityEditor.CoreModule (recomp/tools/ilpp). Defines: the editor's
(the processors run in the editor normally).
"""
import glob
import os

from . import compile as C

CODEGEN = {
    # assembly: (source folder inside the package, package key)
    'Unity.Entities.CodeGen': ('Unity.Entities.CodeGen', 'entities'),
    'Unity.Collections.CodeGen': ('Unity.Collections.CodeGen', 'collections'),
}
EDITOR_DEFINES = ['UNITY_EDITOR', 'UNITY_EDITOR_64', 'UNITY_EDITOR_WIN', 'ENABLE_UNITY_COLLECTIONS_CHECKS', 'NET_4_6',
                  'NET_UNITY_4_8', 'DEBUG', 'TRACE', 'UNITY_ASSERTIONS', 'UNITY_6000_3_OR_NEWER', 'UNITY_2023_1_OR_NEWER',
                  'UNITY_2022_3_OR_NEWER', 'UNITY_2021_3_OR_NEWER', 'UNITY_2020_3_OR_NEWER', 'UNITY_2019_4_OR_NEWER',
                  'UNITY_64', 'ENABLE_MONO', 'UNITY_EDITOR_ONLY_COMPILATION', 'CSHARP_7_3_OR_NEWER', 'UNITY_DOTS_DEBUG']
REFS = ['UnityEngine', 'UnityEngine.CoreModule', 'Unity.Entities', 'Unity.Collections', 'Unity.Burst', 'Unity.Properties',
        'Unity.Mathematics', 'Unity.Collections.LowLevel.ILSupport']
CECIL = ['Mono.Cecil', 'Mono.Cecil.Rocks', 'Mono.Cecil.Pdb']
BURST_CECIL = ['Unity.Burst.Cecil', 'Unity.Burst.Cecil.Rocks', 'Unity.Burst.Cecil.Pdb', 'Unity.Burst.Cecil.Mdb']


def build(asm, package_dir, out_dir, csc, player, core_dirs, cecil_dir, stand_ins, awesome_dir, log=print,
          src_folder=None, extra_cecil_names=None):
    """Compile one CodeGen assembly; returns the DLL path."""
    out_dir = os.path.abspath(out_dir)
    sub = src_folder if src_folder is not None else CODEGEN[asm][0]
    src_dir = os.path.join(package_dir, sub)
    srcs = sorted(glob.glob(os.path.join(src_dir, '**', '*.cs'), recursive=True), key=lambda p: p.upper())
    refs = [os.path.join(d, x) for d in core_dirs for x in sorted(os.listdir(d)) if x.endswith('.dll')]
    refs += [os.path.join(player, n + '.dll') for n in REFS if os.path.exists(os.path.join(player, n + '.dll'))]
    refs += [os.path.join(player, f) for f in os.listdir(player) if f.startswith('UnityEngine.') and f.endswith('Module.dll')]
    cecil_names = extra_cecil_names if extra_cecil_names is not None else CECIL
    refs += [os.path.join(cecil_dir, n + '.dll') for n in cecil_names]
    refs += [os.path.join(stand_ins, 'Unity.CompilationPipeline.Common.dll'),
             os.path.join(stand_ins, 'editor_stub', 'UnityEditor.CoreModule.dll')]
    if awesome_dir:
        awesome_dll = os.path.join(awesome_dir, 'Unity.Cecil.Awesome.dll')
        if os.path.exists(awesome_dll):
            refs.append(awesome_dll)
    os.makedirs(out_dir, exist_ok=True)
    dll = os.path.join(out_dir, asm + '.dll')
    lines = ['-target:library', f'-out:"{dll}"', '-nostdlib+', '-langversion:9.0', '/unsafe+', '/deterministic',
             '/optimize+', '/debug:portable', '/nologo', '/nowarn:0169,0649,0282,1701,1702,0618', '/preferreduilang:en-US']
    lines += [f'-define:{d}' for d in EDITOR_DEFINES]
    lines += [f'-r:"{r}"' for r in dict.fromkeys(refs) if os.path.exists(r)]
    lines += [f'"{s}"' for s in srcs]
    rsp = os.path.join(out_dir, asm + '.rsp')
    open(rsp, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    rc, errs = C.run_csc(csc, rsp, os.path.join(out_dir, asm + '.log'), cwd=out_dir)
    log(f'codegen: {asm}: {len(srcs)} sources, errors {len(errs)}')
    if rc or errs:
        raise SystemExit(f'building {asm} failed, see {os.path.join(out_dir, asm + ".log")}')
    return dll


def build_burst(package_dir, out_dir, csc, player, core_dirs, stand_ins, log=print):
    """Compile Unity.Burst.CodeGen.dll from com.unity.burst package source."""
    return build('Unity.Burst.CodeGen', package_dir, out_dir, csc, player, core_dirs,
                 os.path.join(package_dir, 'Unity.Burst.CodeGen'), stand_ins, None, log=log,
                 src_folder='Unity.Burst.CodeGen', extra_cecil_names=BURST_CECIL)
