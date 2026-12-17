"""Audit Quest APK or converted content shaders for Single-Pass Stereo (Multiview / Instancing) readiness.

    python port/unity_test_kit/tools/check_stereo_shaders.py <content_dir_or_file> [--json out.json]

Requires UnityPy when scanning real bundles/APKs. Helper classification functions work without UnityPy.
"""
import argparse
import io
import json
import os
import sys

STEREO_KEYWORDS = ('STEREO_MULTIVIEW_ON', 'STEREO_INSTANCING_ON', 'UNITY_SINGLE_PASS_STEREO')


def classify_shader_keywords(name, keywords):
    """Classify a single shader's keyword list into multiview / instancing / missing readiness."""
    kw_set = {str(k) for k in (keywords or ())}
    has_multiview = 'STEREO_MULTIVIEW_ON' in kw_set
    has_instancing = 'STEREO_INSTANCING_ON' in kw_set
    has_single_pass = 'UNITY_SINGLE_PASS_STEREO' in kw_set
    return {
        'name': name,
        'has_multiview': has_multiview,
        'has_instancing': has_instancing,
        'has_single_pass_keyword': has_single_pass,
        'stereo_ready': has_multiview or has_instancing or has_single_pass,
    }


def summarize_audit(entries):
    """Compute overall SinglePassInstanced readiness verdict from classified shader records."""
    by_name = {}
    for e in entries:
        cur = by_name.get(e['name'])
        if cur is None:
            by_name[e['name']] = dict(e)
        else:
            cur['has_multiview'] = cur['has_multiview'] or e['has_multiview']
            cur['has_instancing'] = cur['has_instancing'] or e['has_instancing']
            cur['has_single_pass_keyword'] = cur['has_single_pass_keyword'] or e['has_single_pass_keyword']
            cur['stereo_ready'] = cur['stereo_ready'] or e['stereo_ready']
    shaders = sorted(by_name.values(), key=lambda x: x['name'])
    ready = [s for s in shaders if s['stereo_ready']]
    missing = [s for s in shaders if not s['stereo_ready']]
    if not shaders:
        verdict = 'NO_SHADERS'
    elif not missing:
        verdict = 'READY'
    elif ready:
        verdict = 'PARTIAL'
    else:
        verdict = 'NOT_READY'
    return {
        'verdict': verdict,
        'total_shaders': len(shaders),
        'stereo_ready_count': len(ready),
        'missing_stereo_count': len(missing),
        'missing_shaders': [s['name'] for s in missing],
        'shaders': shaders,
    }


def _collect_shader_keywords(shader_obj):
    keywords = set()
    parsed = getattr(shader_obj, 'm_ParsedForm', None)
    subshaders = getattr(parsed, 'm_SubShaders', None) or ()
    for sub in subshaders:
        for ps in getattr(sub, 'm_Passes', None) or ():
            for prog_attr in ('progVertex', 'progFragment', 'progGeometry', 'progHull', 'progDomain'):
                prog = getattr(ps, prog_attr, None)
                if prog is None:
                    continue
                for subprog in getattr(prog, 'm_SubPrograms', None) or ():
                    for k in getattr(subprog, 'm_GlobalKeywords', None) or ():
                        keywords.add(str(k))
                    for k in getattr(subprog, 'm_LocalKeywords', None) or ():
                        keywords.add(str(k))
    for k in getattr(shader_obj, 'm_Keywords', None) or ():
        keywords.add(str(k))
    return sorted(keywords)


def scan_paths(target):
    try:
        import UnityPy
    except ImportError as exc:
        raise SystemExit(f'UnityPy is required to inspect bundle/APK files ({exc})')
    UnityPy.config.FALLBACK_UNITY_VERSION = '6000.3.3f1'
    files = []
    if os.path.isfile(target):
        files.append(target)
    elif os.path.isdir(target):
        for dp, _, fns in os.walk(target):
            for fn in sorted(fns):
                if fn.endswith(('.unity3d', '.bundle', '.assets', 'data.unity3d')):
                    files.append(os.path.join(dp, fn))
    else:
        raise SystemExit(f'path not found: {target}')

    records = []
    for p in files:
        try:
            with open(p, 'rb') as f:
                env = UnityPy.load(io.BytesIO(f.read()))
        except Exception:
            continue
        for obj in env.objects:
            if obj.type.name != 'Shader':
                continue
            try:
                sh = obj.read()
                name = getattr(sh, 'm_Name', '') or getattr(getattr(sh, 'm_ParsedForm', None), 'm_Name', '') or '<unnamed>'
                records.append(classify_shader_keywords(name, _collect_shader_keywords(sh)))
            except Exception:
                continue
    return summarize_audit(records)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('target', help='Converted content folder or bundle/assets file')
    ap.add_argument('--json', help='Optional output JSON path')
    a = ap.parse_args(argv)
    summary = scan_paths(os.path.abspath(a.target))
    print(f"Stereo shader audit verdict: {summary['verdict']} "
          f"({summary['stereo_ready_count']}/{summary['total_shaders']} shader(s) have stereo keywords)")
    if summary['missing_shaders']:
        print('Shaders missing stereo keywords (' + str(len(summary['missing_shaders'])) + '):')
        for n in summary['missing_shaders'][:40]:
            print('  ' + n)
        if len(summary['missing_shaders']) > 40:
            print(f"  ... and {len(summary['missing_shaders']) - 40} more")
    if a.json:
        with open(os.path.abspath(a.json), 'w', encoding='utf-8') as f:
            json.dump(summary, f, indent=2)
    return 0 if summary['verdict'] == 'READY' else 1


if __name__ == '__main__':
    sys.exit(main())
