"""Stand-in check for retubed_xr_layer.dll: no game, no headset, no VR runtime.

  python -I standin_check.py <retubed_xr_layer.dll> fixed|unfixed|nonvulkan

This script plays the OpenXR loader (it loads the layer for each instance creation and unloads it when the creation
fails, as the loader does) and a stand-in runtime that follows the refusing runtime's rule: within one OpenXR instance
the graphics device may be asked only with the first Vulkan instance it was asked with; a different one gets
XR_ERROR_RUNTIME_FAILURE. It then makes the calls in the order the Windows player makes them (the plugin's hooked
Vulkan detection pass, the real Vulkan start, then XR Management's own instance) and checks what the runtime saw.

  fixed      the layer as shipped: every request accepted, one Vulkan instance per OpenXR instance
  unfixed    the caller sets RETUBED_XR_LAYER_REFUSE_FIRST=0: the old pattern, the second request refused
  nonvulkan  the first instance enables no Vulkan extension: passed through untouched

One mode per process (the layer's state is per process). Prints PASS/FAIL lines; exit code 0 when all passed.
"""
import ctypes as C
import os
import sys

XR_SUCCESS, XR_ERROR_RUNTIME_FAILURE, XR_ERROR_RUNTIME_UNAVAILABLE = 0, -2, -51
LAYER = b'XR_APILAYER_RETUBED_vulkan_start'

GIPA = C.CFUNCTYPE(C.c_int32, C.c_void_p, C.c_char_p, C.POINTER(C.c_void_p))
CREATE = C.CFUNCTYPE(C.c_int32, C.c_void_p, C.c_void_p, C.POINTER(C.c_void_p))
DESTROY = C.CFUNCTYPE(C.c_int32, C.c_void_p)
CREATE_VK = C.CFUNCTYPE(C.c_int32, C.c_void_p, C.c_void_p, C.POINTER(C.c_void_p), C.POINTER(C.c_int32))
DEVICE2 = C.CFUNCTYPE(C.c_int32, C.c_void_p, C.c_void_p, C.POINTER(C.c_void_p))


class NextInfo(C.Structure):
    pass


NextInfo._fields_ = [('structType', C.c_int32), ('structVersion', C.c_uint32), ('structSize', C.c_size_t),
                     ('layerName', C.c_char * 256), ('gipa', C.c_void_p), ('create', C.c_void_p),
                     ('next', C.POINTER(NextInfo))]


class CreateInfo(C.Structure):
    _fields_ = [('structType', C.c_int32), ('structVersion', C.c_uint32), ('structSize', C.c_size_t),
                ('loaderInstance', C.c_void_p), ('settings', C.c_char * 512), ('nextInfo', C.POINTER(NextInfo))]


class LoaderInfo(C.Structure):
    _fields_ = [('structType', C.c_int32), ('structVersion', C.c_uint32), ('structSize', C.c_size_t),
                ('minIf', C.c_uint32), ('maxIf', C.c_uint32), ('minApi', C.c_uint64), ('maxApi', C.c_uint64)]


class LayerRequest(C.Structure):
    _fields_ = [('structType', C.c_int32), ('structVersion', C.c_uint32), ('structSize', C.c_size_t),
                ('ifVersion', C.c_uint32), ('apiVersion', C.c_uint64), ('gipa', C.c_void_p), ('create', C.c_void_p)]


class AppInfo(C.Structure):
    _fields_ = [('a', C.c_char * 128), ('av', C.c_uint32), ('e', C.c_char * 128), ('ev', C.c_uint32), ('api', C.c_uint64)]


class InstanceCreateInfo(C.Structure):
    _fields_ = [('type', C.c_int32), ('next', C.c_void_p), ('flags', C.c_uint64), ('app', AppInfo),
                ('layerCount', C.c_uint32), ('layers', C.c_void_p), ('extCount', C.c_uint32),
                ('exts', C.POINTER(C.c_char_p))]


class DeviceGetInfo(C.Structure):
    _fields_ = [('type', C.c_int32), ('next', C.c_void_p), ('systemId', C.c_uint64), ('vulkanInstance', C.c_void_p)]


assert C.sizeof(AppInfo) == 272 and C.sizeof(NextInfo) == 296 and C.sizeof(CreateInfo) == 544


class StandInRuntime:
    """one bound Vulkan instance per OpenXR instance; a different one is refused"""

    def __init__(self):
        self.creates = self.asks = self.refusals = self.vk_seq = 0
        self.bound = {}
        self.fns = {b'xrDestroyInstance': DESTROY(self.destroy), b'xrCreateVulkanInstanceKHR': CREATE_VK(self.create_vk),
                    b'xrGetVulkanGraphicsDevice2KHR': DEVICE2(self.device2)}
        self.gipa_fn, self.create_fn = GIPA(self.gipa), CREATE(self.create)

    def create(self, info, ci, out):
        self.creates += 1
        h = 0x1000 + self.creates
        self.bound[h] = None
        out[0] = h
        return XR_SUCCESS

    def destroy(self, h):
        return XR_SUCCESS if self.bound.pop(h, 'missing') != 'missing' else -12

    def create_vk(self, h, ci, vk, vr):
        self.vk_seq += 1
        vk[0] = 0xA000 + 0x10 * self.vk_seq
        vr[0] = 0
        return XR_SUCCESS

    def device2(self, h, gi, pd):
        self.asks += 1
        vk = DeviceGetInfo.from_address(gi).vulkanInstance
        if self.bound.get(h) not in (None, vk):
            self.refusals += 1
            return XR_ERROR_RUNTIME_FAILURE
        self.bound[h] = vk
        pd[0] = vk + 1
        return XR_SUCCESS

    def gipa(self, h, name, fn):
        f = self.fns.get(name)
        fn[0] = C.cast(f, C.c_void_p).value if f else None
        return XR_SUCCESS if f else -7


class StandInLoader:
    def __init__(self, dll, runtime):
        self.dll, self.rt = os.path.abspath(dll), runtime
        self.k32 = C.WinDLL('kernel32', use_last_error=True)
        self.k32.LoadLibraryW.restype = C.c_void_p
        self.k32.LoadLibraryW.argtypes = [C.c_wchar_p]
        self.k32.GetModuleHandleW.restype = C.c_void_p
        self.k32.GetModuleHandleW.argtypes = [C.c_wchar_p]
        self.k32.GetProcAddress.restype = C.c_void_p
        self.k32.GetProcAddress.argtypes = [C.c_void_p, C.c_char_p]
        self.k32.FreeLibrary.argtypes = [C.c_void_p]
        self.lib = None

    def load(self):
        self.lib = self.k32.LoadLibraryW(self.dll)
        if not self.lib:
            raise OSError('LoadLibrary failed: %d' % C.get_last_error())
        neg = C.CFUNCTYPE(C.c_int32, C.POINTER(LoaderInfo), C.c_char_p, C.POINTER(LayerRequest))(
            self.k32.GetProcAddress(self.lib, b'xrNegotiateLoaderApiLayerInterface'))
        li = LoaderInfo(1, 1, C.sizeof(LoaderInfo), 1, 1, 1 << 48, (1 << 48) | (0x3ff << 32) | 0xfff)
        self.req = LayerRequest(2, 1, C.sizeof(LayerRequest))
        r = neg(C.byref(li), LAYER, C.byref(self.req))
        if r != XR_SUCCESS or not self.req.gipa or not self.req.create:
            raise OSError('negotiation failed: %d' % r)
        self.gipa = GIPA(self.req.gipa)
        self.create = CREATE(self.req.create)

    def unload(self):
        self.k32.FreeLibrary(self.lib)

    def still_loaded(self):
        return bool(self.k32.GetModuleHandleW(self.dll))

    def create_instance(self, vulkan):
        names = [b'XR_KHR_vulkan_enable2', b'XR_EXT_debug_utils'] if vulkan else [b'XR_KHR_D3D11_enable']
        self._exts = (C.c_char_p * len(names))(*names)
        info = InstanceCreateInfo(type=3, extCount=len(names), exts=self._exts)
        nxt = NextInfo(5, 1, C.sizeof(NextInfo), b'runtime', C.cast(self.rt.gipa_fn, C.c_void_p).value,
                       C.cast(self.rt.create_fn, C.c_void_p).value, None)
        ci = CreateInfo(4, 1, C.sizeof(CreateInfo), None, b'', C.pointer(nxt))
        out = C.c_void_p()
        r = self.create(C.addressof(info), C.addressof(ci), C.byref(out))
        return r, out.value

    def fn(self, h, name, proto):
        p = C.c_void_p()
        r = self.gipa(h, name, C.byref(p))
        return proto(p.value) if r == XR_SUCCESS and p.value else None


failures = 0


def check(ok, what):
    global failures
    print(('PASS ' if ok else 'FAIL ') + what)
    failures += not ok


def main():
    if len(sys.argv) != 3 or sys.argv[2] not in ('fixed', 'unfixed', 'nonvulkan'):
        print(__doc__)
        return 2
    mode = sys.argv[2]
    rt = StandInRuntime()
    ld = StandInLoader(sys.argv[1], rt)
    state = {'xr': None}

    def vulkan_pass(vulkan=True):
        """one hooked Vulkan start: the OpenXR instance if there is none yet, then the Vulkan instance through the
        runtime and the graphics device request. Returns the request's result, or 'no-xr' when the pass ran without
        OpenXR (the instance was refused)."""
        if not state['xr']:
            ld.load()
            r, h = ld.create_instance(vulkan)
            if r != XR_SUCCESS:
                ld.unload()       # the loader drops the layers of an instance it could not make
                return 'no-xr', r
            state['xr'] = h
        h = state['xr']
        vk, vr, pd = C.c_void_p(), C.c_int32(), C.c_void_p()
        ld.fn(h, b'xrCreateVulkanInstanceKHR', CREATE_VK)(h, None, C.byref(vk), C.byref(vr))
        gi = DeviceGetInfo(0, None, 1, vk.value)
        return ld.fn(h, b'xrGetVulkanGraphicsDevice2KHR', DEVICE2)(h, C.addressof(gi), C.byref(pd)), XR_SUCCESS

    p1, c1 = vulkan_pass(mode != 'nonvulkan')   # Unity's Vulkan detection pass
    pinned = ld.still_loaded()
    p2, _ = vulkan_pass(mode != 'nonvulkan')    # the real Vulkan start
    creates = rt.creates
    if mode == 'fixed':
        check(p1 == 'no-xr' and c1 == XR_ERROR_RUNTIME_UNAVAILABLE,
              'detection pass: the first OpenXR instance is refused (XR_ERROR_RUNTIME_UNAVAILABLE), the pass runs without OpenXR')
        check(pinned, 'the layer stays loaded after the loader lets go of it (pinned), so the refusal happens once')
        check(p2 == XR_SUCCESS, 'real Vulkan start: the graphics device request is accepted')
        check(creates == 1, 'the runtime saw one OpenXR instance before XR Management\'s')
        check(rt.asks == 1 and rt.refusals == 0, 'the runtime was asked once, with one Vulkan instance')
    elif mode == 'unfixed':
        check(p1 == XR_SUCCESS, 'refusal off: the detection pass reaches the runtime and is accepted')
        check(p2 == XR_ERROR_RUNTIME_FAILURE, 'refusal off: the stand-in runtime refuses the second Vulkan instance')
        check(rt.asks == 2 and rt.refusals == 1, 'the old pattern is reproduced: two requests, the second refused')
    else:
        # (the stand-in's Vulkan calls stand in for whatever that start does; only the instance creation matters here)
        check(p1 == XR_SUCCESS, 'no Vulkan extension: the first instance passes through, nothing refused')
        check(creates == 1, 'the runtime saw the first instance')
    # the pre-init instance ends; XR Management makes its own, which always passes through
    h = state['xr']
    if h:
        d = ld.fn(h, b'xrDestroyInstance', DESTROY)
        check(d is not None and d(h) == XR_SUCCESS, 'xrDestroyInstance passes through')
        state['xr'] = None
        ld.unload()
    if mode != 'unfixed':
        asks = rt.asks
        p3, _ = vulkan_pass(True)
        check(p3 == XR_SUCCESS and rt.asks == asks + 1, 'a later OpenXR instance passes through untouched')
    print('%s: %d failure(s)' % (mode, failures))
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
