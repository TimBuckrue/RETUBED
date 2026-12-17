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
using System;
using UnityEngine;

namespace Footlong.PortCompat
{
	public static class PortMuzzleLight
	{
		public const string Switch = "-no-muzzle-flash";

		/// <summary>The switch is on the command line (read once).</summary>
		public static readonly bool Off = Read(Environment.GetCommandLineArgs());

		/// <summary>(position, intensity, radius, duration): every light flash asked for, before the game's own check
		/// (no light is made unless all three are above 0), whatever Off says.</summary>
		public static event Action<Vector3, float, float, float> Requested;

		public static bool Read(string[] args)
		{
			if (args == null)
			{
				return false;
			}
			foreach (string a in args)
			{
				if (string.Equals(a, Switch, StringComparison.OrdinalIgnoreCase))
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
