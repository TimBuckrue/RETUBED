"""Repair #577 over a whole content file, the way the conversion runs it (pc_transcode.clamp_shaders on every bundle),
without converting anything: how many vertex programs are searched, clamped, and not searched.

    python recomp/dev/check_tile_clamp.py <footlong.base.hdog> [--expect 36,216]

v200599: 6898 vertex programs searched, 36 clamped (216 reads, all in Shader Graphs/ParticleScattering of
footlong.base), 0 not searched. v200609: 7018 searched (the new Slime shader and more Footlong Standard variants), the
same 36 clamped (216 reads), 0 not searched. On a new game build "not searched" must stay 0: a program
that cannot be searched is left with its out-of-range reads (port/REPAIRS.md #577, recomp/docs/UPDATING.md). Exit 1
when any program is not searched or the clamped counts differ from --expect.
"""
import argparse
import collections
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'recomp', 'player'))
sys.path.insert(0, os.path.join(ROOT, 'port', 'unity_test_kit', 'tools'))


def check(container, note=print):
    """{'bundles', 'tile_clamp_*' counts, 'shaders_not_searched': [...]} over every bundle of the container"""
    import UnityPy
    import hdog
    import pc_transcode
    UnityPy.config.FALLBACK_UNITY_VERSION = '6000.3.3f1'
    entries = [e for e in hdog.manifest(container) if e['fourcc'] in ('UABP', 'UABR')]
    total = collections.Counter()
    where = []
    with open(container, 'rb') as f:
        for k, e in enumerate(entries):
            f.seek(e['off'])
            env = UnityPy.load(io.BytesIO(f.read(e['size'])))
            st = {}
            pc_transcode.clamp_shaders(env, st)
            for key, v in st.items():
                total[key] += v
            if st.get('tile_clamp_not_searched'):
                where.append(e['name'])
            if k % 500 == 499:
                note(f'  {k + 1}/{len(entries)} bundles')
    out = dict(total)
    out['bundles'] = len(entries)
    out['bundles_not_searched'] = where
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('container')
    ap.add_argument('--expect', default='36,216', help='programs,reads clamped on the supported build')
    a = ap.parse_args(argv)
    r = check(a.container)
    programs, reads = (int(x) for x in a.expect.split(','))
    print(f"{r['bundles']} bundles: {r.get('tile_clamp_searched', 0)} vertex programs searched, "
          f"{r.get('tile_clamp_programs', 0)} clamped ({r.get('tile_clamp_reads', 0)} reads); not searched: "
          f"{r.get('tile_clamp_not_searched', 0)} programs in {r.get('tile_clamp_not_searched_shaders', 0)} shaders"
          + (f" ({', '.join(r['bundles_not_searched'])})" if r['bundles_not_searched'] else ''))
    bad = r.get('tile_clamp_not_searched', 0) or (r.get('tile_clamp_programs', 0), r.get('tile_clamp_reads', 0)) != (programs, reads)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
