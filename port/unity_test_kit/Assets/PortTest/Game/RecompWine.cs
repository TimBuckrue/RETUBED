using System;
using System.Runtime.InteropServices;
using UnityEngine;

namespace PortTest
{
    // PORT (port/REPAIRS.md #579) - NOT recovered code: whether the game runs under Wine or Proton (Linux, Steam Deck).
    // Wine's ntdll.dll exports wine_get_version; Windows' does not. Read once, the first time it is asked, the same way
    // the launcher's rl_play.wine() reads it, so it holds however the game was started (Steam, the launcher, the
    // headset script). On Windows GetProcAddress finds nothing and nothing else is called.
    public static class RecompWine
    {
        static bool read, testing;
        static string version, testVersion;

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
        static extern IntPtr GetModuleHandleW(string name);

        [DllImport("kernel32.dll", CharSet = CharSet.Ansi, ExactSpelling = true)]
        static extern IntPtr GetProcAddress(IntPtr module, string name);

        [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
        delegate IntPtr VersionFn();

        /// <summary>Wine's version under Wine or Proton ("?" when it could not be read), null on Windows.</summary>
        public static string Version
        {
            get
            {
                if (testing) return testVersion;
                if (!read) { read = true; version = Detect(); }
                return version;
            }
        }

        /// <summary>The game runs under Wine or Proton.</summary>
        public static bool Running => Version != null;

        /// <summary>Probe seam: answer as if under Wine with this version (null: as on Windows) until Clear.</summary>
        public static void SetTest(string wineVersion) { testing = true; testVersion = wineVersion; }

        public static void ClearTest() { testing = false; testVersion = null; }

        static string Detect()
        {
            try
            {
                if (Application.platform != RuntimePlatform.WindowsPlayer && Application.platform != RuntimePlatform.WindowsEditor) return null;
                IntPtr ntdll = GetModuleHandleW("ntdll.dll");
                if (ntdll == IntPtr.Zero) return null;
                IntPtr f = GetProcAddress(ntdll, "wine_get_version");
                if (f == IntPtr.Zero) return null;
                try
                {
                    IntPtr s = Marshal.GetDelegateForFunctionPointer<VersionFn>(f)();
                    string v = s == IntPtr.Zero ? null : Marshal.PtrToStringAnsi(s);
                    return string.IsNullOrEmpty(v) ? "?" : v.Trim();
                }
                catch (Exception)
                {
                    return "?";   // the export is there: Wine, its version unread
                }
            }
            catch (Exception)
            {
                return null;
            }
        }
    }
}
