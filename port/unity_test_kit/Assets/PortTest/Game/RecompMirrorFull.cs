using System;
using System.Collections.Generic;
using System.Reflection;
using UnityEngine;
using UnityEngine.Experimental.Rendering;
using UnityEngine.Rendering;
using UnityEngine.XR;

namespace PortTest
{
    // MIRROR VIEW: what the desktop window shows of one eye's picture while no spectator camera is on.
    //   Cropped  the window filled, with all of the eye's picture from side to side: the top and bottom are cut to
    //            the window's shape, about the height the build's own mirror is centered on (the default)
    //   Full     all of the eye's picture, top to bottom, with black bars at the sides where the window is wider
    // (user, 2027-01-01. A window narrower than the eye's picture shows all of it in both, with bars above and below.)
    //
    // The build's own mirror (RecompRuntime, "XR MIRROR") shows less than either: the provider's blit for LeftEye /
    // RightEye reads a part of the eye texture that has the window's shape (measured on a 16:9 window: 77 to 89 % of
    // the width and 41 to 49 % of the height).
    //
    // So the preferred mirror blit mode is None (RecompRuntime.DesiredMirrorMode), the render pipeline draws no mirror,
    // and this class draws it at the end of the frame's rendering: the same eye texture and slice the provider names for
    // the chosen eye, with the render pipeline's own mirror material, into the window. No extra camera and no second
    // render of the scene.
    //
    // It steps aside, and the build's own mirror shows, when the pipeline's mirror material is not found, the provider
    // gives no usable blit (none for 180 frames in a row included), or the window is an HDR surface (the pipeline's
    // mirror converts colors there, which this does not). Not drawn while the spectator camera is on (it owns the
    // window) or with no XR display running.
    public static class RecompMirrorFull
    {
        static readonly int SourceTex = Shader.PropertyToID("_SourceTex"), SourceTexArraySlice = Shader.PropertyToID("_SourceTexArraySlice"),
                            ScaleBias = Shader.PropertyToID("_ScaleBias"), ScaleBiasRt = Shader.PropertyToID("_ScaleBiasRt"),
                            SRGBRead = Shader.PropertyToID("_SRGBRead"), SRGBWrite = Shader.PropertyToID("_SRGBWrite");

        static bool hooked, looked, failed, said;
        static Material material;
        static MaterialPropertyBlock props;
        static string lastShown;
        // frames in a row the provider gave no blit for the eye: after MissLimit of them Cropped shows, not a stale window
        const int MissLimit = 180;
        static int misses;

        /// <summary>frames this class drew the mirror (for probes)</summary>
        public static int Drawn { get; private set; }
        /// <summary>the part of the window the eye's picture took in the last draw, 0 to 1: x, y, width, height</summary>
        public static Rect LastDest { get; private set; }

        /// <summary>why this class does not draw the mirror here, or null</summary>
        public static string Unusable { get; private set; }

        static Material Material()
        {
            if (looked) return material;
            looked = true;
            try
            {
                var f = typeof(XRSystem).GetField("s_MirrorViewMaterial", BindingFlags.Static | BindingFlags.NonPublic);
                material = f != null ? f.GetValue(null) as Material : null;
                // the pipeline makes it when it starts XR: looked for again until it is there
                if (material == null) looked = false;
            }
            catch (Exception e)
            {
                Fail("the render pipeline's mirror material could not be read (" + e.GetType().Name + ")");
            }
            return material;
        }

        static void Fail(string why)
        {
            failed = true;
            Unusable = why;
            Debug.Log("[Recomp] mirror: Mirror View is not drawn by RETUBED, the build's own mirror shows: " + why);
        }

        /// <summary>true while this class draws the mirror: it can, and no spectator camera owns the window</summary>
        public static bool Active
        {
            get
            {
                if (failed) return false;
                var spectator = RecompSpectatorCamera.Instance;
                if (spectator != null && spectator.Camera != null && spectator.Active) return false;
                if (HDROutputSettings.main != null && HDROutputSettings.main.active) return false;
                return Material() != null;
            }
        }

        public static void Hook()
        {
            if (hooked) return;
            hooked = true;
            RenderPipelineManager.endContextRendering += End;
        }

        /// <summary>the eye picture's place in a window: as large as fits, centered (0 to 1 of the window)</summary>
        public static Rect Fit(float pictureAspect, float windowAspect)
        {
            if (!(pictureAspect > 0f) || !(windowAspect > 0f)) return new Rect(0f, 0f, 1f, 1f);
            if (pictureAspect < windowAspect)
            {
                float w = pictureAspect / windowAspect;
                return new Rect((1f - w) * 0.5f, 0f, w, 1f);
            }
            float h = windowAspect / pictureAspect;
            return new Rect(0f, (1f - h) * 0.5f, 1f, h);
        }

        /// <summary>
        /// Cropped: the part of the eye's picture that fills a window with all of its width (x, y, width, height, 0 to 1 of
        /// the picture), its height centered on centerY and kept inside the picture. A window narrower than the picture
        /// takes all of it (Fit then places it)
        /// </summary>
        public static Rect CropToWidth(float pictureAspect, float windowAspect, float centerY)
        {
            if (!(pictureAspect > 0f) || !(windowAspect > pictureAspect)) return new Rect(0f, 0f, 1f, 1f);
            float h = pictureAspect / windowAspect;
            if (float.IsNaN(centerY)) centerY = 0.5f;
            return new Rect(0f, Mathf.Clamp(centerY - h * 0.5f, 0f, 1f - h), 1f, h);
        }

        static void End(ScriptableRenderContext context, List<Camera> cameras)
        {
            try
            {
                if (!Active) return;
                // only the frame's own rendering of the headset's picture: not a probe's or a preview's camera.Render()
                bool headset = false;
                for (int i = 0; i < cameras.Count; i++)
                {
                    var c = cameras[i];
                    if (c != null && c.cameraType == CameraType.Game && c.targetTexture == null && c.stereoEnabled) { headset = true; break; }
                }
                if (!headset) return;
                var d = RecompRuntime.ActiveDisplay();
                if (d == null) return;
                int mode = RecompRuntime.DisplayedMirrorEye == (int)RecompSettings.MirrorEye.Left ? XRMirrorViewBlitMode.LeftEye : XRMirrorViewBlitMode.RightEye;
                if (!d.GetMirrorViewBlitDesc(null, out var desc, mode))
                {
                    // no picture yet this frame: fine at a start, a fault when it stays
                    if (++misses >= MissLimit) Fail("the VR runtime's plug-in gave no eye picture for " + MissLimit + " frames");
                    return;
                }
                misses = 0;
                if (desc.nativeBlitAvailable || desc.blitParamsCount < 1) { Fail("the VR runtime's plug-in draws its mirror itself"); return; }
                desc.GetBlitParameter(0, out var p);
                var tex = p.srcTex;
                if (tex == null || tex.width <= 0 || tex.height <= 0 || Screen.width <= 0 || Screen.height <= 0) return;
                if (p.srcHdrEncoded) { Fail("the eye's picture is HDR encoded"); return; }

                float picture = (float)tex.width / tex.height, window = (float)Screen.width / Screen.height;
                bool cropped = RecompSettings.Current.mirrorView == (int)RecompSettings.MirrorView.Cropped;
                // Cropped keeps the height the build's own mirror looks at: the middle of the provider's own blit
                var src = cropped ? CropToWidth(picture, window, p.srcRect.y + p.srcRect.height * 0.5f) : new Rect(0f, 0f, 1f, 1f);
                var dest = Fit(picture * src.width / src.height, window);
                if (props == null) props = new MaterialPropertyBlock();
                props.Clear();
                // as the pipeline's own mirror: 8 bit textures without an sRGB format are read as sRGB in the shader
                bool manualRead = !tex.sRGB && (tex.graphicsFormat == GraphicsFormat.R8G8B8A8_UNorm || tex.graphicsFormat == GraphicsFormat.B8G8R8A8_UNorm);
                props.SetFloat(SRGBRead, manualRead ? 1f : 0f);
                props.SetFloat(SRGBWrite, QualitySettings.activeColorSpace == ColorSpace.Linear ? 0f : 1f);
                props.SetTexture(SourceTex, tex);
                props.SetVector(ScaleBias, new Vector4(src.width, src.height, src.x, src.y));
                props.SetVector(ScaleBiasRt, new Vector4(dest.width, dest.height, dest.x, dest.y));
                props.SetFloat(SourceTexArraySlice, p.srcTexArraySlice);

                var cmd = CommandBufferPool.Get("Recomp Mirror View");
                cmd.SetRenderTarget(new RenderTargetIdentifier(BuiltinRenderTextureType.CameraTarget));
                cmd.ClearRenderTarget(false, true, Color.black);
                bool flat = tex.dimension != TextureDimension.Tex2DArray;
                if (flat) cmd.EnableShaderKeyword("DISABLE_TEXTURE2D_X_ARRAY");
                cmd.DrawProcedural(Matrix4x4.identity, material, 0, MeshTopology.Quads, 4, 1, props);
                if (flat && TextureXR.useTexArray) cmd.DisableShaderKeyword("DISABLE_TEXTURE2D_X_ARRAY");
                context.ExecuteCommandBuffer(cmd);
                CommandBufferPool.Release(cmd);
                context.Submit();

                Drawn++;
                LastDest = dest;
                string shown = $"{(mode == XRMirrorViewBlitMode.LeftEye ? "Left" : "Right")} eye {tex.width}x{tex.height} slice {p.srcTexArraySlice} {(cropped ? "Cropped" : "Full")} part {src} in a {Screen.width}x{Screen.height} window at {dest}";
                if (!said || shown != lastShown)
                {
                    said = true;
                    lastShown = shown;
                    Debug.Log("[Recomp] mirror: Mirror View draws " + shown + " (the build's own blit reads " + p.srcRect + " of it)");
                }
            }
            catch (Exception e)
            {
                Debug.LogException(e);
                Fail("drawing it threw " + e.GetType().Name);
            }
        }
    }
}
