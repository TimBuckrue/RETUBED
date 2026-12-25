// Port-added (port/REPAIRS.md #586) - NOT recovered code: a silent repair, on by default (shipped in RETUBED 0.3.1);
// -carrier-feed-at-crossing off on the game's command line turns it off for a comparison.
//
// A closing bolt loads a breech from its round carrier (a shotgun's lifter) in the one bolt step that crosses the
// breech's load threshold, and only if the carrier's animation at the END of that step lies in the carrier's chamberable
// animation range. The bolt steps once per frame up to 10 ms (two halves up to 20 ms, then 10 ms steps), so at frame
// lengths near 8 to 10 ms (100 to 120 Hz) a fast closing bolt can cross the threshold with the carrier still up and end
// the same step with the carrier already below its range: the shell stays on the carrier and the chamber stays empty.
// At 72 and 90 Hz the steps are halves (about 7 and 5.6 ms) and land inside the window; only a frame shorter than the
// rate's own (under 10 ms) gives one long step there too.
//
// The repair: the load crossing also tests the carrier's animation AT the crossing (the threshold position, with
// the carrier's forward / rearward blend as it stood before the step and the same hold-open cap): the test the frame
// length decides no longer depends on where the step ends. Only a load the game's own test refused and the crossing
// test allows changes; every load the game makes it still makes. A short stroke (the bolt never reached the carrier's
// grab, so the carrier holds no shell) is unchanged: with no shell there is nothing to load.
// With -carrier-feed-at-crossing off: On is false, Begin is never active, and the game's test runs alone.
using System;
using UnityEngine;

namespace Footlong.PortCompat
{
	public static class PortCarrierCrossing
	{
		public const string Switch = "-carrier-feed-at-crossing";

		/// <summary>The repair is on: always, unless -carrier-feed-at-crossing off is on the command line (read once at
		/// start); a test may set it.</summary>
		public static bool On = Read(Environment.GetCommandLineArgs());

		/// <summary>(threshold, previous bolt position, carrier animation at the step's end, at the crossing): a load the
		/// game's end-of-step test refused and the crossing test allowed.</summary>
		public static event Action<float, float, float, float> Rescued;

		/// <summary>How many loads the crossing test allowed that the game's test refused, since start.</summary>
		public static int RescueCount;

		private static bool _active;
		private static float _pos;
		private static float _prev;

		/// <summary>True only inside a load crossing while the repair is on.</summary>
		public static bool Active => _active;

		public static float Pos => _pos;

		public static float Prev => _prev;

		/// <summary>On unless the switch is followed by "off" (any letter case); "on", no value, or no switch: on.</summary>
		public static bool Read(string[] args)
		{
			if (args == null)
			{
				return true;
			}
			for (int i = 0; i < args.Length; i++)
			{
				if (string.Equals(args[i], Switch, StringComparison.OrdinalIgnoreCase) && i + 1 < args.Length
					&& string.Equals(args[i + 1], "off", StringComparison.OrdinalIgnoreCase))
				{
					return false;
				}
			}
			return true;
		}

		[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
		private static void AtStart()
		{
			if (!On)
			{
				Debug.Log("[Recomp] -carrier-feed-at-crossing off: a closing bolt loads from a round carrier only by the carrier's place at the end of the bolt step, as before repair #586");
			}
		}

		/// <summary>Called by the bolt just before a breech's load at the crossing: the threshold crossed and the bolt's
		/// position before the step. Returns whether a matching End is owed.</summary>
		public static bool Begin(float crossingPos, float prevPos)
		{
			if (!On)
			{
				return false;
			}
			_pos = crossingPos;
			_prev = prevPos;
			_active = true;
			return true;
		}

		public static void End()
		{
			_active = false;
		}

		/// <summary>The carrier's test: true when the animation at the crossing lies in range while the one at the step's
		/// end does not (the game's test answers every other case itself).</summary>
		public static bool Allows(Vector2 range, float animAtEnd, float animAtCrossing)
		{
			if (range.x <= animAtEnd && animAtEnd <= range.y)
			{
				return false;
			}
			if (!(range.x <= animAtCrossing && animAtCrossing <= range.y))
			{
				return false;
			}
			RescueCount++;
			Action<float, float, float, float> handlers = Rescued;
			if (handlers != null)
			{
				try
				{
					handlers(_pos, _prev, animAtEnd, animAtCrossing);
				}
				catch (Exception ex)
				{
					Debug.LogException(ex);
				}
			}
			return true;
		}
	}
}
