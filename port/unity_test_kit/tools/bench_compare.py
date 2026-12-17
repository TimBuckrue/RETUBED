"""Compare before/after RETUBED performance captures (HitchProbe boot logs or perf_report.py JSON).

    python port/unity_test_kit/tools/bench_compare.py --before before.log --after after.log [--json out.json]
"""
import argparse
import json
import math
import os
import re
import sys

_NUM = r'\d+(?:[.,]\d+)?'

TOTAL_RE = re.compile(
    rf'TOTAL pass (?P<pass>\d+)\s*\|\s*in-play hitches (?P<n>\d+)\s*=\s*(?P<ms>{_NUM})\s*ms:\s*'
    rf'shader (?P<sn>\d+)\s*=\s*(?P<sms>{_NUM})\s*ms,\s*'
    rf'gc (?P<gn>\d+)\s*=\s*(?P<gms>{_NUM})\s*ms,\s*'
    rf'loading (?P<ln>\d+)\s*=\s*(?P<lms>{_NUM})\s*ms,\s*'
    rf'other (?P<on>\d+)\s*=\s*(?P<oms>{_NUM})\s*ms\s*\|\s*'
    rf'loading-screen hitches (?P<lsn>\d+)\s*=\s*(?P<lsms>{_NUM})\s*ms\s*\|\s*'
    r'new PSOs (?P<pso>\d+),\s*new variants (?P<var>\d+),\s*GC collections (?P<gc>\d+)'
)
SUMMARY_RE = re.compile(
    rf'SUMMARY (?P<phase>[^|]+)\|\s*(?P<pass>\d+)\s*\|\s*(?P<hitches>\d+)\s*\|\s*(?P<worst>{_NUM})\s*\|'
)
HITCH_FRAME_RE = re.compile(
    rf'HITCH\s+(?P<phase>[^|]+)\|\s*pass\s+(?P<pass>\d+)\s*\|\s*(?:t={_NUM}s\s+frame\s+\d+\s+)?(?P<ms>{_NUM})\s*ms\b'
    rf'(?:.*?\balloc\s+(?P<alloc>{_NUM})\s*(?P<alloc_unit>[KM]?B))?'
    r'(?:.*?\bgc\s+\+(?P<gc>\d+))?'
)
WO_RE = re.compile(
    rf'wo:\s*(?:\d+\s+WorkOrderDefinitions;\s*)?ReloadWorkorders\s+x\d+[^\n]*?\(median\s+(?P<ms>{_NUM})\);\s*heap delta MB\s+(?P<mb>[^\s;]+)'
)
FRAME_THRESHOLD_RE = re.compile(rf'SUMMARY\s+phase\s*\|\s*pass\s*\|\s*frames>(?P<thr>{_NUM})ms')


def _f(val_str):
    return float(val_str.replace(',', '.'))


def _percentile(sorted_vals, pct):
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    pos = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = int(math.floor(pos))
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def _to_mb(val_str, unit):
    v = _f(val_str)
    if unit == 'KB':
        return v / 1024.0
    if unit == 'B':
        return v / (1024.0 * 1024.0)
    return v


def parse_hitch_log(text):
    passes = {}
    for m in TOTAL_RE.finditer(text):
        p = int(m.group('pass'))
        passes[p] = {
            'hitch_count': int(m.group('n')),
            'hitch_ms': _f(m.group('ms')),
            'shader_count': int(m.group('sn')),
            'shader_ms': _f(m.group('sms')),
            'gc_hitch_count': int(m.group('gn')),
            'gc_hitch_ms': _f(m.group('gms')),
            'loading_hitch_count': int(m.group('ln')),
            'loading_hitch_ms': _f(m.group('lms')),
            'other_hitch_count': int(m.group('on')),
            'other_hitch_ms': _f(m.group('oms')),
            'loading_screen_ms': _f(m.group('lsms')),
            'new_psos': int(m.group('pso')),
            'gc_collections': int(m.group('gc')),
        }

    hitch_ms_list = []
    frames_over_11 = 0
    frames_over_20 = 0
    alloc_mb_total = 0.0
    has_alloc = False
    for m in HITCH_FRAME_RE.finditer(text):
        ms = _f(m.group('ms'))
        hitch_ms_list.append(ms)
        if ms > 11.1:
            frames_over_11 += 1
        if ms > 20.0:
            frames_over_20 += 1
        if m.group('alloc') is not None:
            has_alloc = True
            alloc_mb_total += _to_mb(m.group('alloc'), m.group('alloc_unit') or 'MB')

    worst_ms = None
    for m in SUMMARY_RE.finditer(text):
        w = _f(m.group('worst'))
        worst_ms = w if worst_ms is None else max(worst_ms, w)

    wo_ms = None
    wo_mb = None
    for m in WO_RE.finditer(text):
        wo_ms = _f(m.group('ms'))
        try:
            wo_mb = _f(m.group('mb').rstrip(';'))
        except ValueError:
            wo_mb = None

    thr_match = FRAME_THRESHOLD_RE.search(text)
    hitch_sorted = sorted(hitch_ms_list)
    p1 = passes.get(1, {})
    p2 = passes.get(2, {})

    return {
        'kind': 'hitch_log',
        'hitch_threshold_ms': _f(thr_match.group('thr')) if thr_match else None,
        'pass1_hitch_count': p1.get('hitch_count'),
        'pass1_hitch_ms': p1.get('hitch_ms'),
        'pass1_shader_ms': p1.get('shader_ms'),
        'pass1_gc_ms': p1.get('gc_hitch_ms'),
        'pass1_gc_collections': p1.get('gc_collections'),
        'pass2_hitch_count': p2.get('hitch_count'),
        'pass2_hitch_ms': p2.get('hitch_ms'),
        'pass2_gc_collections': p2.get('gc_collections'),
        'worst_frame_ms': worst_ms if worst_ms is not None else (hitch_sorted[-1] if hitch_sorted else None),
        'hitch_p50_ms': _percentile(hitch_sorted, 50),
        'hitch_p95_ms': _percentile(hitch_sorted, 95),
        'hitch_p99_ms': _percentile(hitch_sorted, 99),
        'frames_gt_11_1ms': frames_over_11 if hitch_ms_list else None,
        'frames_gt_20ms': frames_over_20 if hitch_ms_list else None,
        'hitch_alloc_mb': round(alloc_mb_total, 2) if has_alloc else None,
        'workorder_reload_ms': wo_ms,
        'workorder_heap_mb': wo_mb,
    }


def parse_perf_report(data):
    sess = data.get('session') or {}
    eps = data.get('episodes') or []
    gameplay_eps = [e for e in eps if not e.get('transition') and not e.get('quitting')]
    worst_list = sorted(float(e['worst_ms']) for e in gameplay_eps if isinstance(e.get('worst_ms'), (int, float)))
    gc_total = sum(int(e.get('gc_collections', 0)) for e in gameplay_eps)
    alloc_vals = [
        float((e.get('worst_frame') or {}).get('GC Allocated In Frame'))
        for e in gameplay_eps
        if isinstance((e.get('worst_frame') or {}).get('GC Allocated In Frame'), (int, float))
    ]
    lost_ms = sum(float(r.get('lost_ms', 0.0)) for r in (data.get('ranking') or []))
    return {
        'kind': 'perf_report',
        'frames': data.get('frames'),
        'median_frame_ms': sess.get('median_frame_ms'),
        'slow_frames_gameplay': data.get('slow_frames_gameplay'),
        'slow_pct': data.get('slow_pct'),
        'episodes_gameplay': data.get('episodes_gameplay'),
        'gameplay_lost_ms': round(lost_ms, 1),
        'xr_dropped_total': data.get('xr_dropped_total'),
        'worst_frame_ms': worst_list[-1] if worst_list else None,
        'episode_p50_worst_ms': _percentile(worst_list, 50),
        'episode_p95_worst_ms': _percentile(worst_list, 95),
        'episode_p99_worst_ms': _percentile(worst_list, 99),
        'gc_collections_gameplay': gc_total,
        'worst_frame_alloc_mb': round(max(alloc_vals) / (1024.0 * 1024.0), 2) if alloc_vals else None,
    }


def load_capture(path):
    text = open(path, encoding='utf-8', errors='replace').read()
    stripped = text.lstrip()
    if stripped.startswith('{'):
        data = json.loads(text)
        if 'session' in data or 'episodes' in data or 'slow_frames' in data:
            return parse_perf_report(data)
        return data
    return parse_hitch_log(text)


def compare(before, after):
    keys = [k for k in before.keys() if k != 'kind' and k in after]
    for k in after.keys():
        if k != 'kind' and k not in keys and k in before:
            keys.append(k)
    rows = []
    for k in keys:
        b = before.get(k)
        a = after.get(k)
        if not isinstance(b, (int, float)) and not isinstance(a, (int, float)):
            continue
        if isinstance(b, (int, float)) and isinstance(a, (int, float)):
            delta = a - b
            pct = (delta / b * 100.0) if b else None
        else:
            delta, pct = None, None
        rows.append({
            'metric': k,
            'before': round(b, 3) if isinstance(b, float) else b,
            'after': round(a, 3) if isinstance(a, float) else a,
            'delta': round(delta, 3) if isinstance(delta, float) else delta,
            'pct': round(pct, 1) if pct is not None else None,
        })
    return {'before_kind': before.get('kind'), 'after_kind': after.get('kind'), 'rows': rows}


def format_table(cmp_result):
    lines = ['| Metric | Before | After | Delta | Change |', '|---|---:|---:|---:|---:|']
    for r in cmp_result['rows']:
        b = '-' if r['before'] is None else str(r['before'])
        a = '-' if r['after'] is None else str(r['after'])
        d = '-' if r['delta'] is None else f"{r['delta']:+}"
        p = '-' if r['pct'] is None else f"{r['pct']:+.1f}%"
        lines.append(f"| {r['metric']} | {b} | {a} | {d} | {p} |")
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--before', required=True, help='Before HitchProbe log or perf_report JSON')
    ap.add_argument('--after', required=True, help='After HitchProbe log or perf_report JSON')
    ap.add_argument('--json', help='Optional output JSON path')
    a = ap.parse_args(argv)
    before = load_capture(os.path.abspath(a.before))
    after = load_capture(os.path.abspath(a.after))
    res = compare(before, after)
    print(format_table(res))
    if a.json:
        with open(os.path.abspath(a.json), 'w', encoding='utf-8') as f:
            json.dump(res, f, indent=2)
    return 0


if __name__ == '__main__':
    sys.exit(main())
