using System;
using Footlong;
using UnityEngine;

namespace PortTest
{
    // The spasfeed probe's display rate, held: after every Update (execution order last) the physics step and the
    // deltaTime cap of a `display` Hz headset are applied again, so the next frame's Time.deltaTime is capped as the game
    // caps it in a headset (TimeManager sets fixedDeltaTime to 1/refresh and maximumDeltaTime to twice that). Something
    // on the desktop rig puts the monitor's step back every frame; `resets` counts the frames where it was found changed.
    [DefaultExecutionOrder(32000)]
    public sealed class SpasFeedRateHold : MonoBehaviour
    {
        public int display;
        public int resets;
        public int fixedSteps;

        static readonly System.Reflection.PropertyInfo FixedUnscaled = typeof(TimeManager).GetProperty("FixedUnscaledDeltaTime",
            System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static);

        public static void SetFixedUnscaled(float v) => FixedUnscaled.SetValue(null, v);

        void FixedUpdate() { fixedSteps++; }

        void LateUpdate() { Apply(); }

        public void Apply()
        {
            if (display <= 0) return;
            float step = 1f / display, fixedWant = TimeManager.GameTimeScale * step;
            try
            {
                if (Mathf.Abs(Time.fixedDeltaTime - fixedWant) > 1e-6f || Mathf.Abs(Time.maximumDeltaTime - 2f * fixedWant) > 1e-6f || Mathf.Abs(TimeManager.FixedUnscaledDeltaTime - step) > 1e-6f) resets++;
                SetFixedUnscaled(step);
                Time.fixedDeltaTime = fixedWant;
                Time.maximumDeltaTime = 2f * fixedWant;
            }
            catch (Exception) { }
        }
    }
}
