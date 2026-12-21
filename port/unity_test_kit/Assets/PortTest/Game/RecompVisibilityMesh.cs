using System;
using System.Globalization;
using System.Reflection;
using System.Text;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.XR;

namespace PortTest
{
    // PORT (port/REPAIRS.md #578) - NOT recovered code: URP's post-processing covers each eye's whole picture instead of
    // only the runtime's lens mesh (the visible mesh).
    //
    // The reports (2026-12-19 and 2026-12-20, PS VR2 on SteamVR 2.19.7, an RTX 5060 and an RX 9070 XT): the right eye
    // black, the left eye stuck and flashing, the desktop window (it mirrors the right eye) black. A player's probe read
    // the two XR passes: the left with no occlusion mesh and no visible mesh, the right with both. URP 17.3 draws its uber
    // post (and its final post when there is one) through the visible mesh of an eye whose XR pass carries one
    // (XRPass.hasValidVisibleMesh, PostProcessPassRenderGraph, shader passes UberPostXR and FinalPostXR), and with a
    // full-screen triangle otherwise. With that draw turned off the player saw the game in both eyes. Why the mesh draw
    // leaves that eye black is not known. The two passes are in our build (compiled with the player, not the Quest's).
    //
    // What this changes: URP Core's XRSystem.SetUseVisibilityMesh(false), at boot, before the first XR frame. The flag
    // gates the post-processing draw and nothing else (XRPass.hasValidVisibleMesh is its only reader). The occlusion mesh
    // (the hidden area URP fills before the opaque objects) is a separate path and stays on. Inside the lens the picture
    // is the same. The post-processing pass also shades the eye outside the lens, which the headset never shows (SteamVR
    // gives 22 percent of a PS VR2 eye as hidden area). Nothing in URP or the game sets the flag back.
    // If the internal method is not found, XRSRPSettings.useVisibilityMesh (public, it only acts while XR is on) is set
    // once XR is on.
    //   - -pcvr-visibility-mesh on: URP's own behaviour, for a test.
    // Log: one line at boot. "[Recomp] XR eyes: ..." once the XR display has its passes, then on a change (read every 10 s,
    // at most 8 lines): each eye's size, MSAA, occlusion mesh and visible mesh vertices, the visible mesh's extent.
    // Play (Debug) also has it in its "XR display running" line.
    // RecompRuntime calls Boot once and Tick every frame.
    public static class RecompVisibilityMesh
    {
        public const string Switch = "-pcvr-visibility-mesh";
        const int MaxEyeLines = 8;

        /// <summary>False with -pcvr-visibility-mesh on (URP's lens mesh is kept).</summary>
        public static bool Enabled { get; private set; } = true;

        /// <summary>True once URP's flag is off.</summary>
        public static bool Applied { get; private set; }

        /// <summary>The boot line's outcome, for the Play (Debug) header.</summary>
        public static string State { get; private set; } = "not started";

        /// <summary>The last per-eye text logged (null until the display has its passes).</summary>
        public static string LastEyes { get; private set; }

        static bool fallbackPending;
        static float nextEyes;
        static int eyeLines;

        /// <summary>-pcvr-visibility-mesh on (case-insensitive) keeps URP's lens mesh. Anything else or nothing: off.</summary>
        public static bool ParseSwitch(string[] args)
        {
            if (args == null) return true;
            for (int i = 0; i < args.Length - 1; i++)
                if (string.Equals(args[i], Switch, StringComparison.OrdinalIgnoreCase))
                    return !string.Equals((args[i + 1] ?? "").Trim(), "on", StringComparison.OrdinalIgnoreCase);
            return true;
        }

        public static void Boot()
        {
            Enabled = ParseSwitch(Environment.GetCommandLineArgs());
            if (!Enabled)
            {
                State = $"on, URP's own ({Switch} on)";
                Debug.Log($"[Recomp] XR visibility mesh: {State}");
                return;
            }
            string why = SetInternal(false);
            if (why == null)
            {
                Applied = true;
                State = "off, post-processing covers each eye's whole picture";
                Debug.Log($"[Recomp] XR visibility mesh: {State} ({Switch} on keeps URP's lens mesh)");
                return;
            }
            fallbackPending = true;
            State = "off once XR is on (" + why + ")";
            Debug.Log($"[Recomp] XR visibility mesh: URP's internal switch not usable ({why}), set through XRSRPSettings once XR is on");
        }

        public static void Tick()
        {
            if (fallbackPending && XRSettings.enabled)
            {
                fallbackPending = false;
                try
                {
                    XRSRPSettings.useVisibilityMesh = false;
                    Applied = !XRSRPSettings.useVisibilityMesh;
                    State = Applied ? "off through XRSRPSettings" : "XRSRPSettings did not take it, URP's lens mesh stays";
                }
                catch (Exception e)
                {
                    State = "XRSRPSettings failed: " + e.GetType().Name + ", URP's lens mesh stays";
                }
                Debug.Log("[Recomp] XR visibility mesh: " + State);
            }
            if (eyeLines >= MaxEyeLines || Time.realtimeSinceStartup < nextEyes) return;
            nextEyes = Time.realtimeSinceStartup + (LastEyes == null ? 1f : 10f);   // each second until the first line, then each 10 s
            if (RecompRuntime.ActiveDisplay() == null) return;
            string eyes = EyesText();
            if (eyes == null || eyes == LastEyes) return;
            LastEyes = eyes;
            eyeLines++;
            Debug.Log($"[Recomp] XR eyes: {eyes} | lens mesh in post-processing {(Applied ? "off" : "on")}");
        }

        // XRSystem.SetUseVisibilityMesh(bool) and GetUseVisibilityMesh() in Unity.RenderPipelines.Core.Runtime (internal).
        // Null when set and read back, else why not.
        public static string SetInternal(bool value)
        {
            try
            {
                var t = typeof(XRSRPSettings).Assembly.GetType("UnityEngine.Experimental.Rendering.XRSystem", false);
                if (t == null) return "XRSystem not found";
                const BindingFlags F = BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;
                var set = t.GetMethod("SetUseVisibilityMesh", F, null, new[] { typeof(bool) }, null);
                var get = t.GetMethod("GetUseVisibilityMesh", F, null, Type.EmptyTypes, null);
                if (set == null || get == null) return "SetUseVisibilityMesh or GetUseVisibilityMesh not found";
                set.Invoke(null, new object[] { value });
                return (bool)get.Invoke(null, null) == value ? null : "the value did not change";
            }
            catch (Exception e)
            {
                return e.GetType().Name + ": " + e.Message;
            }
        }

        // Play (Debug)'s header line
        public static string HeaderText()
        {
            bool? now = ReadInternal();
            return $"{State}, URP's flag now {(now == null ? "not readable" : now.Value ? "on" : "off")}";
        }

        // URP's flag as XRSystem holds it, null when it cannot be read
        public static bool? ReadInternal()
        {
            try
            {
                var t = typeof(XRSRPSettings).Assembly.GetType("UnityEngine.Experimental.Rendering.XRSystem", false);
                var get = t?.GetMethod("GetUseVisibilityMesh", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic, null, Type.EmptyTypes, null);
                return get == null ? (bool?)null : (bool)get.Invoke(null, null);
            }
            catch (Exception)
            {
                return null;
            }
        }

        // each eye of the running XR display: "eye 0 1564x1596 msaa 1 occlusion mesh 52 visible mesh none, eye 1 ...".
        // Null while the display has no passes. The meshes need a camera that renders to the headset.
        public static string EyesText()
        {
            try
            {
                var d = RecompRuntime.ActiveDisplay();
                if (d == null) return "no XR display";
                int passes = d.GetRenderPassCount();
                if (passes <= 0) return null;
                var cam = XrCamera();
                var sb = new StringBuilder();
                int eye = 0;
                for (int i = 0; i < passes; i++)
                {
                    d.GetRenderPass(i, out var rp);
                    var desc = rp.renderTargetDesc;
                    int views = rp.GetRenderParameterCount();
                    for (int j = 0; j < views; j++, eye++)
                    {
                        if (sb.Length > 0) sb.Append(", ");
                        sb.Append("eye ").Append(eye.ToString(CultureInfo.InvariantCulture))
                          .Append(passes > 1 || views > 1 ? $" (pass {i} view {j})" : "")
                          .Append(' ').Append(desc.width).Append('x').Append(desc.height).Append(" msaa ").Append(desc.msaaSamples);
                        if (cam == null) { sb.Append(" meshes not read (no headset camera)"); continue; }
                        rp.GetRenderParameter(cam, j, out var p);
                        sb.Append(" occlusion mesh ").Append(Verts(p.occlusionMesh)).Append(" visible mesh ").Append(Verts(p.visibleMesh));
                        if (p.visibleMesh != null && p.visibleMesh.vertexCount > 0) sb.Append(' ').Append(Span(p.visibleMesh.bounds));
                    }
                }
                sb.Append(" | occlusion mesh in use ").Append(XRSettings.useOcclusionMesh ? "yes" : "no");
                return sb.ToString();
            }
            catch (Exception e)
            {
                return "not read: " + e.GetType().Name;
            }
        }

        static string Verts(Mesh m) => m == null ? "none" : m.vertexCount.ToString(CultureInfo.InvariantCulture);

        // the visible mesh's extent: URP reads its x and y as 0 to 1 across the eye
        static string Span(Bounds b) => string.Format(CultureInfo.InvariantCulture, "(x {0:0.00} to {1:0.00}, y {2:0.00} to {3:0.00})", b.min.x, b.max.x, b.min.y, b.max.y);

        static Camera XrCamera()
        {
            var main = Camera.main;
            if (main != null && main.isActiveAndEnabled && main.stereoEnabled) return main;
            foreach (var c in Camera.allCameras)
                if (c != null && c.stereoEnabled && c.targetTexture == null) return c;
            return null;
        }
    }
}
