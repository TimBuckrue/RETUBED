// Port-added (port/REPAIRS.md #573) - NOT recovered code: the debug switch -no-muzzle-flash, and a report of every
// light flash the game asks MuzzleFlashManager for (the Play (Debug) log's SHOT lines).
//
// -no-muzzle-flash on the game's command line keeps the scene's one realtime muzzle flash light ("Muzzle Flash Light",
// MuzzleFlashManager's light) switched off for the whole start: MuzzleFlashManager.BeginRendering, the only code that
// switches that light on, switches it off before every camera's render instead and returns. The light flashes are
// still listed and fade as before; the flash mesh, the smoke, the sound, the recoil, and everything else a shot does are
// unchanged. A debug switch for one test (does a crash need the light); never on unless given.
// Without the switch: Off is false, BeginRendering runs as the game wrote it, and Report is one null check when nothing
// listens (the debug log listens only in a Play (Debug) start).
//
// Two more debug switches for the same report (2026-12-17), each off unless given, applied by Adjust, the last statement
// of BeginRendering, to the light as the game left it for that render (only when it is on):
//   -muzzle-light-tiny  range 0.01 m: the light is on, culled, and uploaded as before, but lights almost no pixel
//   -muzzle-light-dark  intensity 0.0001 (not 0: a light of intensity 0 may be left out by Unity's light culling, and
//                       then it would not reach the shaders at all): the light covers the same light tiles and depth
//                       bins, so the shaders run the same light loops, with no visible colour
// -no-muzzle-flash wins over both (BeginRendering returns before Adjust).
using System;
using UnityEngine;

namespace Footlong.PortCompat
{
	public static class PortMuzzleLight
	{
		public const string Switch = "-no-muzzle-flash";

		/// <summary>The switch is on the command line (read once).</summary>
		public static readonly bool Off = Read(Environment.GetCommandLineArgs());

		public const string TinySwitch = "-muzzle-light-tiny";
		public const string DarkSwitch = "-muzzle-light-dark";
		public const float TinyRange = 0.01f;
		public const float DarkIntensity = 0.0001f;

		/// <summary>-muzzle-light-tiny is on the command line (read once): the light keeps a range of 0.01 m.</summary>
		public static readonly bool Tiny = Read(Environment.GetCommandLineArgs(), TinySwitch);

		/// <summary>-muzzle-light-dark is on the command line (read once): the light keeps intensity 0.0001.</summary>
		public static readonly bool Dark = Read(Environment.GetCommandLineArgs(), DarkSwitch);

		/// <summary>(position, intensity, radius, duration): every light flash asked for, before the game's own check
		/// (no light is made unless all three are above 0), whatever Off says.</summary>
		public static event Action<Vector3, float, float, float> Requested;

		public static bool Read(string[] args)
		{
			return Read(args, Switch);
		}

		public static bool Read(string[] args, string name)
		{
			if (args == null)
			{
				return false;
			}
			foreach (string a in args)
			{
				if (string.Equals(a, name, StringComparison.OrdinalIgnoreCase))
				{
					return true;
				}
			}
			return false;
		}

		[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
		private static void AtStart()
		{
			if (Off)
			{
				Debug.Log("[Recomp] -no-muzzle-flash: the muzzle flash light stays off for this start (a debug switch; the flash, the smoke, and everything else a shot does are unchanged)");
			}
			if (Tiny && !Off)
			{
				Debug.Log("[Recomp] -muzzle-light-tiny: the muzzle flash light comes on as in the game with a range of 0.01 m for this start (a debug switch)");
			}
			if (Dark && !Off)
			{
				Debug.Log("[Recomp] -muzzle-light-dark: the muzzle flash light comes on as in the game with intensity 0.0001 for this start (a debug switch)");
			}
		}

		/// <summary>BeginRendering's last statement: the light as the game left it for this render, made tiny or dark when
		/// a switch says so (only while it is on). Without the switches it returns at the first check.</summary>
		public static void Adjust(Light light)
		{
			if (!Tiny && !Dark)
			{
				return;
			}
			if (light == null || !light.enabled)
			{
				return;
			}
			if (Tiny)
			{
				light.range = TinyRange;
			}
			if (Dark)
			{
				light.intensity = DarkIntensity;
			}
		}

		public static void Report(Vector3 position, float intensity, float radius, float duration)
		{
			Action<Vector3, float, float, float> handlers = Requested;
			if (handlers == null)
			{
				return;
			}
			foreach (Delegate d in handlers.GetInvocationList())
			{
				try
				{
					((Action<Vector3, float, float, float>)d)(position, intensity, radius, duration);
				}
				catch (Exception ex)
				{
					Debug.LogException(ex);
				}
			}
		}
	}
}
