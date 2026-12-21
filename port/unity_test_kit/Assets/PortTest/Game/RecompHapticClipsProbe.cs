using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using Footlong;
using Footlong.Content;
using Footlong.PortCompat;
using UnityEngine;

namespace PortTest
{
    // -porttest-hapticclips (Hub, desktop): RecompHapticClips (port/REPAIRS.md #571), the game's haptic clips played as
    // their amplitude envelope, with a recording back end (RecompHapticClips.TestSink) instead of the controllers.
    // The Quest oracle: the clip the Quest code plays (the firearm's own shot profile, read from the firearm) and its
    // envelope read from the clip's JSON by this probe's own parser (not the code under test); the clip's identity is
    // checked against the content (length and FNV-1a of its JSON, as HapticsProbe lists it).
    //   switch      -pcvr-haptic-clips off turns it off
    //   envelope    the renderer's 1 kHz table of the shot clip against the JSON's breakpoints
    //   shots       up to four firearms of different cartridges (by item name: M1911A1 .45 ACP, CoachGun12g 12 gauge,
    //               Blondie .22 LR, G17Gen3 9 mm, NagantM1877; loaded as ItemConfigSpawner loads a configuration),
    //               each taken in the right hand by the game's own grab (desktop rig) and fired by the trigger: the clip
    //               sent is the one the firearm's shot profile names, on the right hand only, and the impulses follow its
    //               envelope (each impulse's amplitude the envelope's mean over its window; the area received, each
    //               impulse held until the next, the clip's within 3 %), with no gap, to its end and; a clip requested
    //               after the shot on that hand (a hammer-fired firearm's hammer drop clip: Hammer calls OnDropped, which
    //               fires, then plays its drop clip) is heard instead while it runs, then the shot clip on its own
    //               timeline (the model checked impulse by impulse); each firearm's clip requests are logged;
    //               not past it; every cartridge plays the same clip, as on Quest (no cartridge scaling); the last
    //               firearm is let go 0.1 s after its shot and its clip still plays to the end (the Quest's runtime
    //               plays on the controller, not the item)
    //   burst       six shots' clips 0.1 s apart (the call Fire makes): the newest restarts at each shot, full strength
    //               between, the decay after the last
    //   both        a clip on both hands: the same impulses on each
    //   stop        StopHaptics stops both hands, nothing after; the application pausing stops too
    //   idle        nothing playing: no work per frame
    //   control     the hooks unset: the old fixed pulse (0.5 for 50 ms), nothing from the clip player
    //   frame rates the sender stepped on a made-up clock at 72, 90, 120, 144 fps (the desktop runs uncapped): each
    //               impulse within 0.02 of the envelope's mean until the next, the area the clip's within 3 %; and the
    //               hand-over (the shot clip, then the hammer clip in the same frame: the hammer clip heard to its end,
    //               then the shot clip): each impulse within 0.02 of the mean of what is heard over its interval, the
    //               area what is heard within 3 %
    //   variants    the checks above pin -pcvr-haptic-render amplitude and -pcvr-haptic-update frame; then on the made-up
    //               clock at 72 to 144 fps: frequency (each impulse's frequency within 1 Hz of what Touch Plus plays over
    //               its window: 55 + 145 x the envelope, a burst's 55 to 165 Hz weighted by amplitude); hold (fewer
    //               impulses, no gap, each within 0.06 of the mean over its hold, the area within 5 %); pcm through a
    //               recording sink at 2000 Hz (chunks appended without a gap a frame to 0.1 s ahead, to the clip's end,
    //               every sample within 0.02 of this probe's own model of the runtime's renderer; a hammer clip over the
    //               shot clip; a second shot replacing the queue from its start; a stop mid-stream); and pcm without the
    //               runtime's extension (this desktop) falling back to impulses with the frequency
    //   default     no -pcvr-haptic-render: simulated controllers through the game's input (ControllerProfiles.TestSource)
    //               and a made-up OpenXR system (RecompSenseThumb.SetTestSystem): Touch and Touch Plus render frequency,
    //               Index amplitude, a PS VR2 Sense presented as Touch amplitude; a given value forces every controller
    //   wine        (#579) this desktop is not Wine, the switch's three readings and the decision table, then Wine made up
    //               (RecompWine.SetTest) with the simulated controllers: a PS VR2 Sense under Wine gets the old fixed
    //               pulse with the hooks unset, -pcvr-haptic-clips on keeps the clips, Index and Touch under Wine and a
    //               Sense on Windows keep the clips, and the hooks are set again afterwards
    // Each firearm's hammer is cocked after the grab (SetHammerCocked, as ItemConfigSpawner does; set at spawn it was
    // found uncocked at the trigger on the exposed-hammer guns) and checked before the trigger is pulled; the trigger
    // is held until the shot (1.5 s at most). The let-go run comes last, with the first firearm that fired.
    // Logs "[PortTest] hapticclips: <check>: PASS|FAIL ..." and "[PortTest] hapticclips: N passed, M failed".
    public sealed class RecompHapticClipsProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-hapticclips") < 0) return;
            var go = new GameObject("PortTest.RecompHapticClipsProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<RecompHapticClipsProbe>();
        }

        int passed, failed;
        RecompHapticClips.RenderMode prevMode;
        RecompHapticClips.UpdateMode prevUpdates;
        readonly Dictionary<int, int> frameCounts = new Dictionary<int, int>();
        static void Log(string s) => Debug.Log("[PortTest] hapticclips: " + s);

        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Log($"{name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }

        static IEnumerator Wait(float seconds)
        {
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < seconds) yield return null;
        }

        // ---- recording
        struct Rec { public float rt; public int hand; public float t, amp, dur, win; }
        readonly List<Rec> recs = new List<Rec>();
        readonly List<KeyValuePair<float, string>> trace = new List<KeyValuePair<float, string>>();
        int shots;
        FirearmBase shotFrom;

        // an impulse is timed by the sender's own clock reading of that frame (its clip times are measured against it); a
        // stop by the real time it happens
        void Sink(int hand, float t, float amp, float dur, float win) =>
            recs.Add(new Rec { rt = t >= 0f ? (float)RecompHapticClips.StepNow : Time.realtimeSinceStartup, hand = hand, t = t, amp = amp, dur = dur, win = win });

        // clips started by the clip player: name, hands, start (its clock)
        readonly List<KeyValuePair<double, string[]>> started = new List<KeyValuePair<double, string[]>>();

        List<Rec> Since(float rt, int hand) => recs.Where(r => r.rt >= rt && r.hand == hand).ToList();

        // ---- the oracle: the clip's breakpoints read here
        sealed class Oracle
        {
            public string name;
            public float[] times, amps;
            public float duration;
            public float At(float t)
            {
                if (t <= times[0]) return amps[0];
                for (int i = 0; i < times.Length - 1; i++)
                    if (t <= times[i + 1]) return times[i + 1] > times[i] ? Mathf.Lerp(amps[i], amps[i + 1], (t - times[i]) / (times[i + 1] - times[i])) : amps[i + 1];
                return amps[amps.Length - 1];
            }
            // the exact integral of the breakpoints' polyline over [t0, t1]
            public float Area(float t0, float t1)
            {
                t0 = Mathf.Max(t0, times[0]); t1 = Mathf.Min(t1, duration);
                if (t1 <= t0) return 0f;
                double sum = 0;
                for (int i = 0; i < times.Length - 1; i++)
                {
                    float a = Mathf.Max(t0, times[i]), b = Mathf.Min(t1, times[i + 1]);
                    if (b <= a) continue;
                    sum += (b - a) * (At(a) + At(b)) * 0.5;
                }
                return (float)sum;
            }
            public float MeanOver(float t0, float t1) => t1 - t0 < 1e-5f ? At(t0) : Area(t0, Mathf.Min(t1, duration)) / (Mathf.Min(t1, duration) - t0);

            // with the clip's emphasis bursts as the runtime's Touch Plus settings render them (burst 36.4 ms at
            // emphasis frequency 0 to 12.1 ms at 1, the envelope ducked by half under it, the burst's amplitude added),
            // on whole milliseconds as the content's renderer settings are applied: for what a hand hears
            public float[] eT = new float[0], eA = new float[0], eF = new float[0];
            public float AtE(float t)
            {
                // on the content's whole-millisecond grid (as the clip's renderer settings are applied), linear between
                float x = Mathf.Clamp(t, 0f, duration) * 1000f;
                int i = Mathf.FloorToInt(x);
                float g0 = Grid(i), g1 = Grid(i + 1);
                return Mathf.Lerp(g0, g1, x - i);
            }
            // the burst heard at grid millisecond i: the latest started that covers it (a new burst replaces a running
            // one: the runtime has one emphasis oscillator), -1: none
            int BurstAt(int i)
            {
                int b = -1;
                for (int k = 0; k < eT.Length; k++)
                {
                    float ms = Mathf.Lerp(36.4f, 12.1f, Mathf.Clamp01(eF[k]));
                    if (i >= Mathf.RoundToInt(eT[k] * 1000f) && i < Mathf.RoundToInt((eT[k] + ms / 1000f) * 1000f)) b = k;
                }
                return b;
            }
            float Grid(int i)
            {
                float v = Mathf.Clamp01(At(Mathf.Min(i / 1000f, duration)));
                int k = BurstAt(i);
                return k < 0 ? v : Mathf.Clamp01(v * 0.5f + Mathf.Clamp01(eA[k]));
            }

            // the frequency envelope (normalized; none: 0.5) and what Touch Plus plays: 55 to 200 Hz, bursts 55 to 165 Hz
            public float[] fT = new float[0], fV = new float[0];
            public float F(float t)
            {
                if (fT.Length == 0) return 0.5f;
                if (t <= fT[0]) return fV[0];
                for (int i = 0; i < fT.Length - 1; i++)
                    if (t <= fT[i + 1]) return fT[i + 1] > fT[i] ? Mathf.Lerp(fV[i], fV[i + 1], (t - fT[i]) / (fT[i + 1] - fT[i])) : fV[i + 1];
                return fV[fV.Length - 1];
            }
            public static float ContinuousHz(float f) => 55f + 145f * Mathf.Clamp01(f);
            public static float BurstHz(float f) => 55f + 110f * Mathf.Clamp01(f);
            // amplitude x frequency heard at grid millisecond i (during a burst: both parts weighted by their amplitudes)
            float GridAmpHz(int i)
            {
                float t = Mathf.Min(i / 1000f, duration);
                float a = Mathf.Clamp01(At(t)), fc = ContinuousHz(F(t));
                int k = BurstAt(i);
                if (k < 0) return a * fc;
                float ac = a * 0.5f, ab = Mathf.Clamp01(eA[k]);
                float hz = ac + ab > 1e-6f ? (ac * fc + ab * BurstHz(eF[k])) / (ac + ab) : fc;
                return Grid(i) * hz;
            }
            /// <summary>The amplitude-weighted mean frequency heard over [t0, t1] (Hz).</summary>
            public float HeardHz(float t0, float t1)
            {
                t1 = Mathf.Min(t1, duration);
                if (t1 - t0 < 1e-5f) return ContinuousHz(F(t0));
                double wa = 0, a = 0;
                const float step = 0.0001f;
                for (float t = t0; t < t1; t += step)
                {
                    float m = Mathf.Min(t + step * 0.5f, t1), w = Mathf.Min(step, t1 - t);
                    float x = Mathf.Clamp(m, 0f, duration) * 1000f;
                    int i = Mathf.FloorToInt(x);
                    wa += Mathf.Lerp(GridAmpHz(i), GridAmpHz(i + 1), x - i) * w;
                    a += AtE(m) * w;
                }
                return a > 1e-9 ? (float)(wa / a) : ContinuousHz(F(t0));
            }
            public double AreaE(float t0, float t1)
            {
                t0 = Mathf.Max(t0, 0f); t1 = Mathf.Min(t1, duration);
                double sum = 0;
                const float step = 0.0001f;
                for (float t = t0; t < t1; t += step) sum += AtE(Mathf.Min(t + step * 0.5f, t1)) * Mathf.Min(step, t1 - t);
                return sum;
            }
        }

        // what a hand hears from clips started on it (start time, clip): at each instant the newest still running
        static int HeardAt(List<KeyValuePair<double, Oracle>> srcs, double tau)
        {
            int heard = -1;
            for (int k = 0; k < srcs.Count; k++)
                if (srcs[k].Key <= tau + 1e-6 && tau < srcs[k].Key + srcs[k].Value.duration - 1e-6 && (heard < 0 || srcs[k].Key >= srcs[heard].Key)) heard = k;
            return heard;
        }

        // the mean of what is heard over [a, b] (only where something is heard), and how long something is heard
        static float HeardMean(List<KeyValuePair<double, Oracle>> srcs, double a, double b, out double covered)
        {
            double area = 0; covered = 0;
            for (double tau = a; tau < b - 1e-7;)
            {
                int k = HeardAt(srcs, tau);
                if (k < 0) break;
                double stop = b;
                for (int j = 0; j < srcs.Count; j++)
                {
                    double e = srcs[j].Key + srcs[j].Value.duration;
                    if (e > tau + 1e-7 && e < stop) stop = e;
                }
                area += srcs[k].Value.AreaE((float)(tau - srcs[k].Key), (float)(stop - srcs[k].Key));
                covered += stop - tau;
                tau = stop;
            }
            return covered > 1e-7 ? (float)(area / covered) : 0f;
        }

        static readonly Regex pointRx = new Regex("\\{\\s*\"time\"\\s*:\\s*([-0-9.eE+]+)\\s*,\\s*\"amplitude\"\\s*:\\s*([-0-9.eE+]+)\\s*(?:,\\s*\"emphasis\"\\s*:\\s*\\{\\s*\"amplitude\"\\s*:\\s*([-0-9.eE+]+)\\s*,\\s*\"frequency\"\\s*:\\s*([-0-9.eE+]+))?");

        static string JsonOf(ScriptableObject clip) =>
            clip?.GetType().GetField("json", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(clip) as string;

        static Oracle OracleOf(ScriptableObject clip)
        {
            var json = JsonOf(clip);
            if (json == null) return null;
            var t = new List<float>(); var a = new List<float>();
            var et = new List<float>(); var ea = new List<float>(); var ef = new List<float>();
            var ci = System.Globalization.CultureInfo.InvariantCulture;
            foreach (Match m in pointRx.Matches(json))
            {
                t.Add(float.Parse(m.Groups[1].Value, ci));
                a.Add(float.Parse(m.Groups[2].Value, ci));
                if (m.Groups[3].Success && float.Parse(m.Groups[3].Value, ci) > 0f)
                {
                    et.Add(t[t.Count - 1]); ea.Add(float.Parse(m.Groups[3].Value, ci)); ef.Add(float.Parse(m.Groups[4].Value, ci));
                }
            }
            var ft = new List<float>(); var fv = new List<float>();
            foreach (Match m in freqRx.Matches(json)) { ft.Add(float.Parse(m.Groups[1].Value, ci)); fv.Add(float.Parse(m.Groups[2].Value, ci)); }
            return t.Count == 0 ? null : new Oracle { name = clip.name, times = t.ToArray(), amps = a.ToArray(), duration = t[t.Count - 1], eT = et.ToArray(), eA = ea.ToArray(), eF = ef.ToArray(), fT = ft.ToArray(), fV = fv.ToArray() };
        }

        // the frequency envelope's points (an emphasis has "amplitude" before its "frequency", so it does not match)
        static readonly Regex freqRx = new Regex("\\{\\s*\"time\"\\s*:\\s*([-0-9.eE+]+)\\s*,\\s*\"frequency\"\\s*:\\s*([-0-9.eE+]+)\\s*\\}");

        // The runtime's Touch Plus PCM renderer, written from its description (not the sender's code): from clip clock
        // time 'from' with its oscillators fresh, n samples at rate, of what is heard (the newest clip still running).
        // Continuous: a sine whose phase advances by 55 + 145 F(t) Hz each sample before it is read, amplitude the
        // envelope, x 0.5 while a burst plays. Burst: from phase 0 at 55 + 110 f Hz for (36.4 to 12.1 ms) x rate
        // samples (whole samples, rounded down), (1 - f) sine + f square, at the emphasis amplitude; a new one replaces
        // a running one. A clip heard from its start plays its bursts from 0; one taking over mid-way those still ahead.
        static float[] OraclePcm(List<KeyValuePair<double, Oracle>> srcs, double from, int n, float rate)
        {
            var o = new float[n];
            float ph = 0f, eph = 0f, einc = 0f, eamp = 0f, ef = 0f, prev = -1f;
            int ecount = 0, cur = -1;
            for (int k = 0; k < n; k++)
            {
                double tau = from + k / (double)rate;
                int heard = HeardAt(srcs, tau);
                float v = 0f;
                if (heard >= 0)
                {
                    var c = srcs[heard].Value;
                    float ct = (float)(tau - srcs[heard].Key);
                    if (heard != cur) { prev = ct < 1.5f / rate ? -1f : ct - 1f / rate; cur = heard; }
                    for (int j = 0; j < c.eT.Length; j++)
                        if (c.eT[j] > prev && c.eT[j] <= ct)
                        {
                            ef = Mathf.Clamp01(c.eF[j]);
                            ecount = (int)(Mathf.Lerp(36.4f, 12.1f, ef) / 1000f * rate);
                            eph = 0f; einc = Oracle.BurstHz(ef) / rate; eamp = Mathf.Clamp01(c.eA[j]);
                        }
                    prev = ct;
                    float a = Mathf.Clamp01(c.At(ct)) * (ecount > 0 ? 0.5f : 1f);
                    ph += Oracle.ContinuousHz(c.F(ct)) / rate;
                    if (ph >= 1f) ph -= 1f;
                    v = a * Mathf.Sin(2f * Mathf.PI * ph);
                }
                if (ecount > 0)
                {
                    ecount--;
                    eph += einc;
                    if (eph >= 1f) eph -= 1f;
                    v += eamp * ((1f - ef) * Mathf.Sin(2f * Mathf.PI * eph) + ef * (eph < 0.5f ? 1f : -1f));
                }
                o[k] = Mathf.Clamp(v, -1f, 1f);
            }
            return o;
        }

        // ---- PCM chunks as the sender hands them to the runtime
        sealed class Chunk { public int hand; public float[] s; public float rate; public bool append; public double start, stepNow; public double End => start + s.Length / (double)rate; }
        readonly List<Chunk> chunks = new List<Chunk>();

        void PcmSink(int hand, float[] buf, int n, float rate, bool append, double start)
        {
            var copy = new float[n];
            Array.Copy(buf, copy, n);
            chunks.Add(new Chunk { hand = hand, s = copy, rate = rate, append = append, start = start, stepNow = RecompHapticClips.StepNow });
        }

        // a hand's chunks against the model: the first replaces (append off), each next one appends where the last ended
        // or replaces at a clip's start; each reaches a frame ahead of its step (until the end) and at most 0.1 s; the
        // last ends with the last clip (within a sample); the samples of each run from a replace match OraclePcm. null: fine
        static string PcmStreamProblem(List<Chunk> cs, List<KeyValuePair<double, Oracle>> srcs, float dt, out float worst, out int samples)
        {
            worst = 0f; samples = 0;
            if (cs.Count == 0) return "no PCM chunks";
            double endAll = srcs.Max(q => q.Key + q.Value.duration);
            float rate = cs[0].rate;
            if (cs[0].append) return "the first chunk appends";
            for (int i = 0; i < cs.Count; i++)
            {
                var c = cs[i];
                samples += c.s.Length;
                if (i > 0)
                {
                    if (c.append && System.Math.Abs(c.start - cs[i - 1].End) > 0.5 / rate) return $"chunk {i} appends at {c.start - srcs[0].Key:F4} s, the last ended at {cs[i - 1].End - srcs[0].Key:F4} s";
                    if (!c.append && !srcs.Any(q => System.Math.Abs(q.Key - c.start) < 1e-6)) return $"chunk {i} replaces at {c.start - srcs[0].Key:F4} s, not at a clip's start";
                }
                if (c.End - c.stepNow > 0.1 + 1.0 / rate) return $"chunk {i} reaches {(c.End - c.stepNow) * 1000:F1} ms ahead";
                if (c.End < endAll - 1.0 / rate && c.End - c.stepNow < dt - 1.0 / rate) return $"chunk {i} reaches only {(c.End - c.stepNow) * 1000:F1} ms ahead (a frame is {dt * 1000:F1} ms)";
            }
            double lastEnd = cs[cs.Count - 1].End;
            if (lastEnd < endAll - 1e-6 || lastEnd > endAll + 1.0 / rate + 1e-6) return $"the stream ends at {lastEnd - srcs[0].Key:F4} s, the last clip at {endAll - srcs[0].Key:F4} s";
            for (int i = 0; i < cs.Count;)
            {
                int j = i + 1;
                while (j < cs.Count && cs[j].append) j++;
                var run = cs.Skip(i).Take(j - i).SelectMany(c => c.s).ToArray();
                var model = OraclePcm(srcs.Where(q => q.Key <= cs[i].start + 1e-9).ToList(), cs[i].start, run.Length, rate);
                for (int k = 0; k < run.Length; k++)
                {
                    float d = Mathf.Abs(run[k] - model[k]);
                    if (d > worst) worst = d;
                }
                i = j;
            }
            return worst > 0.02f ? $"a sample {worst:F3} away from the model" : null;
        }

        static uint Fnv(string s)
        {
            uint h = 2166136261u;
            foreach (var b in Encoding.UTF8.GetBytes(s)) { h ^= b; h *= 16777619u; }
            return h;
        }

        // a stream of one clip from its start: each impulse's amplitude against the envelope's mean over the sender's
        // window (after the first emphasis burst), no gap, to the end and not past it; complete streams: the area the
        // controller receives (each impulse held until the next replaces it) against the clip's. null: fine
        static string StreamProblem(List<Rec> s, Oracle o, bool toTheEnd = true)
        {
            if (s.Count == 0) return "no impulses";
            if (s[0].t > 0.05f) return $"first impulse at clip time {s[0].t:F3} s";
            float worst = 0f; int at = -1;
            double area = 0;
            for (int i = 0; i < s.Count; i++)
            {
                var r = s[i];
                if (r.t < 0f) return "stopped";
                if (r.t >= 0.04f)
                {
                    float d = Mathf.Abs(r.amp - o.MeanOver(r.t, r.t + r.win));
                    if (d > worst) { worst = d; at = i; }
                }
                if (i > 0 && r.t >= s[i - 1].t && r.t > s[i - 1].t + s[i - 1].dur + 0.003f) return $"a gap: impulse to {s[i - 1].t + s[i - 1].dur:F3} s, next at {r.t:F3} s";
                if (r.t + r.dur > o.duration + 0.002f) return $"an impulse past the clip's end: {r.t:F3} + {r.dur:F3} s > {o.duration:F3} s";
                area += r.amp * (i + 1 < s.Count ? Mathf.Min(r.dur, s[i + 1].rt - r.rt) : r.dur);
            }
            if (worst > 0.02f) return $"amplitude {s[at].amp:F3} at {s[at].t:F3} s, envelope mean over its {s[at].win * 1000f:F1} ms window {o.MeanOver(s[at].t, s[at].t + s[at].win):F3}";
            var last = s[s.Count - 1];
            if (toTheEnd && last.t + last.dur < o.duration - 0.002f) return $"ends at {last.t + last.dur:F3} s of {o.duration:F3} s";
            float clipArea = o.Area(s[0].t, o.duration);
            if (toTheEnd && Mathf.Abs((float)area / clipArea - 1f) > 0.03f) return $"area sent {area:F4} against the clip's {clipArea:F4} ({(float)area / clipArea * 100f:F1} %)";
            return null;
        }

        static readonly Regex requestRx = new Regex(@"^clip (.+) hand (\w+) supported True");

        static ScriptableObject ClipNamed(string name)
        {
            foreach (var so in Resources.FindObjectsOfTypeAll<ScriptableObject>())
                if (so != null && so.name == name && so.GetType().Name == "HapticClip") return so;
            return null;
        }

        // a hand's impulses against several clips started on it: at each impulse the clip heard at its start (the
        // newest still running) gives its clip time, and its amplitude is the mean of what is heard over its window (a
        // clip ending inside the window hands over to the next there); no gap while one runs; the last ends with the
        // last clip. Impulses whose window holds a clip's first 4 ms are not compared (the content's 1 kHz grid)
        static string ModelProblem(List<Rec> s, List<KeyValuePair<float, Oracle>> srcsF)
        {
            if (s.Count == 0) return "no impulses";
            var srcs = srcsF.Select(q => new KeyValuePair<double, Oracle>(q.Key, q.Value)).ToList();
            double endAll = srcs.Max(q => q.Key + q.Value.duration);
            for (int i = 0; i < s.Count; i++)
            {
                var r = s[i];
                if (r.t < 0f) return "stopped";
                int act = HeardAt(srcs, r.rt);
                if (act < 0) return $"an impulse {r.rt - srcs[0].Key:F3} s after the shot with no clip running";
                var o = srcs[act].Value;
                double expT = r.rt - srcs[act].Key;
                if (System.Math.Abs(r.t - expT) > 0.004) return $"at {r.rt - srcs[0].Key:F3} s after the shot: clip time {r.t:F3} s, but {o.name} is at {expT:F3} s";
                bool nearStart = srcs.Any(q => r.rt + r.win > q.Key - 1e-4 && r.rt < q.Key + 0.004);
                if (!nearStart)
                {
                    float m = HeardMean(srcs, r.rt, r.rt + r.win, out _);
                    if (Mathf.Abs(r.amp - m) > 0.02f) return $"at {r.rt - srcs[0].Key:F3} s ({o.name} at {r.t:F3} s): amplitude {r.amp:F3}, heard mean {m:F3} over {r.win * 1000f:F1} ms";
                }
                if (i > 0 && r.rt > s[i - 1].rt + s[i - 1].dur + 0.003f) return $"a gap at {s[i - 1].rt + s[i - 1].dur - srcs[0].Key:F3} s after the shot";
                if (r.rt + r.dur > endAll + 0.002) return "an impulse past the last clip's end";
            }
            var last = s[s.Count - 1];
            if (System.Math.Abs(last.rt + last.dur - endAll) > 0.012) return $"the last impulse ends {last.rt + last.dur - srcs[0].Key:F3} s after the shot, the last clip at {endAll - srcs[0].Key:F3} s";
            return null;
        }

        static string Summary(List<Rec> s) => s.Count == 0 ? "none" :
            $"{s.Count} impulses, clip time {s[0].t:F3}-{s[s.Count - 1].t + s[s.Count - 1].dur:F3} s, peak {s.Max(r => r.amp):F2}, impulse {s.Min(r => r.dur) * 1000f:F0}-{s.Max(r => r.dur) * 1000f:F0} ms";

        // ---- the right hand on the desktop rig (as RecompPsvr2Probe / ChallengeProbe)
        Transform rightCtrl, ctrlParent;
        bool setPoseOverride;

        bool PrepareRightHand(Player player)
        {
            if (rightCtrl != null) return true;
            DesktopRig.Apply(player);
            var driver = FindFirstObjectByType<HandTrackingDriver>();
            rightCtrl = driver == null ? null : typeof(HandTrackingDriver).GetField("rightController", BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(driver) as Transform;
            if (rightCtrl == null) return false;
            ctrlParent = rightCtrl.parent;
            if (Footlong.Platforms.PCVRPlatform.ControllerPoseOverride == null)
            {
                Footlong.Platforms.PCVRPlatform.ControllerPoseOverride = h => DesktopRig.HandPoses.TryGetValue(h, out var pp) ? pp : (Pose?)null;
                setPoseOverride = true;
            }
            return true;
        }

        void PutRightController(Vector3 worldPos, Quaternion worldRot)
        {
            DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = new Pose(
                ctrlParent != null ? ctrlParent.InverseTransformPoint(worldPos) : worldPos,
                ctrlParent != null ? Quaternion.Inverse(ctrlParent.rotation) * worldRot : worldRot);
        }

        IEnumerator Grab(InteractionHand right, Footlong.Input input, Transform grip)
        {
            input.rightGrip_raw = 0f;
            for (int i = 0; i < 150; i++)
            {
                if (i == 90) input.rightGrip_raw = 1f;
                if (i > 90 && right.IsHoldingSomething) break;
                PutRightController(grip.position - (right.transform.position - rightCtrl.position), grip.rotation);
                yield return null;
            }
        }

        static ScriptableObject ShotClipOf(FirearmBase f)
        {
            // the Quest code's choice: the firearm's haptic_shot profile, Shots when not suppressed
            try
            {
                FieldInfo fi = null;
                for (var t = f.GetType(); t != null && fi == null; t = t.BaseType) fi = t.GetField("haptic_shot", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public | BindingFlags.DeclaredOnly);
                if (fi == null) return null;
                var r = (ExternalReference<HapticProfileGunShot>)fi.GetValue(f);
                if (!r.TryGetAsset(out var profile) || profile == null || profile.Shots == null) return null;
                return typeof(FootlongHapticClip).GetField("hapticClip").GetValue(profile.Shots) as ScriptableObject;
            }
            catch (Exception) { return null; }
        }

        static FootlongHapticClip ShotFootlongClipOf(FirearmBase f)
        {
            try
            {
                FieldInfo fi = null;
                for (var t = f.GetType(); t != null && fi == null; t = t.BaseType) fi = t.GetField("haptic_shot", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public | BindingFlags.DeclaredOnly);
                var r = (ExternalReference<HapticProfileGunShot>)fi.GetValue(f);
                return r.TryGetAsset(out var profile) && profile != null ? profile.Shots : null;
            }
            catch (Exception) { return null; }
        }

        sealed class Job { public Loadout lo; public bool letGo, retried; }

        sealed class Loadout
        {
            public string gun, round, magazine;
            public ItemDef gunDef, roundDef, magDef;
        }

        // firearms and rounds the content's challenges spawn, and the two pistols other probes load: five cartridges
        static readonly Loadout[] Loadouts =
        {
            new Loadout { gun = "M1911A1", round = "Round_45ACP_FMJ_M1911", magazine = "M1911A1_7rd_Magazine" },
            new Loadout { gun = "CoachGun12g", round = "Round_12GA_2_75_00Buck" },
            new Loadout { gun = "Blondie", round = "Round_22LR_TracerLRN" },
            new Loadout { gun = "G17Gen3", round = "Round_9x19mm_FMJ_115gr", magazine = "GPistol_9mm_17rd_Magazine" },
            new Loadout { gun = "NagantM1877", round = "Round_9mmBelgian_LRN" },
        };

        static ItemDef FindItem(string name)
        {
            foreach (var d in ContentLoadManager.GetAssetsOfType<ItemDef>())
                if (d != null && d.name == name) return d;
            return null;
        }

        // the active hammer's position (0 down, 1 cocked); -1 when there is none to read
        static float HammerPos(FirearmBase g)
        {
            try
            {
                var hs = FieldOf(g, "hammers");
                if (hs == null) return -1f;
                int i = FieldOf(g, "<ActiveHammerIndex>k__BackingField") is int a ? a : 0;
                var h = hs.GetType().GetProperty("Item")?.GetValue(hs, new object[] { i });
                return h != null && Prop(h, "PosNrm") is float p ? p : -1f;
            }
            catch (Exception) { return -1f; }
        }

        // what decides whether a falling hammer fires (BreachLoadingFirearm.HammerImpact, Hammer's drop): the breech,
        // the hammer's drop height against its firing threshold, the trigger, the first-grab trigger lock
        static string FireState(FirearmBase g)
        {
            try
            {
                var sb = new StringBuilder();
                string type = FieldOf(g, "breachLoadingType")?.ToString();
                sb.Append($"type {type ?? g.GetType().Name}");
                if (type == "BreakAction" || type == "Derringer") sb.Append($", hinge latched {Prop(FieldOf(g, "breakActionHinge"), "Locked")}");
                if (type == "DerringerLinearBarrel") sb.Append($", sliding barrel latched {Prop(FieldOf(g, "derringerLinearBarrel"), "Locked")}");
                if (type == "RollingBlock")
                {
                    var rb = FieldOf(g, "rollingBlock");
                    sb.Append($", rolling block open {rb?.GetType().GetMethod("IsOpen")?.Invoke(rb, null)} at {Prop(rb, "PositionNrm")}");
                }
                var hs = FieldOf(g, "hammers");
                int n = hs != null && Prop(hs, "Count") is int c ? c : 0;
                for (int i = 0; i < n; i++)
                {
                    var h = hs.GetType().GetProperty("Item").GetValue(hs, new object[] { i });
                    sb.Append($", hammer {i} at {Prop(h, "PosNrm"):0.00} dropped from {FieldOf(h, "_droppedFromPosNrm"):0.00} (fires from {FieldOf(h, "_thresholdToFire"):0.00})");
                }
                var tr = FieldOf(g, "trigger");
                sb.Append($", trigger at {Prop(tr, "PosNrm"):0.00} past break {Prop(tr, "IsPulledPastBreak")}, first-grab lock {FieldOf(g, "_triggerInputLockedFromFirstGrab")}");
                sb.Append($", double-action disconnected {FieldOf(g, "_doubleActionDisconnected")}, barrel index {FieldOf(g, "multiBarrelFireIndex")}, loaded {g.IsLoaded()}");
                return sb.ToString();
            }
            catch (Exception ex) { return "state threw " + ex.Message; }
        }

        static object Prop(object o, string name)
        {
            try { return o?.GetType().GetProperty(name, BindingFlags.Instance | BindingFlags.Public)?.GetValue(o); } catch (Exception) { return null; }
        }

        static object FieldOf(object o, string name)
        {
            for (var t = o?.GetType(); t != null; t = t.BaseType)
            {
                var f = t.GetField(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly);
                if (f != null) return f.GetValue(o);
            }
            return null;
        }

        // a hammer the hand has to cock: a breach loader's (HasCockableHammer) or a revolver's
        static bool HasHandCockedHammer(FirearmBase g) =>
            g is BreachLoadingFirearm bl ? bl.HasCockableHammer : g is Revolver;

        // closes and latches the breech and cocks the hammer where needed; says what it did ("" = nothing)
        static string Ready(FirearmBase g, out bool needsHammer)
        {
            var did = new List<string>();
            needsHammer = false;
            try
            {
                needsHammer = HasHandCockedHammer(g);
                // only the breech module the firearm's type uses (BreachLoadingFirearm.HammerImpact): every breach loader
                // carries all of them, and Lock() on one its type does not use throws (its parts are not set up)
                string type = FieldOf(g, "breachLoadingType")?.ToString();
                object part = type == "BreakAction" || type == "Derringer" ? FieldOf(g, "breakActionHinge") : type == "DerringerLinearBarrel" ? FieldOf(g, "derringerLinearBarrel") : null;
                var lockM = part?.GetType().GetMethod("Lock", Type.EmptyTypes);
                if (part != null && lockM != null && Prop(part, "Locked") is bool l && !l) { lockM.Invoke(part, null); did.Add($"breech latched ({type}: its Lock)"); }
                else if (g.IsActionOpen()) did.Add($"action open ({type ?? g.GetType().Name}), not latched by the probe");
                if (needsHammer && !g.IsCocked()) { g.SetHammerCocked(true); did.Add("hammer cocked"); }
            }
            catch (Exception ex) { did.Add("readying threw " + (ex.InnerException ?? ex).Message); }
            return string.Join(", ", did);
        }

        static bool IsReady(FirearmBase g, bool needsHammer)
        {
            try
            {
                string type = FieldOf(g, "breachLoadingType")?.ToString();
                object part = type == "BreakAction" || type == "Derringer" ? FieldOf(g, "breakActionHinge") : type == "DerringerLinearBarrel" ? FieldOf(g, "derringerLinearBarrel") : null;
                bool latched = part == null || !(Prop(part, "Locked") is bool l) || l;
                return !g.IsActionOpen() && latched && (!needsHammer || g.IsCocked()) && g.IsLoaded();
            }
            catch (Exception) { return false; }
        }

        static string State(FirearmBase g, bool needsHammer)
        {
            try
            {
                string type = FieldOf(g, "breachLoadingType")?.ToString();
                object part = type == "BreakAction" || type == "Derringer" ? FieldOf(g, "breakActionHinge") : type == "DerringerLinearBarrel" ? FieldOf(g, "derringerLinearBarrel") : null;
                return $"action {(g.IsActionOpen() ? "OPEN" : "closed")}{(type != null ? $" ({type}{(part != null ? $", latched {Prop(part, "Locked")}" : "")})" : "")}, " +
                       $"{(needsHammer ? $"hammer {(g.IsCocked() ? "cocked" : "NOT cocked")}" : "no hand-cocked hammer")}, loaded {g.IsLoaded()}, safety {g.IsSafetyEngaged()}";
            }
            catch (Exception ex) { return "state threw " + ex.Message; }
        }

        static void PlayClip(Haptic haptic, FootlongHapticClip clip, Player.Handedness hands) =>
            typeof(Haptic).GetMethod("PlayHaptic", new[] { typeof(FootlongHapticClip), typeof(Player.Handedness) })?.Invoke(haptic, new object[] { clip, hands });

        // ---- the run
        IEnumerator Start()
        {
            float t0 = Time.realtimeSinceStartup;
            while ((Singleton<Player>.I == null || Singleton<Haptic>.I == null || Singleton<Footlong.Input>.I == null || Singleton<EventTracker>.I == null)
                   && Time.realtimeSinceStartup - t0 < 120f) yield return null;
            yield return Wait(4f);
            var player = Singleton<Player>.I;
            var haptic = Singleton<Haptic>.I;
            var input = Singleton<Footlong.Input>.I;
            var right = player != null ? player.GetInteractionHand(Footlong.Input.XRHand.Right) : null;

            Check("switch: -pcvr-haptic-clips off turns it off; anything else or nothing leaves it on",
                !RecompHapticClips.ParseSwitch(new[] { "x.exe", "-pcvr-haptic-clips", "off" }) && !RecompHapticClips.ParseSwitch(new[] { "-PCVR-HAPTIC-CLIPS", "OFF" })
                && RecompHapticClips.ParseSwitch(new[] { "-pcvr-haptic-clips", "on" }) && RecompHapticClips.ParseSwitch(new[] { "x.exe" }) && RecompHapticClips.ParseSwitch(null),
                "off / OFF: off; on / none: on");
            Check("switch: -pcvr-haptic-render amplitude|frequency|pcm and -pcvr-haptic-update frame|hold; anything else or nothing: per controller, frame",
                RecompHapticClips.ParseRender(new[] { "x.exe", "-pcvr-haptic-render", "frequency" }) == RecompHapticClips.RenderMode.Frequency
                && RecompHapticClips.ParseRender(new[] { "-PCVR-HAPTIC-RENDER", "PCM" }) == RecompHapticClips.RenderMode.Pcm
                && RecompHapticClips.ParseRender(new[] { "-pcvr-haptic-render", "amplitude" }) == RecompHapticClips.RenderMode.Amplitude
                && RecompHapticClips.ParseRender(new[] { "-pcvr-haptic-render", "loud" }) == RecompHapticClips.RenderMode.Auto
                && RecompHapticClips.ParseRender(null) == RecompHapticClips.RenderMode.Auto
                && RecompHapticClips.ParseUpdate(new[] { "-pcvr-haptic-update", "hold" }) == RecompHapticClips.UpdateMode.Hold
                && RecompHapticClips.ParseUpdate(new[] { "-pcvr-haptic-update", "frame" }) == RecompHapticClips.UpdateMode.Frame
                && RecompHapticClips.ParseUpdate(new[] { "x.exe" }) == RecompHapticClips.UpdateMode.Frame,
                $"frequency, PCM, amplitude, loud, none; hold, frame, none (this run asked for render {RecompHapticClips.Mode}, updates {RecompHapticClips.Updates}; the checks before 'variants' pin amplitude and frame)");
            prevMode = RecompHapticClips.Mode; prevUpdates = RecompHapticClips.Updates;
            RecompHapticClips.Mode = RecompHapticClips.RenderMode.Amplitude;
            RecompHapticClips.Updates = RecompHapticClips.UpdateMode.Frame;
            if (player == null || haptic == null || input == null || right == null || !RecompHapticClips.Hooked)
            {
                Check("setup: player, Haptic, input, right hand, the clip hook (#571)", false,
                    $"player {player != null}, Haptic {haptic != null}, input {input != null}, right hand {right != null}, hooked {RecompHapticClips.Hooked}");
                RecompHapticClips.Mode = prevMode; RecompHapticClips.Updates = prevUpdates;
                Log($"{passed} passed, {failed} failed");
                yield break;
            }

            var prevTrace = Haptic.PortTrace;
            Haptic.PortTrace = line => { trace.Add(new KeyValuePair<float, string>(Time.realtimeSinceStartup, line)); prevTrace?.Invoke(line); };
            RecompHapticClips.TestSink = Sink;
            RecompHapticClips.TestStarted = (name, hands, at) => started.Add(new KeyValuePair<double, string[]>(at, new[] { name, hands.ToString() }));
            UnityEngine.Events.UnityAction<EventTracker.EventType, object, object[]> onShot = (type, src, data) =>
            {
                if (type == EventTracker.EventType.Shoot && ReferenceEquals(src, shotFrom)) shots++;
            };
            Singleton<EventTracker>.I.OnEventTracked.AddListener(onShot);

            // ---- firearms of different cartridges: ItemDefs by name (the pairs the challenges spawn; the game has no
            // stand-alone item-config assets)
            var configs = new List<Loadout>();
            foreach (var l in Loadouts)
            {
                ItemDef g = null, r = null, m = null;
                try { g = FindItem(l.gun); r = FindItem(l.round); m = l.magazine != null ? FindItem(l.magazine) : null; }
                catch (Exception ex) { Log("the item list threw " + ex.Message); }
                if (g != null && r != null && (l.magazine == null || m != null)) configs.Add(new Loadout { gun = l.gun, round = l.round, magazine = l.magazine, gunDef = g, roundDef = r, magDef = m });
            }
            Log($"firearms found: {configs.Count} of {Loadouts.Length}: {string.Join(", ", configs.Select(c => c.gun + " / " + c.round))}");

            ScriptableObject shotClip = null;
            FootlongHapticClip shotFootlong = null;
            var fired = new List<string>();
            var problems = new List<string>();
            var clipNames = new HashSet<string>();
            string releaseResult = "not tried";
            if (!PrepareRightHand(player)) Log("the right controller was not found: no firearm can be held");
            var head = player.Head != null ? player.Head : Camera.main.transform;
            // the work: each firearm once, all five every run (a firearm that is not taken or does not fire is tried
            // once more), then the let-go run with the first firearm that fired
            var work = new List<Job>();
            foreach (var c in configs) work.Add(new Job { lo = c });
            Loadout firstFired = null;
            bool letGoQueued = false;
            for (int wi = 0; rightCtrl != null; wi++)
            {
                if (wi == work.Count)
                {
                    // every firearm done (fired, skipped, or not taken): the let-go run once, with the first that fired
                    if (letGoQueued || firstFired == null) break;
                    letGoQueued = true;
                    work.Add(new Job { lo = firstFired, letGo = true });
                }
                var job = work[wi];
                var lo = job.lo;
                // the previous item's clips over and its teardown done
                float tw = Time.realtimeSinceStartup;
                while ((RecompHapticClips.PlayingHands > 0 || right.IsHoldingSomething) && Time.realtimeSinceStartup - tw < 2f) yield return null;
                yield return null;
                var fwd = Vector3.ProjectOnPlane(head.forward, Vector3.up).normalized;
                if (fwd.sqrMagnitude < 0.5f) fwd = Vector3.forward;
                var pos = head.position + fwd * 0.45f + Vector3.down * 0.35f;
                GameObject go = null;
                try
                {
                    // loaded as the game's ItemConfigSpawner loads a configuration: magazine, chambers, safety, hammer
                    go = Items.SpawnItem(lo.gunDef, pos, Quaternion.LookRotation(fwd));
                    var fa = go != null ? go.GetComponentInChildren<FirearmBase>() : null;
                    if (fa != null)
                    {
                        if (lo.magDef != null)
                        {
                            var magGo = Items.SpawnItem(lo.magDef, pos, Quaternion.identity);
                            var mag = magGo != null ? magGo.GetComponentInChildren<Magazine>() : null;
                            if (mag != null) { mag.LoadWithRound(lo.roundDef); var well = fa.GetMagazineWell(0); if (well == null || !well.TryInsertMagazine(mag, 1f, skipAudio: true)) Destroy(magGo); }
                        }
                        fa.LoadAllChambers(new RoundData(lo.roundDef));
                        fa.SetSafetyEngaged(false);
                        fa.SetHammerCocked(true);
                    }
                }
                catch (Exception ex) { Log($"spawning {lo.gun} / {lo.round}: {ex}"); }
                var gun = go != null ? go.GetComponentInChildren<FirearmBase>() : null;
                if (gun == null || gun.mainGrip == null) { if (go != null) Destroy(go); continue; }
                yield return null;   // the spawned item settles (its compound, if a magazine went in)
                yield return null;
                var kin = go.GetComponentsInChildren<Rigidbody>(true).ToDictionary(rb => rb, rb => rb.isKinematic);
                foreach (var rb in kin.Keys) rb.isKinematic = true;
                yield return Grab(right, input, gun.mainGrip.transform);
                foreach (var kv in kin) if (kv.Key != null) kv.Key.isKinematic = kv.Value;
                if (gun.mainGrip.MainHoldingHand != right)
                {
                    // one more try with the same item: the controller put on the main grip again
                    input.rightGrip_raw = 0f;
                    try { if (right.IsHoldingSomething) right.ForceDrop(); } catch (Exception) { }
                    yield return Wait(0.1f);
                    foreach (var rb in kin.Keys) if (rb != null) rb.isKinematic = true;
                    yield return Grab(right, input, gun.mainGrip.transform);
                    foreach (var kv in kin) if (kv.Key != null) kv.Key.isKinematic = kv.Value;
                }
                if (gun.mainGrip.MainHoldingHand != right)
                {
                    Log($"{gun.name} ({lo.round}): not held after two grabs");
                    input.rightGrip_raw = 0f;
                    try { if (right.IsHoldingSomething) right.ForceDrop(); } catch (Exception) { }
                    yield return null;
                    Destroy(gun.transform.root.GetComponentInChildren<Player>() == null ? gun.transform.root.gameObject : go);
                    yield return Wait(0.2f);
                    continue;
                }
                float th = Time.realtimeSinceStartup;
                while (Time.realtimeSinceStartup - th < 0.3f && gun.mainGrip.MainHoldingHand == right) yield return null;
                // ready to fire as a player has it before pulling the trigger, checked, never left to chance:
                //   the breech closed and latched: BreachLoadingFirearm.HammerImpact fires only when the break-action
                //   hinge is Locked (else the hammer falls on the chamber and nothing fires: "no shot, loaded True,
                //   cocked False"). The probe's kinematic hold during the grab let the barrel hang off its hinge now and
                //   then; the hinge's own Lock() is what the game calls when a player swings the barrel shut
                //   a hammer that has to be cocked (a break action's or a revolver's) cocked: SetHammerCocked, as
                //   ItemConfigSpawner does. A striker or a self-loader's own hammer is left alone (IsCocked does not
                //   apply to a striker)
                string prep = Ready(gun, out bool needsHammer);
                float tReady = Time.realtimeSinceStartup;
                string state = State(gun, needsHammer);
                while (!IsReady(gun, needsHammer) && Time.realtimeSinceStartup - tReady < 0.5f)
                {
                    yield return null;
                    state = State(gun, needsHammer);
                }
                if (prep.Length > 0) Log($"{gun.name} ({lo.round}): {prep}; before the trigger: {state}");
                bool last = job.letGo;
                shots = 0; shotFrom = gun;
                float before = Time.realtimeSinceStartup;
                int traceFrom = trace.Count;
                // the trigger held until the firearm fires (a hammer has to fall first) or 1.5 s
                float tp = Time.realtimeSinceStartup;
                string lastState = null, fellAt = null;
                float prevHammer = HammerPos(gun);
                while (shots == 0 && Time.realtimeSinceStartup - tp < 1.5f)
                {
                    // a finger's pull: 0 to 1 over 0.1 s, then held
                    input.rightTrigger_raw = Mathf.Clamp01((Time.realtimeSinceStartup - tp) / 0.1f);
                    lastState = FireState(gun);
                    yield return null;
                    float hp = HammerPos(gun);
                    if (shots == 0 && fellAt == null && prevHammer >= 0.5f && hp < 0.5f) fellAt = $"the hammer fell from {prevHammer:F2} to {hp:F2} without a shot; the frame before: {lastState}; now: {FireState(gun)}";
                    prevHammer = hp;
                }
                if (fellAt != null) Log($"{gun.name} ({lo.round}): {fellAt}");
                input.rightTrigger_raw = 0f;
                float shotAt = Time.realtimeSinceStartup;
                if (shots == 0)
                {
                    string why = "";
                    try { why = $"{State(gun, HasHandCockedHammer(gun))}, can pull {gun.CanPullTrigger()}, held {gun.mainGrip.MainHoldingHand == right}; at the last pulled frame: {lastState}"; } catch (Exception ex) { why = ex.Message; }
                    Log($"{gun.name} ({lo.round}): no shot after 1.5 s of trigger ({why}){(job.retried ? "" : "; tried again")}");
                    if (!job.retried) work.Add(new Job { lo = lo, letGo = job.letGo, retried = true });
                }
                if (shots > 0 && last)
                {
                    yield return Wait(0.1f);
                    input.rightGrip_raw = 0f;   // let go mid-clip
                    try { if (right.IsHoldingSomething) right.ForceDrop(); } catch (Exception) { }
                }
                yield return Wait(0.8f);
                var expected = ShotClipOf(gun);
                // the clip requests from the trigger pull on, as the (HapticClip, Handedness) overload sees them: every
                // clip path ends there (FootlongHapticClip and (HapticClip, Controller) go through it)
                var requests = new List<KeyValuePair<float, string[]>>();   // time, { clip, hand }
                for (int k = traceFrom; k < trace.Count; k++)
                {
                    var m = requestRx.Match(trace[k].Value);
                    if (m.Success) requests.Add(new KeyValuePair<float, string[]>(trace[k].Key, new[] { m.Groups[1].Value, m.Groups[2].Value }));
                }
                int shotReq = expected == null ? -1 : requests.FindIndex(q => q.Value[0] == expected.name);
                string requested = string.Join("; ", requests.Select(q => $"{q.Value[0]} on {q.Value[1]} at {(shotReq >= 0 ? q.Key - requests[shotReq].Key : q.Key - shotAt) * 1000f:+0;-0} ms"));
                if (shots == 0) { }
                else if (job.letGo)
                {
                    // the let-go run: only what the hand let go of is judged here
                    int sr = expected == null ? -1 : requests.FindIndex(q => q.Value[0] == expected.name);
                    float from = sr >= 0 ? requests[sr].Key : shotAt;
                    var st = recs.Where(r => r.rt >= from && r.hand == 1).ToList();
                    bool stopped = recs.Any(r => r.rt >= shotAt && r.t < 0f);
                    var afterLetGo = st.Where(r => r.rt >= shotAt + 0.1f).ToList();
                    Log($"{gun.name} ({lo.round}), let go 0.1 s after the shot: clip requests: {(requested.Length > 0 ? requested : "none")}");
                    releaseResult = sr < 0 ? "the shot clip was not requested" : stopped ? "stopped when the hand let go"
                        : afterLetGo.Count == 0 ? "no impulses after the hand let go"
                        : $"{gun.name}: let go 0.1 s after the shot, the clips played on to {afterLetGo[afterLetGo.Count - 1].rt + afterLetGo[afterLetGo.Count - 1].dur - from:F3} s after the shot";
                }
                else
                {
                    if (firstFired == null) firstFired = lo;
                    if (shotClip == null) { shotClip = expected; shotFootlong = ShotFootlongClipOf(gun); }
                    clipNames.Add(expected != null ? expected.name : "none");
                    Log($"{gun.name} ({lo.round}): clip requests: {(requested.Length > 0 ? requested : "none")}");
                    string p;
                    List<Rec> st = new List<Rec>();
                    if (expected == null) p = "no shot clip in its profile";
                    else if (shotReq < 0) p = $"the shot clip {expected.name} was not requested (requests: {(requested.Length > 0 ? requested : "none")})";
                    else if (requests[shotReq].Value[1] != "Right") p = $"the shot clip was requested for {requests[shotReq].Value[1]}, not the right hand";
                    else
                    {
                        // what the hand plays: the newest clip still running (a later request replaces the shot clip, e.g.
                        // the hammer's drop clip of a hammer-fired firearm, requested right after the shot), then the
                        // shot clip again on its own timeline; each request's clip from the content
                        // the clips as the clip player started them on the right hand (its clock: playback starts after
                        // the clip is read, as the runtime's player starts after loading its clip)
                        var mine = started.Where(q => q.Key >= before - 0.001 && (q.Value[1] == "Right" || q.Value[1] == "Both")).ToList();
                        int si = mine.FindIndex(q => q.Value[0] == expected.name);
                        float from = si >= 0 ? (float)mine[si].Key : requests[shotReq].Key;
                        var srcs = new List<KeyValuePair<float, Oracle>>();
                        string missing = si < 0 ? expected.name + " (not started by the clip player)" : null;
                        for (int k = System.Math.Max(si, 0); si >= 0 && k < mine.Count; k++)
                        {
                            var oc = mine[k].Value[0] == expected.name && k == si ? OracleOf(expected) : OracleOf(ClipNamed(mine[k].Value[0]));
                            if (oc == null) { missing = mine[k].Value[0]; break; }
                            srcs.Add(new KeyValuePair<float, Oracle>((float)mine[k].Key, oc));
                        }
                        st = recs.Where(r => r.rt >= from && r.hand == 1).ToList();
                        var lf = recs.Where(r => r.rt >= from && r.hand == 0 && r.rt < from + 0.7f).ToList();
                        p = missing != null ? $"no clip named {missing} found for the model" : lf.Count > 0 ? $"{lf.Count} impulses on the left hand"
                            : srcs.Count == 1 ? StreamProblem(st, srcs[0].Value) : ModelProblem(st, srcs);
                    }
                    fired.Add($"{gun.name} ({lo.round}): {(p == null ? "ok" : p)}; {Summary(st)}");
                    if (p != null) problems.Add(gun.name);
                }
                input.rightGrip_raw = 0f;
                try { if (right.IsHoldingSomething) right.ForceDrop(); } catch (Exception) { }
                yield return null;
                // the whole item, as the game destroys one (ItemDestroyerGate: the held Interactable's or the rigidbody's
                // object): its topmost root, the compound's once a magazine is in. Destroying only the firearm left the
                // compound and magazine behind with grab points of the destroyed firearm (the hover then threw)
                var root = gun != null ? gun.transform.root.gameObject : go;
                if (root != null && root.GetComponentInChildren<Player>() == null) Destroy(root);
                if (go != null && go != root) Destroy(go);
                yield return Wait(0.3f);
            }
            if (configs.Count == 0 || rightCtrl == null)
                Check("shots: firearms to fire", false, rightCtrl == null ? "the right controller was not found" : $"none of the {Loadouts.Length} firearm / round pairs is in the content");
            else
            {
                Check("shots: each firearm's shot plays its profile's clip on the right hand, following the envelope with no gap, to its end and not past it",
                    fired.Count >= 2 && problems.Count == 0, $"{fired.Count} of {configs.Count} fired: {string.Join(" | ", fired)}");
                Check("shots: every cartridge plays the same clip, as on Quest (no cartridge scaling)", fired.Count >= 2 && clipNames.Count == 1,
                    $"{fired.Count} fired; clips {string.Join(", ", clipNames)}");
                Check("shots: a hand that lets go mid-clip: the clip plays on", releaseResult.Contains("let go 0.1 s after the shot, the clips played on"), releaseResult);
            }

            if (shotClip == null)
            {
                // no shot fired: the shot clip from any firearm in the scene, for the rest
                foreach (var f in FindObjectsByType<FirearmBase>(FindObjectsInactive.Include, FindObjectsSortMode.None))
                    if ((shotClip = ShotClipOf(f)) != null) { shotFootlong = ShotFootlongClipOf(f); break; }
            }
            var oracle = OracleOf(shotClip);
            if (oracle == null || shotFootlong == null)
            {
                Check("setup: the shot clip", false, "no firearm with a shot profile");
                Finish(prevTrace, onShot);
                yield break;
            }

            // ---- the envelope table against the JSON
            var json = JsonOf(shotClip);
            var env = RecompHapticClips.EnvelopeOf(shotClip);
            float worst = 0f, worstAt = 0f;
            if (env != null)
                for (int i = 40; i < env.samples.Length; i++)
                {
                    float d = Mathf.Abs(env.samples[i] - oracle.At(Mathf.Min(i / 1000f, oracle.duration)));
                    if (d > worst) { worst = d; worstAt = i / 1000f; }
                }
            Check("envelope: the shot clip's 1 kHz table follows its breakpoints (after the first emphasis burst); the clip is the content's",
                env != null && worst < 0.002f && Mathf.Abs(env.duration - oracle.duration) < 0.0005f && shotClip.name == "wpn_Shot_Rifle308_N_1" && json.Length == 3921 && Fnv(json) == 0x8A42349Eu,
                $"'{shotClip.name}', JSON {json.Length} chars FNV {Fnv(json):X8}; duration {env?.duration:F3} s (breakpoints {oracle.duration:F3}); worst difference {worst:F4} at {worstAt:F3} s; first 20 ms {string.Join(" ", Enumerable.Range(0, 20).Select(i => env != null ? env.samples[i].ToString("F2") : "-"))}");

            // ---- burst: six shots' clips 0.1 s apart (Fire's own call)
            yield return Wait(0.8f);
            float b0 = Time.realtimeSinceStartup;
            var starts = new List<float>();
            for (int i = 0; i < 6; i++)
            {
                starts.Add(Time.realtimeSinceStartup);
                PlayClip(haptic, shotFootlong, Player.Handedness.Right);
                yield return Wait(0.1f);
            }
            yield return Wait(0.8f);
            var bs = Since(b0, 1);
            float lastStart = starts[starts.Count - 1];
            int restarts = 0, weak = 0;
            for (int i = 1; i < bs.Count; i++) if (bs[i].t < bs[i - 1].t) restarts++;
            foreach (var r in bs) if (r.rt > b0 + 0.02f && r.rt < lastStart + 0.25f && r.t > 0.015f && r.t < 0.255f && r.amp < 0.99f) weak++;
            var tail = bs.Where(r => r.rt >= lastStart - 0.001f).ToList();
            int firstTail = tail.FindIndex(r => r.t < 0.05f);
            string tailProblem = firstTail < 0 ? "no restart at the last shot" : StreamProblem(tail.Skip(firstTail).ToList(), oracle);
            Check("burst: the newest clip restarts at every shot, full strength between, the last one's decay to its end",
                restarts == 5 && weak == 0 && tailProblem == null, $"{bs.Count} impulses, {restarts} restarts, {weak} below 0.99 mid-burst (outside each restart's first 15 ms); after the last shot: {tailProblem ?? "ok"}");

            // ---- both hands
            yield return Wait(0.3f);
            float bo = Time.realtimeSinceStartup;
            PlayClip(haptic, shotFootlong, Player.Handedness.Both);
            yield return Wait(0.8f);
            var bl = Since(bo, 0); var br = Since(bo, 1);
            bool same = bl.Count == br.Count && bl.Zip(br, (a, b) => Mathf.Approximately(a.t, b.t) && Mathf.Approximately(a.amp, b.amp)).All(x => x);
            Check("both: the same impulses on each hand, the clip's envelope", same && StreamProblem(br, oracle) == null,
                $"left {Summary(bl)}; right {Summary(br)}; {StreamProblem(br, oracle) ?? "envelope ok"}");

            // ---- StopHaptics, and the application pausing
            float so = Time.realtimeSinceStartup;
            PlayClip(haptic, shotFootlong, Player.Handedness.Both);
            yield return Wait(0.1f);
            float stopAt = Time.realtimeSinceStartup;
            typeof(Haptic).GetMethod("StopHaptics")?.Invoke(haptic, null);
            yield return Wait(0.3f);
            var afterStop = recs.Where(r => r.rt > stopAt && r.t >= 0f).ToList();
            int stops = recs.Count(r => r.rt >= stopAt && r.t < 0f);
            Check("stop: StopHaptics stops both hands; nothing after", stops == 2 && afterStop.Count == 0 && RecompHapticClips.PlayingHands == 0,
                $"stop records {stops}, impulses after it {afterStop.Count}, playing hands {RecompHapticClips.PlayingHands}");
            PlayClip(haptic, shotFootlong, Player.Handedness.Right);
            yield return Wait(0.05f);
            float pauseAt = Time.realtimeSinceStartup;
            var comp = FindFirstObjectByType<RecompHapticClips>();
            comp?.GetType().GetMethod("OnApplicationPause", BindingFlags.Instance | BindingFlags.NonPublic)?.Invoke(comp, new object[] { true });
            yield return Wait(0.3f);
            Check("stop: the application pausing stops it", RecompHapticClips.PlayingHands == 0 && recs.Count(r => r.rt > pauseAt && r.t >= 0f) == 0 && recs.Count(r => r.rt >= pauseAt && r.t < 0f) == 2,
                $"playing hands {RecompHapticClips.PlayingHands}, impulses after {recs.Count(r => r.rt > pauseAt && r.t >= 0f)}");

            // ---- idle
            int frames0 = RecompHapticClips.FramesSent, recs0 = recs.Count;
            yield return Wait(0.5f);
            Check("idle: nothing playing, no work per frame", RecompHapticClips.PlayingHands == 0 && RecompHapticClips.FramesSent == frames0 && recs.Count == recs0,
                $"frames with impulses {RecompHapticClips.FramesSent - frames0}, records {recs.Count - recs0}");

            // ---- control: the hooks unset, the old pulse
            RecompHapticClips.Hook(false);
            int tc = trace.Count, rc = recs.Count;
            PlayClip(haptic, shotFootlong, Player.Handedness.Right);
            yield return Wait(0.3f);
            var lines = trace.Skip(tc).Select(kv => kv.Value).ToList();
            RecompHapticClips.Hook(true);
            Check("control: hooks unset: the old fixed pulse (0.5 for 50 ms), nothing from the clip player",
                lines.Any(l => Regex.IsMatch(l, @"^impulse amplitude 0[.,]5 duration 0[.,]05 hand Right")) && recs.Count == rc && RecompHapticClips.Hooked,
                $"trace: {string.Join(" | ", lines)}; clip player records {recs.Count - rc}; hooked again {RecompHapticClips.Hooked}");

            // ---- VR frame rates: the sender stepped on a made-up clock at 72, 90, 120, and 144 frames a second (the
            // desktop runs uncapped); each impulse holds until the next replaces it one frame later, as on a controller
            var rates = new List<string>();
            var handOver = new List<string>();
            bool ratesOk = true;
            var hammerClip = ClipNamed("G2Temp_HammerHit");
            var hammerOracle = OracleOf(hammerClip);
            var playClip = hammerClip != null ? typeof(Haptic).GetMethod("PlayHaptic", new[] { hammerClip.GetType(), typeof(Player.Handedness) }) : null;
            float clipArea = oracle.Area(0f, oracle.duration);
            foreach (int fps in new[] { 72, 90, 120, 144 })
            {
                float dt = 1f / fps;
                double sim = 1000.0;
                RecompHapticClips.TestClock = () => sim;
                for (int i = 0; i < 40; i++) { sim += dt; RecompHapticClips.Step(sim, dt); }   // the frame time settles
                int from = recs.Count;
                PlayClip(haptic, shotFootlong, Player.Handedness.Right);   // in a frame's Update; sent in its LateUpdate
                RecompHapticClips.Step(sim, dt);
                while (sim < 1000.0 + 40 * dt + oracle.duration + 0.1) { sim += dt; RecompHapticClips.Step(sim, dt); }
                RecompHapticClips.TestClock = null;
                var st = recs.Skip(from).Where(r => r.hand == 1 && r.t >= 0f).ToList();
                float worstD = 0f, worstT = 0f;
                double sent = 0;
                for (int i = 0; i < st.Count; i++)
                {
                    float hold = Mathf.Min(st[i].dur, i + 1 < st.Count ? dt : st[i].dur);
                    sent += st[i].amp * hold;
                    if (st[i].t >= 0.04f)
                    {
                        float d = Mathf.Abs(st[i].amp - oracle.MeanOver(st[i].t, st[i].t + hold));
                        if (d > worstD) { worstD = d; worstT = st[i].t; }
                    }
                }
                var end = st.Count > 0 ? st[st.Count - 1].t + st[st.Count - 1].dur : 0f;
                float ratio = (float)sent / clipArea;
                bool ok = st.Count > 0 && worstD <= 0.02f && Mathf.Abs(ratio - 1f) <= 0.03f && Mathf.Abs(end - oracle.duration) < 0.002f;
                ratesOk &= ok;
                rates.Add($"{fps} fps: {st.Count} impulses, worst {worstD:F3} at {worstT:F3} s, area {sent:F4} of {clipArea:F4} ({ratio * 100f:F1} %), last ends {end:F3} s");
                frameCounts[fps] = st.Count;

                // the hand-over: the shot clip, then in the same frame the hammer drop clip (a hammer-fired firearm:
                // Hammer fires, then plays its drop clip); heard: the hammer clip to its end (0.16 s), then the shot clip
                if (hammerClip == null || hammerOracle == null) { handOver.Add($"{fps} fps: no hammer clip"); ratesOk = false; continue; }
                sim = 2000.0;
                RecompHapticClips.TestClock = () => sim;
                for (int i = 0; i < 40; i++) { sim += dt; RecompHapticClips.Step(sim, dt); }
                double h0 = sim;
                int from2 = recs.Count;
                PlayClip(haptic, shotFootlong, Player.Handedness.Right);
                playClip?.Invoke(haptic, new object[] { hammerClip, Player.Handedness.Right });
                var simAt = new List<double>();
                RecompHapticClips.Step(sim, dt);
                while (simAt.Count < recs.Count - from2) simAt.Add(sim);
                while (sim < h0 + oracle.duration + 0.1)
                {
                    sim += dt;
                    RecompHapticClips.Step(sim, dt);
                    while (simAt.Count < recs.Count - from2) simAt.Add(sim);
                }
                RecompHapticClips.TestClock = null;
                var model = new List<KeyValuePair<double, Oracle>> { new KeyValuePair<double, Oracle>(h0, oracle), new KeyValuePair<double, Oracle>(h0, hammerOracle) };
                double heardArea = 0;
                HeardMean(model, h0, h0 + oracle.duration + 0.01, out double heardTime);
                heardArea = HeardMean(model, h0, h0 + oracle.duration + 0.01, out heardTime) * heardTime;
                float worstH = 0f, worstHAt = 0f, lowest = 1f, lowestAt = 0f;
                double sentH = 0, lastEnd = 0;
                for (int i = 0; i < recs.Count - from2; i++)
                {
                    var r = recs[from2 + i];
                    if (r.hand != 1 || r.t < 0f) continue;
                    double at = simAt[i];
                    double next = i + 1 < recs.Count - from2 ? simAt[i + 1] : at + r.dur;
                    double hold = System.Math.Min(r.dur, next - at);
                    sentH += r.amp * hold;
                    lastEnd = at + r.dur;
                    if (at - h0 < 0.004) continue;   // the clips' first 4 ms (the content's 1 kHz grid)
                    float m = HeardMean(model, at, at + hold, out _);
                    float d = Mathf.Abs(r.amp - m);
                    if (d > worstH) { worstH = d; worstHAt = (float)(at - h0); }
                    if (r.amp - m < lowest) { lowest = r.amp - m; lowestAt = (float)(at - h0); }
                }
                float ratioH = (float)(sentH / heardArea);
                bool okH = worstH <= 0.02f && Mathf.Abs(ratioH - 1f) <= 0.03f && System.Math.Abs(lastEnd - h0 - oracle.duration) < 0.002;
                ratesOk &= okH;
                handOver.Add($"{fps} fps: worst {worstH:F3} at {worstHAt:F3} s, lowest against the heard mean {lowest:+0.000;-0.000} at {lowestAt:F3} s, area {sentH:F4} of the heard {heardArea:F4} ({ratioH * 100f:F1} %), last ends {lastEnd - h0:F3} s");
            }
            RecompHapticClips.StopAll();
            Check("frame rates: at 72, 90, 120, and 144 fps each impulse is the mean of what is heard until the next one (the shot clip; the hand-over from a hammer clip to the shot clip), and the area sent is what is heard",
                ratesOk, "shot clip: " + string.Join("; ", rates) + " | hammer clip then shot clip: " + string.Join("; ", handOver));

            Variants(haptic, shotFootlong, oracle, hammerClip, hammerOracle, playClip);
            yield return DefaultChoice(haptic, shotFootlong, oracle);
            yield return WineDefault(haptic, shotFootlong);
            Finish(prevTrace, onShot);
        }

        // a made-up controller for the game's input (ControllerProfiles.TestSource): its name and maker, no inputs
        sealed class FakeController : ControllerProfiles.Source
        {
            readonly string name, maker;
            public FakeController(string name, string maker) { this.name = name; this.maker = maker; }
            public override string Name => name;
            public override string Manufacturer => maker;
            public override bool TryGetBool(string usage, out bool value) { value = false; return false; }
            public override bool TryGetFloat(string usage, out float value) { value = 0f; return false; }
            public override bool TryGetVector2(string usage, out Vector2 value) { value = default; return false; }
        }

        // ---- the default render per controller (no -pcvr-haptic-render): the kit's simulated controllers (the names
        // the runtimes give, as ControllerProfilesProbe's table has them) read by the game's input, the OpenXR system
        // made up as RecompSenseThumb's seam allows; then a shot on the made-up clock: with a frequency or without
        IEnumerator DefaultChoice(Haptic haptic, FootlongHapticClip shotFootlong, Oracle oracle)
        {
            Action shot = () => PlayClip(haptic, shotFootlong, Player.Handedness.Right);
            var hzRecs = new List<float>();
            RecompHapticClips.TestSinkHz = (h, t, a, hz, d, w) => { if (h == 1 && t >= 0f) hzRecs.Add(hz); };
            var cases = new[]
            {
                ("Touch", "Oculus Touch Controller OpenXR", "Oculus", "SteamVR/OpenXR : oculus", RecompHapticClips.RenderMode.Auto, RecompHapticClips.RenderMode.Frequency),
                ("Touch Plus", "Meta Quest Touch Plus Controller OpenXR", "Oculus", "Oculus Quest 3", RecompHapticClips.RenderMode.Auto, RecompHapticClips.RenderMode.Frequency),
                ("Index", "Index Controller OpenXR", "Valve", "SteamVR/OpenXR : lighthouse", RecompHapticClips.RenderMode.Auto, RecompHapticClips.RenderMode.Amplitude),
                ("Sense presented as Touch", "Oculus Touch Controller OpenXR", "Oculus", "SteamVR/OpenXR : playstation_vr2", RecompHapticClips.RenderMode.Auto, RecompHapticClips.RenderMode.Amplitude),
                ("Touch, amplitude forced", "Oculus Touch Controller OpenXR", "Oculus", "SteamVR/OpenXR : oculus", RecompHapticClips.RenderMode.Amplitude, RecompHapticClips.RenderMode.Amplitude),
                ("Index, frequency forced", "Index Controller OpenXR", "Valve", "SteamVR/OpenXR : lighthouse", RecompHapticClips.RenderMode.Frequency, RecompHapticClips.RenderMode.Frequency),
            };
            var notes = new List<string>();
            bool ok = true;
            foreach (var c in cases)
            {
                var fake = new FakeController(c.Item2, c.Item3);
                ControllerProfiles.TestSource = h => fake;
                RecompSenseThumb.SetTestSystem(c.Item4);
                RecompHapticClips.Mode = c.Item5;
                yield return Wait(0.3f);   // the game's input reads the controller
                var chosen = RecompHapticClips.RenderFor(1);
                hzRecs.Clear();
                SimRun(1f / 90, 7000.0, oracle.duration + 0.1, Ev(0, shot));
                bool withHz = hzRecs.Count > 0 && hzRecs.All(x => x > 0f), without = hzRecs.Count > 0 && hzRecs.All(x => x == 0f);
                bool k = chosen == c.Item6 && (c.Item6 == RecompHapticClips.RenderMode.Frequency ? withHz : without);
                ok &= k;
                notes.Add($"{c.Item1}: profile {ControllerProfiles.Key(ControllerProfiles.RightProfile)}, {chosen.ToString().ToLowerInvariant()}"
                          + (c.Item5 == RecompHapticClips.RenderMode.Auto ? $" ('{RecompHapticClips.ChoiceReason(1)}')" : " (forced)")
                          + $", {hzRecs.Count(x => x > 0f)} of {hzRecs.Count} impulses with a frequency{(k ? "" : " FAIL")}");
            }
            ControllerProfiles.TestSource = null;
            RecompSenseThumb.SetTestSystem(null);
            RecompHapticClips.Mode = RecompHapticClips.RenderMode.Amplitude;
            RecompHapticClips.TestSinkHz = null;
            RecompHapticClips.StopAll();
            Check("default: without -pcvr-haptic-render, Quest Touch controllers render frequency, others amplitude (a PS VR2 Sense seen as Touch too); a given value forces every controller",
                ok, string.Join("; ", notes));
        }

        // ---- under Wine or Proton (#579): Wine made up (RecompWine.SetTest), the controllers and the OpenXR system as in
        // DefaultChoice, then a shot through the game on real time: the fixed pulse in the Haptic trace with nothing from
        // the clip player and the hooks unset, or the clip's impulses with the hooks set
        IEnumerator WineDefault(Haptic haptic, FootlongHapticClip shotFootlong)
        {
            const RecompHapticClips.ClipsChoice Default = RecompHapticClips.ClipsChoice.Default, On = RecompHapticClips.ClipsChoice.On, Off = RecompHapticClips.ClipsChoice.Off;
            string here = RecompWine.Version;
            Check("wine: this desktop is not Wine (ntdll has no wine_get_version)", here == null && !RecompWine.Running, here == null ? "not Wine" : "Wine " + here);
            Check("wine: -pcvr-haptic-clips: none Default, off Off, on or any other value On; the fixed pulse only for off, or for none under Wine with a PS VR2 Sense",
                RecompHapticClips.ParseClips(new[] { "x.exe" }) == Default && RecompHapticClips.ParseClips(null) == Default
                && RecompHapticClips.ParseClips(new[] { "x.exe", "-pcvr-haptic-clips" }) == Default
                && RecompHapticClips.ParseClips(new[] { "-PCVR-HAPTIC-CLIPS", "OFF" }) == Off
                && RecompHapticClips.ParseClips(new[] { "-pcvr-haptic-clips", "on" }) == On && RecompHapticClips.ParseClips(new[] { "-pcvr-haptic-clips", "loud" }) == On
                && RecompHapticClips.FixedPulseFor(Default, true, true) && !RecompHapticClips.FixedPulseFor(Default, false, true)
                && !RecompHapticClips.FixedPulseFor(Default, true, false) && !RecompHapticClips.FixedPulseFor(On, true, true)
                && RecompHapticClips.FixedPulseFor(Off, false, false) && RecompHapticClips.FixedPulseFor(Off, true, true),
                "none, null, no value, OFF, on, loud; Default under Wine with Sense, Windows with Sense, Wine with others, On, Off");

            var prevRequested = RecompHapticClips.Requested;
            var cases = new[]
            {
                // name, controller, maker, OpenXR system, Wine's version (null: Windows), the switch, the fixed pulse expected
                ("Sense under Wine", "Oculus Touch Controller OpenXR", "Oculus", "SteamVR/OpenXR : playstation_vr2", "11.0", Default, true),
                ("Sense under Wine, -pcvr-haptic-clips on", "Oculus Touch Controller OpenXR", "Oculus", "SteamVR/OpenXR : playstation_vr2", "11.0", On, false),
                ("Index under Wine", "Index Controller OpenXR", "Valve", "SteamVR/OpenXR : lighthouse", "11.0", Default, false),
                ("Touch under Wine", "Oculus Touch Controller OpenXR", "Oculus", "SteamVR/OpenXR : oculus", "11.0", Default, false),
                ("Sense under Wine again", "Oculus Touch Controller OpenXR", "Oculus", "SteamVR/OpenXR : playstation_vr2", "11.0", Default, true),
                ("Sense on Windows", "Oculus Touch Controller OpenXR", "Oculus", "SteamVR/OpenXR : playstation_vr2", null, Default, false),
                ("Touch on Windows", "Oculus Touch Controller OpenXR", "Oculus", "SteamVR/OpenXR : oculus", null, Default, false),
            };
            var notes = new List<string>();
            bool ok = true;
            foreach (var c in cases)
            {
                var fake = new FakeController(c.Item2, c.Item3);
                ControllerProfiles.TestSource = h => fake;
                RecompSenseThumb.SetTestSystem(c.Item4);
                RecompWine.SetTest(c.Item5);
                RecompHapticClips.Requested = c.Item6;
                yield return Wait(0.3f);   // the game's input reads the controller
                RecompHapticClips.DecideWine();
                int tc = trace.Count, rc = recs.Count;
                PlayClip(haptic, shotFootlong, Player.Handedness.Right);
                yield return Wait(0.7f);   // the shot clip runs 0.56 s
                var lines = trace.Skip(tc).Select(kv => kv.Value).ToList();
                bool pulse = lines.Any(l => Regex.IsMatch(l, @"^impulse amplitude 0[.,]5 duration 0[.,]05 hand Right"));
                int clipRecs = recs.Skip(rc).Count(r => r.hand == 1 && r.t >= 0f);
                bool k = c.Item7 ? pulse && clipRecs == 0 && !RecompHapticClips.Hooked && RecompHapticClips.WineFixedPulse
                    : !pulse && clipRecs > 0 && RecompHapticClips.Hooked && !RecompHapticClips.WineFixedPulse;
                ok &= k;
                notes.Add($"{c.Item1}: profile {ControllerProfiles.Key(ControllerProfiles.RightProfile)}, hooks {(RecompHapticClips.Hooked ? "set" : "unset")}, fixed pulse {(pulse ? "sent" : "not sent")}, clip impulses {clipRecs}{(k ? "" : " FAIL")}");
                RecompHapticClips.StopAll();
            }
            // back as on this desktop: Windows, no switch, the hooks set
            RecompWine.SetTest(null);
            RecompHapticClips.Requested = prevRequested;
            RecompHapticClips.DecideWine();
            RecompWine.ClearTest();
            ControllerProfiles.TestSource = null;
            RecompSenseThumb.SetTestSystem(null);
            RecompHapticClips.StopAll();
            bool back = RecompHapticClips.Hooked && !RecompHapticClips.WineFixedPulse && !RecompWine.Running;
            Check("wine: under Wine a PS VR2 Sense gets the old fixed pulse (0.5 for 50 ms) with the hooks unset, -pcvr-haptic-clips on keeps the clips, other controllers and Windows keep the clips",
                ok && back, string.Join("; ", notes) + $"; afterwards hooks {(RecompHapticClips.Hooked ? "set" : "unset")}, Wine {(RecompWine.Running ? "made up still" : "not made up")}");
        }

        // ---- the made-up clock: settle 40 frames, then frames of dt for span seconds; each event (seconds after the
        // first frame, an action) happens in a frame's Update before that frame's step. The events' clock times.
        double simClock;

        List<double> SimRun(float dt, double t0, double span, params KeyValuePair<double, Action>[] events)
        {
            simClock = t0;
            RecompHapticClips.TestClock = () => simClock;
            for (int i = 0; i < 40; i++) { simClock += dt; RecompHapticClips.Step(simClock, dt); }
            double s0 = simClock;
            var at = new List<double>();
            int e = 0;
            while (simClock < s0 + span)
            {
                while (e < events.Length && simClock - s0 >= events[e].Key - 1e-9) { at.Add(simClock); events[e].Value(); e++; }
                RecompHapticClips.Step(simClock, dt);
                simClock += dt;
            }
            RecompHapticClips.Step(simClock, dt);
            RecompHapticClips.TestClock = null;
            return at;
        }

        static KeyValuePair<double, Action> Ev(double at, Action a) => new KeyValuePair<double, Action>(at, a);

        // ---- the variants (-pcvr-haptic-render, -pcvr-haptic-update) on the made-up clock at 72, 90, 120, 144 fps
        void Variants(Haptic haptic, FootlongHapticClip shotFootlong, Oracle oracle, ScriptableObject hammerClip, Oracle hammerOracle, MethodInfo playClip)
        {
            var fpsList = new[] { 72, 90, 120, 144 };
            Action shot = () => PlayClip(haptic, shotFootlong, Player.Handedness.Right);
            var hzRecs = new List<float[]>();   // clip time, amplitude, frequency, duration, window
            RecompHapticClips.TestSinkHz = (h, t, a, hz, d, w) => { if (h == 1 && t >= 0f) hzRecs.Add(new[] { t, a, hz, d, w }); };

            // frequency: the impulses of before, each with the frequency the Touch Plus renderer plays over its window
            RecompHapticClips.Mode = RecompHapticClips.RenderMode.Frequency;
            var notes = new List<string>();
            bool ok = true;
            float hzLo = 999f, hzHi = 0f;
            foreach (int fps in fpsList)
            {
                hzRecs.Clear();
                SimRun(1f / fps, 3000.0, oracle.duration + 0.1, Ev(0, shot));
                float worstHz = 0f, worstHzAt = 0f, worstA = 0f;
                int none = 0;
                foreach (var r in hzRecs)
                {
                    float t = r[0], hz = r[2], w = r[4];
                    if (hz <= 0f) { none++; continue; }
                    if (t >= 0.004f)
                    {
                        float d = Mathf.Abs(hz - oracle.HeardHz(t, t + w));
                        if (d > worstHz) { worstHz = d; worstHzAt = t; }
                    }
                    if (t >= 0.04f) worstA = Mathf.Max(worstA, Mathf.Abs(r[1] - oracle.MeanOver(t, t + w)));
                    if (t >= 0.02f && t <= 0.26f) { hzLo = Mathf.Min(hzLo, hz); hzHi = Mathf.Max(hzHi, hz); }
                }
                bool k = hzRecs.Count > 0 && none == 0 && worstHz <= 1f && worstA <= 0.02f;
                ok &= k;
                notes.Add($"{fps} fps: {hzRecs.Count} impulses, {none} without a frequency, worst {worstHz:F2} Hz at {worstHzAt:F3} s, amplitude worst {worstA:F3}");
            }
            Check("variants: frequency: each impulse carries the frequency Touch Plus plays over its window (55 + 145 x the envelope, a burst's 55 to 165 Hz weighted in), within 1 Hz; amplitudes as before",
                ok, $"shot clip at full strength {hzLo:F0}-{hzHi:F0} Hz; " + string.Join("; ", notes));

            // hold: fewer impulses, no gap, the area kept
            RecompHapticClips.Mode = RecompHapticClips.RenderMode.Amplitude;
            RecompHapticClips.Updates = RecompHapticClips.UpdateMode.Hold;
            notes.Clear();
            ok = true;
            float clipArea = oracle.Area(0f, oracle.duration);
            foreach (int fps in fpsList)
            {
                int from = recs.Count;
                SimRun(1f / fps, 3500.0, oracle.duration + 0.1, Ev(0, shot));
                var st = recs.Skip(from).Where(r => r.hand == 1 && r.t >= 0f).ToList();
                string gap = null;
                float worst = 0f, worstAt = 0f;
                double area = 0;
                for (int i = 0; i < st.Count; i++)
                {
                    double held = i + 1 < st.Count ? System.Math.Min(st[i].dur, st[i + 1].rt - st[i].rt) : st[i].dur;
                    area += st[i].amp * held;
                    if (i + 1 < st.Count && st[i + 1].rt > st[i].rt + st[i].dur + 0.003f && gap == null) gap = $"a gap after {st[i].t + st[i].dur:F3} s";
                    if (st[i].t >= 0.04f)
                    {
                        float d = Mathf.Abs(st[i].amp - oracle.MeanOver(st[i].t, st[i].t + (float)held));
                        if (d > worst) { worst = d; worstAt = st[i].t; }
                    }
                }
                float end = st.Count > 0 ? st[st.Count - 1].t + st[st.Count - 1].dur : 0f;
                float ratio = (float)area / clipArea;
                frameCounts.TryGetValue(fps, out int perFrame);
                bool k = st.Count > 0 && (perFrame == 0 || st.Count < perFrame) && gap == null && worst <= 0.06f && Mathf.Abs(ratio - 1f) <= 0.05f && Mathf.Abs(end - oracle.duration) < 0.002f;
                ok &= k;
                notes.Add($"{fps} fps: {st.Count} impulses (one per frame: {perFrame}), {gap ?? "no gap"}, worst {worst:F3} at {worstAt:F3} s against the mean over its hold, area {ratio * 100f:F1} %, last ends {end:F3} s");
            }
            RecompHapticClips.Updates = RecompHapticClips.UpdateMode.Frame;
            Check("variants: hold: fewer impulses than one per frame, no gap, each within 0.06 of the mean over its hold, the area within 5 %, to the clip's end",
                ok, string.Join("; ", notes));

            // pcm: the Touch Plus renderer streamed a few frames ahead, against the model sample by sample
            RecompHapticClips.Mode = RecompHapticClips.RenderMode.Pcm;
            RecompHapticClips.TestPcm = PcmSink;
            RecompHapticClips.TestPcmRate = 2000f;
            notes.Clear();
            ok = true;
            string pitch = "";
            foreach (int fps in fpsList)
            {
                chunks.Clear();
                int from = recs.Count;
                var at = SimRun(1f / fps, 4000.0, oracle.duration + 0.1, Ev(0, shot));
                var cs = chunks.Where(c => c.hand == 1).ToList();
                var srcs = new List<KeyValuePair<double, Oracle>> { new KeyValuePair<double, Oracle>(at[0], oracle) };
                string p = PcmStreamProblem(cs, srcs, 1f / fps, out float w, out int n);
                int impulses = recs.Skip(from).Count(r => r.t >= 0f), other = chunks.Count(c => c.hand != 1);
                if (p == null && (impulses > 0 || other > 0)) p = $"{impulses} impulses and {other} chunks on the left hand as well";
                ok &= p == null;
                notes.Add($"{fps} fps: {cs.Count} chunks, {n} samples, worst {w:F4}; {p ?? "ok"}");
                if (fps == 90 && cs.Count > 0)
                {
                    // the pitch heard at full strength: zero crossings from 20 to 260 ms
                    var all = cs.SelectMany(c => c.s).ToArray();
                    int a = Mathf.RoundToInt(0.02f * 2000f), b = Mathf.Min(all.Length - 1, Mathf.RoundToInt(0.26f * 2000f)), z = 0;
                    for (int i = a; i < b; i++) if ((all[i] < 0f) != (all[i + 1] < 0f)) z++;
                    pitch = $"the shot clip at full strength is a {z / 2f / 0.24f:F0} Hz wave; ";
                }
            }
            // a hammer clip and the shot clip in the same frame: the hammer clip heard to its end, then the shot clip
            string handOver = "no hammer clip";
            bool hok = false;
            if (hammerClip != null && hammerOracle != null && playClip != null)
            {
                chunks.Clear();
                var at = SimRun(1f / 90, 4500.0, oracle.duration + 0.1, Ev(0, () => { shot(); playClip.Invoke(haptic, new object[] { hammerClip, Player.Handedness.Right }); }));
                var srcs = new List<KeyValuePair<double, Oracle>> { new KeyValuePair<double, Oracle>(at[0], oracle), new KeyValuePair<double, Oracle>(at[0], hammerOracle) };
                string p = PcmStreamProblem(chunks.Where(c => c.hand == 1).ToList(), srcs, 1f / 90, out float w, out int n);
                hok = p == null;
                handOver = $"{n} samples, worst {w:F4}; {p ?? "ok"}";
            }
            // a second shot 0.1 s in: the queued samples replaced from its start
            chunks.Clear();
            var at2 = SimRun(1f / 90, 5000.0, 0.1 + oracle.duration + 0.1, Ev(0, shot), Ev(0.1, shot));
            var cs2 = chunks.Where(c => c.hand == 1).ToList();
            var srcs2 = at2.Select(x => new KeyValuePair<double, Oracle>(x, oracle)).ToList();
            string p2 = PcmStreamProblem(cs2, srcs2, 1f / 90, out float w2, out int n2);
            int replaces = cs2.Count(c => !c.append);
            if (p2 == null && (replaces != 2 || at2.Count != 2 || System.Math.Abs(cs2.Last(c => !c.append).start - at2[1]) > 1e-6)) p2 = $"{replaces} replacing chunks";
            Check("variants: pcm: the Touch Plus renderer (a 55 to 200 Hz sine after the frequency envelope, bursts 55 to 165 Hz sine to square, ducked by half) streamed ahead without a gap, sample by sample against the model, to the clip's end; a new clip replaces the queue from its start",
                ok && hok && p2 == null, pitch + string.Join("; ", notes) + $" | hammer then shot: {handOver} | second shot 0.1 s in: {cs2.Count} chunks, {replaces} replacing, worst {w2:F4}; {p2 ?? "ok"}");

            // stop: StopHaptics mid-stream stops both hands and nothing is queued after
            chunks.Clear();
            int fromS = recs.Count;
            var at3 = SimRun(1f / 90, 5500.0, 0.4, Ev(0, shot), Ev(0.1, RecompHapticClips.StopAll));
            double stopAt = at3.Count > 1 ? at3[1] : double.MaxValue;
            int after = chunks.Count(c => c.stepNow > stopAt - 1e-9), stops = recs.Skip(fromS).Count(r => r.t < 0f);
            Check("variants: pcm: a stop mid-stream stops both hands; nothing queued after it",
                at3.Count == 2 && chunks.Count > 0 && after == 0 && stops == 2 && RecompHapticClips.PlayingHands == 0,
                $"chunks before the stop {chunks.Count - after}, after {after}, stop records {stops}, playing hands {RecompHapticClips.PlayingHands}");

            // pcm where the runtime does not offer it (this desktop): impulses with the frequency, and the reason logged
            RecompHapticClips.TestPcm = null;
            hzRecs.Clear();
            SimRun(1f / 90, 6000.0, oracle.duration + 0.1, Ev(0, shot));
            Check("variants: pcm without the runtime's PCM extension (the desktop): impulses with the clip's frequency instead",
                hzRecs.Count > 0 && hzRecs.All(r => r[2] > 0f) && RecompHapticClips.PcmDisabled && RecompHapticClips.Effective == RecompHapticClips.RenderMode.Frequency,
                $"{hzRecs.Count} impulses, {hzRecs.Count(r => r[2] > 0f)} with a frequency; effective {RecompHapticClips.Effective}; {RecompHapticClips.PcmProblem ?? "PCM not refused"}");

            RecompHapticClips.StopAll();
            RecompHapticClips.TestSinkHz = null;
            RecompHapticClips.Mode = RecompHapticClips.RenderMode.Amplitude;
            RecompHapticClips.Updates = RecompHapticClips.UpdateMode.Frame;
        }

        void Finish(Action<string> prevTrace, UnityEngine.Events.UnityAction<EventTracker.EventType, object, object[]> onShot)
        {
            RecompHapticClips.TestSink = null;
            RecompHapticClips.TestSinkHz = null;
            RecompHapticClips.TestPcm = null;
            RecompHapticClips.TestClock = null;
            RecompHapticClips.TestStarted = null;
            RecompHapticClips.Mode = prevMode;
            RecompHapticClips.Updates = prevUpdates;
            Haptic.PortTrace = prevTrace;
            try { Singleton<EventTracker>.I.OnEventTracked.RemoveListener(onShot); } catch (Exception) { }
            DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = new Pose(new Vector3(0.22f, 1.0f, 0.3f), Quaternion.identity);
            if (setPoseOverride) Footlong.Platforms.PCVRPlatform.ControllerPoseOverride = null;
            Log($"{passed} passed, {failed} failed");
        }
    }
}
