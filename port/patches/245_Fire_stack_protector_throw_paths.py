"""FirearmBase.Fire / SimpleGun.Fire: the null-check and bounds-check failure paths throw NRE / IndexOutOfRange (see
port/REPAIRS.md #245). RUNTIME (exception paths only).

Both functions are compiled with the stack protector (FirearmBase.Fire 0x4E44E48: `mrs x24, tpidr_el0; ldr x8,
[x24, #0x28]; str x8, [sp, #0x488]`; SimpleGun.Fire 0x4EA1CCC the same through x23). Before every call to IL2CPP's
noreturn throw helpers the epilogue's canary check is repeated (FirearmBase.Fire 0x4E465C8..0x4E465FC):
    canary == [sp+0x488] ? bl 0x48A13D8 (raise NullReferenceException) / bl 0x48A13E0 (raise IndexOutOfRange)
                         : bl 0x9D9AF80 (__stack_chk_fail).
Rewind lifted the canary load as `__Rewind.Opaque<long>("__load8((__undefined() + 40L))")` compared with a placeholder
constant, so every null-check failure in Fire (a gun without a muzzle, a round without internal ballistics, a missing
Haptic / Audio / EventTracker singleton, ...) threw NotSupportedException from the placeholder instead of the
NullReferenceException (or IndexOutOfRangeException) the game raises. The canary cannot differ in a managed program,
so the paths are: IL_1d23 / IL_1cda -> throw NullReferenceException, IL_1d01 -> throw IndexOutOfRangeException
(FirearmBase.Fire); IL_05a5 / IL_0391 -> throw NullReferenceException (SimpleGun.Fire). No normal path reaches them.
v200609 changed FirearmBase.Fire (three canary sites: two NullReferenceException tests share a local, one
IndexOutOfRangeException): found by shape from then on; SimpleGun.Fire is unchanged.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #245)'


def patch(P, subs, label):
    if not os.path.exists(path(P)):
        print(f'245: {P} not in this tree'); return
    s = read(P)
    if _resolve(s, TAG) in s:
        print(f'245: {label} already applied'); return
    for old, new, what in subs:
        if s.count(_resolve(s, old)) != 1: raise SystemExit(f'245: {label} {what} x{s.count(_resolve(s, old))}')
        s = s.replace(_resolve(s, old), new)
    write(P, s)
    print(f'245: {label} stack-protector throw paths')


def firearmbase_by_shape():
    """FirearmBase.Fire since v200609: found by shape. Each canary test `if (<canary load or a local holding it> == <placeholder>)
    { throw new X(); } goto <the __StackCheckFail label>;` becomes `throw new X();`, the locals that only held the
    canary lose their loads (their gotos stay), and the method's gap note goes."""
    P = 'Footlong/Footlong/FirearmBase.cs'
    if not os.path.exists(path(P)):
        print(f'245: {P} not in this tree'); return
    s = read(P)
    if TAG in s:
        print('245: FirearmBase.Fire already applied'); return
    m = re.search(r'public (?:unsafe )?void Fire\(Chamber chamber, Barrel barrel\)', s)
    if not m: raise SystemExit('245: FirearmBase.Fire not found')
    a = s.index('{', m.end()); b = _block_end(s, a); body = s[a:b]
    CAN = r'__Rewind\.Opaque<long>\("__load8\(\(__undefined\(\) \+ 40L\)\)"\)'
    held = set(re.findall(r'(?m)^\t+(?:long )?(\w+) = ' + CAN + r';\r?\n', body))
    body, n_loads = re.subn(r'(?m)^\t+(?:long )?(\w+) = ' + CAN + r';\r?\n', '', body)
    test = (r'(?m)^(?P<i>\t+)if \((?:' + CAN + '|' + '|'.join(map(re.escape, held or {'@none'})) + r') == -?\d+L\)\r?\n'
            r'(?P=i)\{\r?\n(?P=i)\tthrow new (?P<x>NullReferenceException|IndexOutOfRangeException)\(\);\r?\n(?P=i)\}\r?\n'
            r'(?P=i)goto IL_\w+;\r?\n')
    body, n_tests = re.subn(test, lambda t: f'{t["i"]}throw new {t["x"]}(); {TAG}: stack-protector check (canary intact), then the throw helper\n', body)
    body, n_note = re.subn(r'(?m)^\t+__Rewind\.Note\("\d+ part\(s\) of this method were not recovered: load: address without a typed base; runtime helper StackCheckFail not translated"\);\r?\n', '', body)
    # the __stack_chk_fail block, now that no test jumps to it
    sc = re.search(r'(?m)^\t+(IL_\w+):\r?\n\t+__Rewind\.Effect\("__StackCheckFail\(\)"\);\r?\n\t+__Rewind\.Effect\("__noreturn\(\)"\);\r?\n\t+return;\r?\n', body)
    if sc and f'goto {sc.group(1)};' not in body:
        body = body[:sc.start()] + body[sc.end():]
    left = len(re.findall(CAN, body)) + body.count('__StackCheckFail()')
    if not n_tests or left or n_loads < len(held) or n_note != 1:
        raise SystemExit(f'245: FirearmBase.Fire canary tests {n_tests}, loads {n_loads} of {len(held)} locals, left {left}, note {n_note}')
    write(P, s[:a] + body + s[b:])
    print(f'245: FirearmBase.Fire stack-protector throw paths ({n_tests} tests, {n_loads} canary loads)')


firearmbase_by_shape()

patch('Footlong/Footlong/SimpleGun.cs', [
    (_anchor('A1:325:4:0:101:6c59a6bf5d6f2265:02f3a54a331703d798095b65:4292e677bf29ad48005eff70'), f'''			IL_05a5:
			throw new NullReferenceException(); {TAG}: stack-protector check (canary intact) then bl 0x48A13D8
''', 'IL_05a5'),  # anchor: 4 line(s) of SimpleGun.cs, CG_delayedDespawn_d__25.Fire
    (_anchor('A1:478:12:0:284:dcab7aa39f49c49c:ad1e154582d4e31d0856e1ac:9b664e4c046fb4d569b556d1'), f'''			IL_0391:
			throw new NullReferenceException(); {TAG}: stack-protector check (canary intact) then bl 0x48A13D8
''', 'IL_0391'),  # anchor: 12 line(s) of SimpleGun.cs, CG_delayedDespawn_d__25.Fire
    ('''			__Rewind.Note("3 part(s) of this method were not recovered: load: address without a typed base; runtime helper StackCheckFail not translated");
''', '', 'note'),
], 'SimpleGun.Fire')
