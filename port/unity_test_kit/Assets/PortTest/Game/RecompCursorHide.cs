using System;
using System.Runtime.InteropServices;
using UnityEngine;

namespace PortTest
{
    // The mouse pointer over the game window (a PC-only matter: the headset build has no pointer).
    //   - After IdleSeconds without mouse movement or a mouse button, the pointer is hidden over the game window, so it
    //     does not sit in the picture of a screen recording. The next movement or button press shows it again.
    //   - The clock is real time: a paused game hides it just the same.
    //   - The pointer is read from Windows (its position on the screen and the three buttons), not from an input
    //     system, so it works whether or not the window has the focus and whatever input handling the game uses.
    //   - Unity hides the pointer only while it is over this window; elsewhere on the desktop it is untouched.
    //   - -pcvr-cursor-hide off: the pointer is never hidden.
    // RecompRuntime calls Boot once and Tick every frame.
    public static class RecompCursorHide
    {
        public const string Switch = "-pcvr-cursor-hide";
        public const float IdleSeconds = 2f;

        public struct MouseSample
        {
            public bool Valid;      // false: Windows gave no position this frame (a locked desktop); nothing changes
            public int X, Y;        // screen pixels
            public bool Button;     // left, right, or middle held
        }

        /// <summary>A made-up mouse for the probe; null in play.</summary>
        public static Func<MouseSample> TestSource;

        /// <summary>False with -pcvr-cursor-hide off.</summary>
        public static bool Enabled { get; private set; } = true;

        /// <summary>True while this class keeps the pointer hidden.</summary>
        public static bool Hidden { get; private set; }

        public static int Hides { get; private set; }
        public static int Shows { get; private set; }

        const float PollInterval = 0.1f;

        static bool started;
        static MouseSample last;
        static float lastActivity;
        static float nextPoll;

        /// <summary>-pcvr-cursor-hide off (case-insensitive) turns it off; anything else or nothing: on.</summary>
        public static bool ParseSwitch(string[] args)
        {
            if (args == null) return true;
            for (int i = 0; i < args.Length - 1; i++)
                if (string.Equals(args[i], Switch, StringComparison.OrdinalIgnoreCase))
                    return !string.Equals((args[i + 1] ?? "").Trim(), "off", StringComparison.OrdinalIgnoreCase);
            return true;
        }

        public static void Boot()
        {
            Enabled = ParseSwitch(Environment.GetCommandLineArgs());
            Debug.Log(Enabled
                ? $"[Recomp] cursor: hidden over the game window after {IdleSeconds:0.#} s without mouse movement ({Switch} off keeps it)"
                : $"[Recomp] cursor: always shown ({Switch} off)");
        }

        public static void Tick()
        {
            if (!Enabled) return;
            float now = Time.realtimeSinceStartup;
            if (TestSource == null)
            {
                if (now < nextPoll)
                {
                    if (Hidden && Cursor.visible) Cursor.visible = false;
                    return;
                }
                nextPoll = now + PollInterval;
            }
            var m = Read();
            if (!started)
            {
                started = true;
                last = m;
                lastActivity = now;
                return;
            }
            bool active = m.Valid && (m.Button || (last.Valid && (m.X != last.X || m.Y != last.Y)));
            if (m.Valid) last = m;
            if (active)
            {
                lastActivity = now;
                if (Hidden) Show();
            }
            else if (!Hidden)
            {
                if (now - lastActivity >= IdleSeconds) Hide();
            }
            else if (Cursor.visible) Cursor.visible = false;   // something else showed it while the mouse was still
        }

        static void Hide()
        {
            Hidden = true;
            Hides++;
            Cursor.visible = false;
        }

        static void Show()
        {
            Hidden = false;
            Shows++;
            Cursor.visible = true;
        }

        /// <summary>The probe: turn the feature on or off as the switch would, from a clean state.</summary>
        public static void SetEnabledForTest(bool enabled)
        {
            if (Hidden) Show();
            Enabled = enabled;
            started = false;
            nextPoll = 0f;
        }

        static MouseSample Read()
        {
            if (TestSource != null) return TestSource();
            var s = new MouseSample();
            try
            {
                s.Valid = GetCursorPos(out var p);
                s.X = p.X;
                s.Y = p.Y;
                s.Button = Down(0x01) || Down(0x02) || Down(0x04);   // VK_LBUTTON, VK_RBUTTON, VK_MBUTTON
            }
            catch (Exception)
            {
                s.Valid = false;   // not on Windows: the pointer is left alone
            }
            return s;
        }

        static bool Down(int key) => (GetAsyncKeyState(key) & 0x8000) != 0;

        [StructLayout(LayoutKind.Sequential)]
        struct Point { public int X, Y; }

        [DllImport("user32.dll")] static extern bool GetCursorPos(out Point p);
        [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
    }
}
