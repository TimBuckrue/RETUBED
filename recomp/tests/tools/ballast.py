"""Memory ballast, for trying the low-memory rule of the build (recomplib/procmon.py low_memory, watch_rule) on a PC
with plenty of memory. Tests only: never part of a release, never run by the build.

    python recomp/tests/tools/ballast.py --free 5          (take memory until about 5 GB of it is free; Ctrl+C ends it)

It takes memory in chunks until Windows reports about --free GB available (MEMORYSTATUSEX.ullAvailPhys, what
procmon.machine_memory reads), fills it with bytes Windows cannot compress, and holds it until it is stopped. By
default it locks what it holds in memory (VirtualLock, after raising its working set minimum), so Windows cannot page
the ballast out and has to page the build or other programs instead, as on a PC that really has that little memory.
Where the lock is refused it reads one byte of every page of the ballast every --touch-every seconds instead, which
keeps it in memory as long as Windows prefers to trim pages that were not used lately; that is weaker, and it says so.

Run the build in another window with RECOMP_TEST_INSTALLED_GB set (procmon.TEST_INSTALLED_ENV) to make RETUBED take
this PC for one with that much memory fitted; without it the build keeps the rule for 16 GB or more.

What it does not do: the commit limit (memory plus page file) stays this PC's, so the build's floor on what Windows can
still hand out is not reached here (the unit tests cover that); the ballast's commit counts against it, so Windows may
grow its page file for as long as the ballast runs. Standard library only.
"""
import argparse
import ctypes
import os
import sys
import time
from ctypes import wintypes

if sys.platform != 'win32':
    raise SystemExit('ballast.py is for Windows')

MEM_COMMIT, MEM_RESERVE, MEM_RELEASE, PAGE_READWRITE = 0x1000, 0x2000, 0x8000, 0x04
QUOTA_LIMITS_HARDWS_MIN_DISABLE, QUOTA_LIMITS_HARDWS_MAX_DISABLE = 0x2, 0x8
PAGE = 4096

k32 = ctypes.WinDLL('kernel32', use_last_error=True)
k32.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD]
k32.VirtualAlloc.restype = ctypes.c_void_p
k32.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD]
k32.VirtualLock.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
k32.VirtualLock.restype = wintypes.BOOL
k32.GetCurrentProcess.restype = wintypes.HANDLE
k32.SetProcessWorkingSetSizeEx.argtypes = [wintypes.HANDLE, ctypes.c_size_t, ctypes.c_size_t, wintypes.DWORD]
k32.SetProcessWorkingSetSizeEx.restype = wintypes.BOOL


class MEMSTAT(ctypes.Structure):   # MEMORYSTATUSEX
    _fields_ = [('dwLength', wintypes.DWORD), ('dwMemoryLoad', wintypes.DWORD),
                ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
                ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]


def memory():
    m = MEMSTAT(); m.dwLength = ctypes.sizeof(MEMSTAT)
    k32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m


def gb(n):
    return f'{n / 2**30:.2f} GB'


class Ballast:
    def __init__(self, lock, chunk):
        self.lock, self.chunk = lock, chunk
        self.blocks = []          # (address, size)
        self.locked = 0
        self.fill = os.urandom(1 << 20)       # 1 MB of random bytes, repeated: every page is incompressible
        self.why_not_locked = ''

    @property
    def size(self):
        return sum(n for _, n in self.blocks)

    def take(self, n):
        addr = k32.VirtualAlloc(None, n, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
        if not addr:
            return False
        for off in range(0, n, len(self.fill)):
            ctypes.memmove(addr + off, self.fill, min(len(self.fill), n - off))
        if self.lock:
            # the lock needs a working set minimum that holds everything locked (plus a margin for the process)
            want = self.locked + n + (256 << 20)
            if not k32.SetProcessWorkingSetSizeEx(k32.GetCurrentProcess(), want, want + (256 << 20),
                                                  QUOTA_LIMITS_HARDWS_MIN_DISABLE | QUOTA_LIMITS_HARDWS_MAX_DISABLE):
                self.lock, self.why_not_locked = False, f'SetProcessWorkingSetSizeEx failed (error {ctypes.get_last_error()})'
            elif not k32.VirtualLock(addr, n):
                self.lock, self.why_not_locked = False, f'VirtualLock failed (error {ctypes.get_last_error()})'
            else:
                self.locked += n
        self.blocks.append((addr, n))
        return True

    def touch(self):
        """read one byte of every page: pages Windows trimmed come back, the others stay recently used"""
        s = 0
        for addr, n in self.blocks:
            mv = memoryview((ctypes.c_char * n).from_address(addr)).cast('B')
            s += len(mv[::PAGE].tobytes())
        return s

    def free(self):
        for addr, _ in self.blocks:
            k32.VirtualFree(addr, 0, MEM_RELEASE)
        self.blocks.clear()


def main():
    ap = argparse.ArgumentParser(description='hold memory until about --free GB of it is free (tests only)')
    ap.add_argument('--free', type=float, default=5.0, help='GB of memory to leave available (default 5)')
    ap.add_argument('--chunk-mb', type=int, default=256, help='taken this many MB at a time (default 256)')
    ap.add_argument('--no-lock', action='store_true', help='do not lock the ballast; keep it in memory by touching it')
    ap.add_argument('--touch-every', type=float, default=2.0, help='seconds between two reads of the ballast when not '
                                                                    'locked (default 2)')
    a = ap.parse_args()
    target, chunk = int(a.free * 2**30), a.chunk_mb << 20
    b = Ballast(lock=not a.no_lock, chunk=chunk)
    m = memory()
    print(f'memory {gb(m.ullTotalPhys)}, available {gb(m.ullAvailPhys)}; taking memory until about {gb(target)} '
          f'is available', flush=True)
    try:
        while True:
            avail = memory().ullAvailPhys
            if avail <= target:
                break
            n = min(chunk, (avail - target + PAGE - 1) // PAGE * PAGE)
            if not b.take(n):
                print(f'VirtualAlloc refused {n >> 20} MB (error {ctypes.get_last_error()}): holding what was taken',
                      flush=True)
                break
        m = memory()
        how = 'locked in memory' if b.lock else f'not locked ({b.why_not_locked or "--no-lock"}), touched every ' \
                                                f'{a.touch_every:g} s'
        print(f'holding {gb(b.size)}, {how}; available now {gb(m.ullAvailPhys)}, commit left '
              f'{gb(m.ullAvailPageFile)}. Start the build now. Ctrl+C ends this.', flush=True)
        least, last = m.ullAvailPhys, 0.0
        while True:
            t = time.time()
            if not b.lock:
                b.touch()
            m = memory()
            least = min(least, m.ullAvailPhys)
            if t - last >= 15:
                print(f'{time.strftime("%H:%M:%S")} available {gb(m.ullAvailPhys)} (least {gb(least)}), commit left '
                      f'{gb(m.ullAvailPageFile)}', flush=True)
                last = t
            time.sleep(a.touch_every if not b.lock else 1.0)
    except KeyboardInterrupt:
        pass
    finally:
        b.free()
        print('ballast let go', flush=True)


if __name__ == '__main__':
    main()
