using System;
using Footlong;
using UnityEngine;

namespace PortTest
{
    // The pause held off for every automated probe run. The game pauses when its window loses focus
    // (Pause.OnApplicationFocus(false): timeScale 0; the hands of the desktop rig take hold of nothing, timers on scaled
    // time stop), and an automated run loses focus whenever another window takes it: a second game window of
    // selftest.py --jobs, or a person working on the same desktop. Probes that hold their own pause off did it each in
    // its own way and from different moments, and the game clears Pause.BlockPauseUnpause at the end of every scene load,
    // so hand-driven steps still failed now and then.
    //
    // Installed in an automated run (-porttest-auto) once the first scene is up: every frame, after the game's own
    // updates, an active pause is lifted (Pause.ForceUnpauseGame) and logged with a count, and Pause.BlockPauseUnpause is
    // set again. Left out when the run tests the pause itself: -porttest-focuspause, -porttest-allow-pause, or any
    // switch ending in -allowpause (the older probes' own exemptions, e.g. -porttest-withdraw-allowpause). The kit's
    // probes (NewBuildProbe) ensure it is installed whenever they run.
    // Logs "[PortTest] pausehold: on" once and "[PortTest] pausehold: the game was paused (window focus): unpaused (N)".
    public sealed class ProbePauseHold : MonoBehaviour
    {
        static ProbePauseHold instance;
        int unpauses;

        public static bool Exempt()
        {
            foreach (var a in Environment.GetCommandLineArgs())
            {
                if (a == null) continue;
                var l = a.ToLowerInvariant();
                if (l == "-porttest-focuspause" || l == "-porttest-allow-pause" || (l.StartsWith("-porttest-") && l.EndsWith("-allowpause"))) return true;
            }
            return false;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-auto") < 0) return;
            Ensure();
        }

        /// <summary>Installs the hold unless the run is exempt; true when it is on.</summary>
        public static bool Ensure()
        {
            if (instance != null) return true;
            if (Exempt()) { Debug.Log("[PortTest] pausehold: off (the run tests the pause, or asked to allow it)"); return false; }
            var go = new GameObject("PortTest.ProbePauseHold");
            DontDestroyOnLoad(go);
            instance = go.AddComponent<ProbePauseHold>();
            Debug.Log("[PortTest] pausehold: on");
            return true;
        }

        void LateUpdate()
        {
            try
            {
                if (Pause.IsPaused)
                {
                    Pause.BlockPauseUnpause = false;
                    Pause.ForceUnpauseGame();
                    unpauses++;
                    Debug.Log($"[PortTest] pausehold: the game was paused (window focus): unpaused ({unpauses})");
                }
                Pause.BlockPauseUnpause = true;
            }
            catch (Exception) { }
        }
    }
}
