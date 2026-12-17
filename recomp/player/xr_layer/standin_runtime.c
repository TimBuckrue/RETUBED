/* Stand-in OpenXR runtime for checking retubed_xr_layer.dll under the real OpenXR loader, without a headset or a VR
   runtime. Built by build_xr_layer.py next to the layer; used only by loader_check.py through XR_RUNTIME_JSON in that
   check's own environment. It never draws, never opens a device, and follows the refusing runtime's rule: within one
   OpenXR instance the graphics device may be asked only with the first Vulkan instance it was asked with.
   standin_counts(int out[4]) reports: instances created, graphics device requests, refusals, live instances. */

typedef signed int int32_t;
typedef unsigned int uint32_t;
typedef unsigned long long uint64_t;
typedef unsigned long long uintptr_t;
typedef unsigned long long size_t;
typedef int32_t XrResult;
typedef uint64_t XrVersion;
typedef struct XrInstance_T *XrInstance;
typedef void *VkHandle;
typedef void (*PFN_xrVoidFunction)(void);
typedef XrResult (*PFN_xrGetInstanceProcAddr)(XrInstance, const char *, PFN_xrVoidFunction *);

void *memset(void *d, int c, size_t n);
#pragma intrinsic(memset)
#pragma function(memset)
void *memset(void *d, int c, size_t n)
{
    unsigned char *p = (unsigned char *)d;
    while (n--) *p++ = (unsigned char)c;
    return d;
}
static int str_eq(const char *a, const char *b)
{
    while (*a && *a == *b) a++, b++;
    return *a == *b;
}
static void str_copy(char *d, const char *s, size_t cap)
{
    size_t i = 0;
    for (; s[i] && i + 1 < cap; i++) d[i] = s[i];
    d[i] = 0;
}
int __stdcall DllEntry(void *m, unsigned long r, void *x)
{
    (void)m; (void)r; (void)x;
    return 1;
}

typedef struct { int32_t type; void *next; char extensionName[128]; uint32_t extensionVersion; } XrExtensionProperties;
typedef struct { int32_t type; void *next; XrVersion runtimeVersion; char runtimeName[128]; } XrInstanceProperties;
typedef struct { int32_t type; const void *next; uint64_t systemId; VkHandle vulkanInstance; } DeviceGetInfo;
typedef struct {
    int32_t structType; uint32_t structVersion; size_t structSize;
    uint32_t minIf, maxIf; XrVersion minApi, maxApi;
} LoaderInfo;
typedef struct {
    int32_t structType; uint32_t structVersion; size_t structSize;
    uint32_t runtimeInterfaceVersion; XrVersion runtimeApiVersion; PFN_xrGetInstanceProcAddr getInstanceProcAddr;
} RuntimeRequest;

static const char *EXTS[] = {"XR_KHR_vulkan_enable2", "XR_KHR_vulkan_enable", "XR_EXT_debug_utils"};
static int g_creates, g_asks, g_refusals, g_seq;
static struct { XrInstance h; VkHandle bound; } g_inst[8];

static int slot(XrInstance h)
{
    for (int i = 0; i < 8; i++)
        if (h && g_inst[i].h == h) return i;
    return -1;
}

static XrResult rt_enum_exts(const char *layer, uint32_t cap, uint32_t *count, XrExtensionProperties *props)
{
    if (layer) return -14;   /* XR_ERROR_API_LAYER_NOT_PRESENT */
    *count = 3;
    if (!cap) return 0;
    if (cap < 3) return -11;
    for (int i = 0; i < 3; i++) {
        str_copy(props[i].extensionName, EXTS[i], sizeof props[i].extensionName);
        props[i].extensionVersion = 1;
    }
    return 0;
}

static XrResult rt_create(const void *info, XrInstance *out)
{
    (void)info;
    for (int i = 0; i < 8; i++)
        if (!g_inst[i].h) {
            g_creates++;
            g_inst[i].h = (XrInstance)(uintptr_t)(0x1000 + g_creates);
            g_inst[i].bound = 0;
            *out = g_inst[i].h;
            return 0;
        }
    return -10;
}

static XrResult rt_destroy(XrInstance h)
{
    int i = slot(h);
    if (i < 0) return -12;
    g_inst[i].h = 0;
    return 0;
}

static XrResult rt_props(XrInstance h, XrInstanceProperties *p)
{
    if (slot(h) < 0) return -12;
    p->runtimeVersion = (XrVersion)1 << 48;
    str_copy(p->runtimeName, "RETUBED stand-in runtime", sizeof p->runtimeName);
    return 0;
}

static XrResult rt_create_vk(XrInstance h, const void *ci, VkHandle *vk, int32_t *vr)
{
    (void)ci;
    if (slot(h) < 0) return -12;
    *vk = (VkHandle)(uintptr_t)(0xA000 + 0x10 * ++g_seq);
    *vr = 0;
    return 0;
}

static XrResult rt_device2(XrInstance h, const DeviceGetInfo *gi, VkHandle *pd)
{
    int i = slot(h);
    if (i < 0) return -12;
    g_asks++;
    if (g_inst[i].bound && g_inst[i].bound != gi->vulkanInstance) {
        g_refusals++;
        return -2;   /* XR_ERROR_RUNTIME_FAILURE, as the refusing runtime answers */
    }
    g_inst[i].bound = gi->vulkanInstance;
    *pd = (VkHandle)((uintptr_t)gi->vulkanInstance + 1);
    return 0;
}

static XrResult rt_gipa(XrInstance h, const char *name, PFN_xrVoidFunction *fn)
{
    (void)h;
    static const struct { const char *n; PFN_xrVoidFunction f; } T[] = {
        {"xrGetInstanceProcAddr", (PFN_xrVoidFunction)rt_gipa},
        {"xrEnumerateInstanceExtensionProperties", (PFN_xrVoidFunction)rt_enum_exts},
        {"xrCreateInstance", (PFN_xrVoidFunction)rt_create},
        {"xrDestroyInstance", (PFN_xrVoidFunction)rt_destroy},
        {"xrGetInstanceProperties", (PFN_xrVoidFunction)rt_props},
        {"xrCreateVulkanInstanceKHR", (PFN_xrVoidFunction)rt_create_vk},
        {"xrGetVulkanGraphicsDevice2KHR", (PFN_xrVoidFunction)rt_device2},
    };
    for (int i = 0; i < (int)(sizeof T / sizeof T[0]); i++)
        if (str_eq(name, T[i].n)) { *fn = T[i].f; return 0; }
    *fn = 0;
    return -7;   /* XR_ERROR_FUNCTION_UNSUPPORTED */
}

__declspec(dllexport) XrResult xrNegotiateLoaderRuntimeInterface(const LoaderInfo *li, RuntimeRequest *rq)
{
    if (!li || !rq || li->structType != 1 || rq->structType != 3) return -6;
    rq->runtimeInterfaceVersion = 1;
    rq->runtimeApiVersion = (XrVersion)1 << 48;
    if (rq->runtimeApiVersion < li->minApi) rq->runtimeApiVersion = li->minApi;
    rq->getInstanceProcAddr = rt_gipa;
    return 0;
}

__declspec(dllexport) void standin_counts(int *out)
{
    int live = 0;
    for (int i = 0; i < 8; i++) live += g_inst[i].h != 0;
    out[0] = g_creates;
    out[1] = g_asks;
    out[2] = g_refusals;
    out[3] = live;
}
