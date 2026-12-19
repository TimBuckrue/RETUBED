using System;
using System.Collections;
using System.Globalization;
using System.IO;
using System.Reflection;
using Footlong;
using UnityEngine;
using UnityEngine.Rendering.Universal;

namespace PortTest
{
    // PORT - NOT recovered code: a few pictures of the game's view in a Play (Debug) session (RecompDebugLog).
    //
    // Why: a player report (2026-12-18) that the game "does not launch" while every log showed the save slot screen up
    // and running. Numbers could not say what was in front of the player. A picture does.
    //
    // What: a camera of its own at the player's head, 90 degrees tall and wider than the headset's view, drawn into a
    // 960 x 720 texture for one frame and saved as a JPG beside the debug log:
    //     <data>\logs\debug\debug_<stamp>_view1.jpg, _view2.jpg, ...
    // It is the scene as the game draws it from where the player's head is: the menus, the hands and controllers, the
    // level. It is not the headset's own picture: no lens, one eye's place, none of the VR runtime's own windows, and
    // nothing of the room.
    // When: 6 s after each scene's player is there; in a scene without a game mode (the start screen and the other
    // menu scenes) again every 30 s. At most 10 a session. Each costs one extra camera for one frame and a read-back
    // of the texture (a few milliseconds).
    // The camera is the kind the spectator camera is (RecompSpectatorCamera): no XR rendering, its own target, the
    // head camera's layers and renderer. It exists only for the frame of a picture.
    // Only with -recomp-debug: the component is added by RecompDebugLog.
    // Self-test: RecompDebugLogCheck (selftest.py's "debuglog" probe): a picture file with a JPG's first bytes.
    public sealed class RecompDebugView : MonoBehaviour
    {
        public const int Width = 960, Height = 720, Most = 10;
        public const float Fov = 90f, FirstAfter = 6f, Every = 30f;

        public static int Taken { get; private set; }
        public static string LastFile { get; private set; } = "";
        public static string LastError { get; private set; } = "";

        static readonly FieldInfo rendererIndexField = typeof(UniversalAdditionalCameraData).GetField("m_RendererIndex", BindingFlags.NonPublic | BindingFlags.Instance);

        Camera head;
        float nextAt = -1f;
        bool busy;
        RenderTexture target;
        Texture2D read;

        static Camera HeadCamera()
        {
            var p = RecompDebugLog.PlayerNow;
            if (p != null && p.Head != null && p.Head.TryGetComponent(out Camera c) && c.isActiveAndEnabled) return c;
            return null;
        }

        static bool MenuScene()
        {
            string m = RecompDebugLog.Mode;
            return string.IsNullOrEmpty(m) || m == "-" || m.StartsWith("none", StringComparison.Ordinal) || m.StartsWith("no ", StringComparison.Ordinal);
        }

        void Update()
        {
            if (busy || Taken >= Most) return;
            Camera h;
            try { h = HeadCamera(); } catch (Exception) { return; }
            if (h == null) return;
            float now = Time.unscaledTime;
            if (h != head) { head = h; nextAt = now + FirstAfter; }      // a new scene's player
            if (nextAt < 0f || now < nextAt) return;
            nextAt = MenuScene() ? now + Every : -1f;
            StartCoroutine(Take(h));
        }

        IEnumerator Take(Camera h)
        {
            busy = true;
            GameObject go = null;
            try
            {
                if (target == null) target = new RenderTexture(Width, Height, 24, RenderTextureFormat.ARGB32) { name = "Recomp.DebugView", antiAliasing = 1 };
                go = new GameObject("Recomp.DebugViewCamera");
                go.transform.SetPositionAndRotation(h.transform.position, h.transform.rotation);
                var cam = go.AddComponent<Camera>();
                cam.enabled = false;
                cam.stereoTargetEye = StereoTargetEyeMask.None;
                cam.cullingMask = h.cullingMask;
                cam.clearFlags = h.clearFlags;
                cam.backgroundColor = h.backgroundColor;
                cam.nearClipPlane = h.nearClipPlane;
                cam.farClipPlane = h.farClipPlane;
                cam.fieldOfView = Fov;
                cam.allowHDR = false;
                cam.allowMSAA = false;
                cam.useOcclusionCulling = false;
                cam.depth = h.depth - 1f;
                cam.targetTexture = target;
                var data = cam.GetUniversalAdditionalCameraData();
                data.renderType = CameraRenderType.Base;
                data.allowXRRendering = false;
                data.renderPostProcessing = false;
                data.renderShadows = false;
                // the head camera's own renderer (its features draw parts of the game's picture), as the spectator camera
                try
                {
                    if (rendererIndexField != null && h.TryGetComponent(out UniversalAdditionalCameraData hd)) data.SetRenderer((int)rendererIndexField.GetValue(hd));
                }
                catch (Exception) { }
                cam.enabled = true;
            }
            catch (Exception e)
            {
                LastError = e.GetType().Name + ": " + e.Message;
                RecompDebugLog.Event("view picture not taken: " + LastError);
                if (go != null) Destroy(go);
                busy = false;
                yield break;
            }
            yield return new WaitForEndOfFrame();
            try
            {
                var before = RenderTexture.active;
                RenderTexture.active = target;
                if (read == null) read = new Texture2D(Width, Height, TextureFormat.RGB24, false);
                read.ReadPixels(new Rect(0, 0, Width, Height), 0, 0, false);
                RenderTexture.active = before;
                byte[] jpg = read.EncodeToJPG(72);
                string path = PathOf(Taken + 1);
                File.WriteAllBytes(path, jpg);
                Taken++;
                LastFile = path;
                var t = h != null ? h.transform : go.transform;
                RecompDebugLog.Event(string.Format(CultureInfo.InvariantCulture,
                    "view picture {0}: {1} ({2} KB): the scene from the player's head at ({3:0.00}, {4:0.00}, {5:0.00}), looking {6:0} deg yaw and {7:0} deg {8}, {9:0} degrees tall",
                    Taken, Path.GetFileName(path), jpg.Length / 1024, t.position.x, t.position.y, t.position.z,
                    t.eulerAngles.y, Mathf.Abs(Mathf.DeltaAngle(0f, t.eulerAngles.x)), Mathf.DeltaAngle(0f, t.eulerAngles.x) > 0f ? "down" : "up", Fov));
            }
            catch (Exception e)
            {
                LastError = e.GetType().Name + ": " + e.Message;
                RecompDebugLog.Event("view picture not saved: " + LastError);
            }
            finally
            {
                if (go != null) Destroy(go);
                busy = false;
            }
        }

        /// <summary>debug_&lt;stamp&gt;_view&lt;n&gt;.jpg beside the debug log.</summary>
        public static string PathOf(int n)
        {
            string log = RecompDebugLog.FilePath ?? "debug.log";
            string stem = log.EndsWith(".log", StringComparison.OrdinalIgnoreCase) ? log.Substring(0, log.Length - 4) : log;
            return stem + "_view" + n.ToString(CultureInfo.InvariantCulture) + ".jpg";
        }

        void OnDestroy()
        {
            if (target != null) { target.Release(); Destroy(target); }
            if (read != null) Destroy(read);
        }
    }
}
