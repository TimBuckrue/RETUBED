"""Check retubed_xr_layer.dll under the real OpenXR loader (the game's openxr_loader.dll), with the stand-in runtime.

  python -I loader_check.py <build folder> <openxr_loader.dll> refuse|passthrough

Run by build_xr_layer.py --check, which sets this process's environment (never the machine's): XR_RUNTIME_JSON names
the stand-in runtime in the build folder, XR_API_LAYER_PATH and XR_ENABLE_API_LAYERS name the layer the way the
launcher would. The script refuses to run if XR_RUNTIME_JSON names anything but the stand-in, so no real VR runtime or
headset is ever reached. It plays the plugin's calls: the detection pass's instance, the real Vulkan start's, and the
later XR Management instance.

  refuse       the layer as shipped
  passthrough  RETUBED_XR_LAYER_REFUSE_FIRST=0: the old pattern, which the stand-in runtime refuses
Prints PASS/FAIL lines; exit code 0 when all passed.
"""
import ctypes as C
import os
import sys

LAYER = 'XR_APILAYER_RETUBED_vulkan_start'


class ApiLayerProperties(C.Structure):
    _fields_ = [('type', C.c_int32), ('next', C.c_void_p), ('layerName', C.c_char * 256), ('specVersion', C.c_uint64),
                ('layerVersion', C.c_uint32), ('description', C.c_char * 256)]


class AppInfo(C.Structure):
    _fields_ = [('a', C.c_char * 128), ('av', C.c_uint32), ('e', C.c_char * 128), ('ev', C.c_uint32), ('api', C.c_uint64)]


class InstanceCreateInfo(C.Structure):
    _fields_ = [('type', C.c_int32), ('next', C.c_void_p), ('flags', C.c_uint64), ('app', AppInfo),
                ('layerCount', C.c_uint32), ('layers', C.c_void_p), ('extCount', C.c_uint32),
                ('exts', C.POINTER(C.c_char_p))]


class DeviceGetInfo(C.Structure):
    _fields_ = [('type', C.c_int32), ('next', C.c_void_p), ('systemId', C.c_uint64), ('vulkanInstance', C.c_void_p)]


CREATE_VK = C.CFUNCTYPE(C.c_int32, C.c_void_p, C.c_void_p, C.POINTER(C.c_void_p), C.POINTER(C.c_int32))
DEVICE2 = C.CFUNCTYPE(C.c_int32, C.c_void_p, C.c_void_p, C.POINTER(C.c_void_p))
failures = 0


def check(ok, what):
    global failures
    print(('PASS ' if ok else 'FAIL ') + what)
    failures += not ok


def main():
    if len(sys.argv) != 4 or sys.argv[3] not in ('refuse', 'passthrough'):
        print(__doc__)
        return 2
    build, loader_path, mode = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3]
    want_rt = os.path.normcase(os.path.join(build, 'standin', 'standin_runtime.json'))
    if os.path.normcase(os.path.abspath(os.environ.get('XR_RUNTIME_JSON', ''))) != want_rt:
        print('refused: XR_RUNTIME_JSON must name the stand-in runtime', want_rt)
        return 2
    # hold the stand-in runtime so its counters survive the loader's unloads
    rt = C.CDLL(os.path.join(build, 'standin', 'standin_runtime.dll'))
    counts = (C.c_int * 4)()

    def rt_counts():
        rt.standin_counts(counts)
        return list(counts)

    xr = C.CDLL(loader_path)
    xr.xrEnumerateApiLayerProperties.argtypes = [C.c_uint32, C.POINTER(C.c_uint32), C.c_void_p]
    xr.xrCreateInstance.argtypes = [C.c_void_p, C.POINTER(C.c_void_p)]
    xr.xrDestroyInstance.argtypes = [C.c_void_p]
    xr.xrGetInstanceProcAddr.argtypes = [C.c_void_p, C.c_char_p, C.POINTER(C.c_void_p)]

    n = C.c_uint32()
    xr.xrEnumerateApiLayerProperties(0, C.byref(n), None)
    props = (ApiLayerProperties * n.value)(*[ApiLayerProperties(type=1) for _ in range(n.value)])
    xr.xrEnumerateApiLayerProperties(n.value, C.byref(n), props)
    names = [p.layerName.decode() for p in props]
    check(LAYER in names, 'the loader finds the layer through XR_API_LAYER_PATH (%s)' % ', '.join(names))

    exts = (C.c_char_p * 1)(b'XR_KHR_vulkan_enable2')

    def create():
        info = InstanceCreateInfo(type=3, app=AppInfo(a=b'loader_check', e=b'stand-in', api=1 << 48),
                                  extCount=1, exts=exts)
        h = C.c_void_p()
        r = xr.xrCreateInstance(C.byref(info), C.byref(h))
        return r, h.value

    def vulkan_calls(h):
        f = C.c_void_p()
        xr.xrGetInstanceProcAddr(h, b'xrCreateVulkanInstanceKHR', C.byref(f))
        vk, vr, pd = C.c_void_p(), C.c_int32(), C.c_void_p()
        CREATE_VK(f.value)(h, None, C.byref(vk), C.byref(vr))
        xr.xrGetInstanceProcAddr(h, b'xrGetVulkanGraphicsDevice2KHR', C.byref(f))
        gi = DeviceGetInfo(1000090000, None, 1, vk.value)
        return DEVICE2(f.value)(h, C.addressof(gi), C.byref(pd))

    # the detection pass: the plugin makes its instance, a Vulkan instance, and asks for the device
    r1, h = create()
    if mode == 'refuse':
        check(r1 == -51 and not h, 'detection pass: xrCreateInstance answered XR_ERROR_RUNTIME_UNAVAILABLE (%d)' % r1)
        check(rt_counts()[0] == 0, 'the runtime never saw the refused instance')
        r2, h = create()   # the real Vulkan start: the plugin tries again
        check(r2 == 0 and bool(h), 'real Vulkan start: xrCreateInstance passes (%d)' % r2)
        d = vulkan_calls(h)
        check(d == 0, 'the graphics device request is accepted (%d)' % d)
        c = rt_counts()
        check(c[0] == 1 and c[1] == 1 and c[2] == 0, 'the runtime saw one instance and one request, none refused %s' % c)
    else:
        check(r1 == 0 and bool(h), 'refusal off: the detection pass makes the instance (%d)' % r1)
        d1 = vulkan_calls(h)
        d2 = vulkan_calls(h)   # the real Vulkan start, a second Vulkan instance in the same OpenXR instance
        check(d1 == 0 and d2 == -2, 'refusal off: the second request is refused as on the affected runtime (%d, %d)' % (d1, d2))
    check(xr.xrDestroyInstance(h) == 0, 'the pre-init instance ends')
    # XR Management's own instance, later in the start: always passed through
    r3, h3 = create()
    check(r3 == 0 and vulkan_calls(h3) == 0, 'a later instance passes through untouched')
    xr.xrDestroyInstance(h3)
    print('%s: %d failure(s)' % (mode, failures))
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
