"""PORT (default ON since optimization pass; off with -port-no-batch-workorders): Batch SaveImmediate and UpdateWorkorderUIImmediate inside WorkOrderManager.ReloadWorkorders. RUNTIME.

WorkOrderManager.ReloadWorkorders() loops over every WorkOrderDefinition (38 in build v200596) and, for each one,
calls Load() (0x4EC962C) -> Save() (0x4ECB6EC unconditionally) -> SaveData.SaveImmediate() (0x4C2AEE4 with
immediate = 1: synchronous JObject.FromObject + JsonConvert.SerializeObject + gzip + file write of WorkOrderSaveData)
and UpdateWorkorderUIImmediate() (OnWorkOrdersChanged). Measured by HitchProbe (-porttest-hitch-wo): 242-249 ms / 6-8 GC
collections per ReloadWorkorders() call (~1 s after every scene load); batching defers immediate saves and UI refreshes
to a single pass at the end of ReloadWorkorders() (2.4-2.5 ms median, 0-1 GC collections), with -port-no-batch-workorders
to restore original unbatched behavior.

Structural patch only (no recovered source quoted).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end, path, read, write

TAG = '// REPAIRED (port/REPAIRS.md #580)'

SAVE_METHOD_RE = re.compile(
    r'(?m)^(?P<ind>\t+)(?:public|protected|internal)\s+(?:(?:virtual|override|new|sealed)\s+)*void\s+SaveImmediate\s*\(\s*\)'
)
RELOAD_METHOD_RE = re.compile(
    r'(?m)^(?P<ind>\t+)(?:public|private|protected|internal)\s+(?:(?:virtual|override|new|sealed)\s+)*void\s+ReloadWorkorders\s*\(\s*\)'
)
UI_METHOD_RE = re.compile(
    r'(?m)^(?P<ind>\t+)(?:public|private|protected|internal)\s+(?:(?:virtual|override|new|sealed)\s+)*void\s+UpdateWorkorderUIImmediate\s*\(\s*\)'
)
UI_REG_METHOD_RE = re.compile(
    r'(?m)^(?P<ind>\t+)(?:public|private|protected|internal)\s+(?:(?:virtual|override|new|sealed)\s+)*void\s+UpdateWorkorderUI\s*\(\s*\)'
)
NAMESPACE_RE = re.compile(r'(?m)^\s*namespace\s+([\w.]+)')
CLASS_RE = re.compile(r'(?m)^\s*(?:public|internal|private|protected)?\s*(?:abstract|sealed|static|partial)?\s*class\s+(\w+)\b')


def _enclosing_fqn(text, pos):
    cls_chain = []
    for m in CLASS_RE.finditer(text, 0, pos):
        open_b = text.find('{', m.end())
        if open_b >= 0 and open_b < pos < _block_end(text, open_b):
            cls_chain.append(m.group(1))
    if not cls_chain:
        return None, None
    cls = cls_chain[-1]
    ns = None
    for m in NAMESPACE_RE.finditer(text, 0, pos):
        open_b = text.find('{', m.end())
        if open_b < 0 or pos < _block_end(text, open_b):
            ns = m.group(1)
    fqn_cls = '.'.join(cls_chain)
    return (f'{ns}.{fqn_cls}' if ns else fqn_cls), cls


def _find_save_immediate():
    for root_dir in ('Footlong.Save', 'Footlong'):
        base = path(root_dir)
        if not os.path.isdir(base):
            continue
        for f in sorted(glob.glob(os.path.join(base, '**', '*.cs'), recursive=True)):
            rel = os.path.relpath(f, SRC).replace(os.sep, '/')
            s = read(rel)
            ms = list(SAVE_METHOD_RE.finditer(s))
            if len(ms) == 1:
                fqn, cls = _enclosing_fqn(s, ms[0].start())
                if cls:
                    return rel, s, ms[0], fqn, cls
    return None, None, None, None, None


def _inject_save_batching(rel, s, m, cls):
    if TAG in s:
        return True
    ind = m.group('ind')
    body_open = s.find('{', m.end())
    if body_open < 0:
        return False
    fields = (
        f'{ind}{TAG}: defer per-item SaveImmediate() during ReloadWorkorders\n'
        f'{ind}public static int _PortBatchSaveDepth;\n'
        f'{ind}private static System.Collections.Generic.List<{cls}> _PortPendingImmediateSaves;\n'
        f'{ind}public static void _PortFlushPendingImmediateSaves()\n'
        f'{ind}{{\n'
        f'{ind}\tvar pending = _PortPendingImmediateSaves;\n'
        f'{ind}\t_PortPendingImmediateSaves = null;\n'
        f'{ind}\tif (pending == null) return;\n'
        f'{ind}\tfor (int i = 0; i < pending.Count; i++)\n'
        f'{ind}\t{{\n'
        f'{ind}\t\tif (pending[i] != null) pending[i].SaveImmediate();\n'
        f'{ind}\t}}\n'
        f'{ind}}}\n'
    )
    guard = (
        f'\n{ind}\tif (_PortBatchSaveDepth > 0)\n'
        f'{ind}\t{{\n'
        f'{ind}\t\tif (_PortPendingImmediateSaves == null) _PortPendingImmediateSaves = new System.Collections.Generic.List<{cls}>(4);\n'
        f'{ind}\t\tif (!_PortPendingImmediateSaves.Contains(this)) _PortPendingImmediateSaves.Add(this);\n'
        f'{ind}\t\treturn;\n'
        f'{ind}\t}}'
    )
    out = s[:m.start()] + fields + s[m.start():body_open + 1] + guard + s[body_open + 1:]
    write(rel, out)
    return True


def _patch_workorder_manager(save_fqn):
    rel = 'Footlong/WorkOrderManager.cs'
    if not os.path.exists(path(rel)):
        return False, f'{rel} not in this tree'
    s = read(rel)
    if TAG in s:
        return True, f'{rel} already applied'
    rm = RELOAD_METHOD_RE.search(s)
    if not rm:
        return False, 'ReloadWorkorders() not found'
    r_open = s.find('{', rm.end())
    if r_open < 0:
        return False, 'ReloadWorkorders() body brace not found'
    r_end = _block_end(s, r_open)
    rind = rm.group('ind')
    inner_body = s[r_open + 1:r_end - 1].strip('\r\n')
    wrapped_reload = (
        f'{rind}{TAG}: PORT, default ON (off with -port-no-batch-workorders): batch immediate saves and UI updates once per ReloadWorkorders()\n'
        f'{rind}private static bool _PortHasArg(string name)\n'
        f'{rind}{{\n'
        f'{rind}\ttry {{ foreach (string a in System.Environment.GetCommandLineArgs()) if (a == name) return true; }}\n'
        f'{rind}\tcatch {{ }}\n'
        f'{rind}\treturn false;\n'
        f'{rind}}}\n'
        f'{rind}private static readonly bool _PortBatchEnabled = !_PortHasArg("-port-no-batch-workorders");\n'
        f'{rind}private int _portBatchUiDepth;\n'
        f'{rind}private bool _portPendingUi;\n'
        f'{rind}private bool _portPendingUiRegular;\n'
        + s[rm.start():r_open + 1]
        + f'\n{rind}\tbool _portBatched = _PortBatchEnabled;\n'
        + f'{rind}\tif (_portBatched)\n'
        + f'{rind}\t{{\n'
        + f'{rind}\t\tglobal::{save_fqn}._PortBatchSaveDepth++;\n'
        + f'{rind}\t\t_portBatchUiDepth++;\n'
        + f'{rind}\t}}\n'
        + f'{rind}\ttry\n{rind}\t{{\n'
        + inner_body + '\n'
        + f'{rind}\t}}\n'
        + f'{rind}\tfinally\n{rind}\t{{\n'
        + f'{rind}\t\tif (_portBatched)\n'
        + f'{rind}\t\t{{\n'
        + f'{rind}\t\t\t_portBatchUiDepth--;\n'
        + f'{rind}\t\t\tif (_portBatchUiDepth == 0 && _portPendingUiRegular)\n'
        + f'{rind}\t\t\t{{\n'
        + f'{rind}\t\t\t\t_portPendingUiRegular = false;\n'
        + f'{rind}\t\t\t\tUpdateWorkorderUI();\n'
        + f'{rind}\t\t\t}}\n'
        + f'{rind}\t\t\tif (_portBatchUiDepth == 0 && _portPendingUi)\n'
        + f'{rind}\t\t\t{{\n'
        + f'{rind}\t\t\t\t_portPendingUi = false;\n'
        + f'{rind}\t\t\t\tUpdateWorkorderUIImmediate();\n'
        + f'{rind}\t\t\t}}\n'
        + f'{rind}\t\t\tglobal::{save_fqn}._PortBatchSaveDepth--;\n'
        + f'{rind}\t\t\tif (global::{save_fqn}._PortBatchSaveDepth == 0)\n'
        + f'{rind}\t\t\t{{\n'
        + f'{rind}\t\t\t\tglobal::{save_fqn}._PortFlushPendingImmediateSaves();\n'
        + f'{rind}\t\t\t}}\n'
        + f'{rind}\t\t}}\n'
        + f'{rind}\t}}\n'
        + f'{rind}}}'
    )
    s = s[:rm.start()] + wrapped_reload + s[r_end:]

    um = UI_METHOD_RE.search(s)
    if um:
        u_open = s.find('{', um.end())
        if u_open >= 0:
            uind = um.group('ind')
            s = (
                s[:u_open + 1]
                + f'\n{uind}\tif (_portBatchUiDepth > 0) {{ _portPendingUi = true; return; }}'
                + s[u_open + 1:]
            )
    urm = UI_REG_METHOD_RE.search(s)
    if urm:
        ur_open = s.find('{', urm.end())
        if ur_open >= 0:
            urind = urm.group('ind')
            s = (
                s[:ur_open + 1]
                + f'\n{urind}\tif (_portBatchUiDepth > 0) {{ _portPendingUiRegular = true; return; }}'
                + s[ur_open + 1:]
            )
    write(rel, s)
    return True, 'WorkOrderManager.ReloadWorkorders + SaveImmediate batched'


def main():
    rel, s, m, fqn, cls = _find_save_immediate()
    if not rel:
        print('580: SaveImmediate() not in this tree; skipped')
        return 0
    if not os.path.exists(path('Footlong/WorkOrderManager.cs')):
        print('580: Footlong/WorkOrderManager.cs not in this tree; skipped')
        return 0
    if not _inject_save_batching(rel, s, m, cls):
        raise SystemExit(f'580: could not patch {rel}')
    ok, msg = _patch_workorder_manager(fqn)
    if not ok:
        raise SystemExit(f'580: {msg}')
    print(f'580: {msg} ({rel})')
    return 0


if __name__ == '__main__':
    sys.exit(main())
