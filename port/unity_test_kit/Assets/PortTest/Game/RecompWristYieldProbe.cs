using System;
using System.Collections;
using System.Linq;
using System.Reflection;
using System.Reflection.Emit;
using Retubed;
using UnityEngine;
using Handler = Footlong.WristMenuStateHandler;

namespace PortTest
{
    // -porttest-wristyield (desktop, Hub): RETUBED gives its wrist tab up to a TubeKit that draws its own (the design note's
    // table of version mixes), so there is never a second tab.
    //   tab object  a stand-in object named as TubeKit's tab (TubeKit_ModsTab, in a TubeKit_TabRow beside the game's tab row,
    //               where TubeKit puts it) makes RETUBED take its tab and page off within 2 s: no RETUBED tab or page under
    //               the menu, its page out of the menu's page list, the menu not left on RETUBED's state; still none 6 s later
    //               (the 5 s look does not build it again); the stand-in gone and RETUBED told to look again, the tab is back
    //   assembly    a made-up assembly named TubeKit with the client marker (AssemblyMetadata "RETUBED.WristClient") keeps
    //               the tab; one without it takes the tab off; WristHandshake.Claim("TubeKit", ...) brings it back
    // Logs "[PortTest] wristyield: <check>: PASS|FAIL (...)" and "[PortTest] wristyield: N passed, M failed".
    public sealed class RecompWristYieldProbe : NewBuildProbe
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallMe() => Install<RecompWristYieldProbe>("-porttest-wristyield");

        protected override string Tag => "wristyield";

        GameObject standIn;

        protected override void Cleanup()
        {
            base.Cleanup();
            if (standIn != null) Destroy(standIn);
        }

        protected override IEnumerator Run()
        {
            yield return WaitForGame();
            yield return Guarded("tab object", TabObject());
            yield return Guarded("assembly", Assemblies());
        }

        static Handler Live() => RecompWrist.LiveHandler();

        IEnumerator WaitFor(Func<bool> done, float seconds)
        {
            float end = Time.realtimeSinceStartup + seconds;
            while (!done() && Time.realtimeSinceStartup < end) yield return null;
        }

        string State(Handler h)
        {
            var s = RecompWrist.ScreenOf(h);
            int tabs = h.GetComponentsInChildren<Transform>(true).Count(t => t.name == RecompWrist.TabName);
            var root = h.transform.root;
            int tabsAnywhere = root.GetComponentsInChildren<Transform>(true).Count(t => t.name == RecompWrist.TabName);
            int pages = 0;
            foreach (var o in RecompWrist.PagesOf(h)) if (o is Footlong.WristMenuPage p && p != null && p.name == RecompWrist.PageName) pages++;
            return $"screen {(s != null ? "built" : "none")}, RETUBED tabs {tabsAnywhere} (under the menu {tabs}), RETUBED pages in the list {pages}, state {(int)h.CurrentState}, yield \"{RecompWrist.YieldReason ?? "none"}\"";
        }

        bool Gone(Handler h)
        {
            if (RecompWrist.ScreenOf(h) != null) return false;
            foreach (var o in RecompWrist.PagesOf(h)) if (o is Footlong.WristMenuPage p && p != null && p.name == RecompWrist.PageName) return false;
            return h.transform.root.GetComponentsInChildren<Transform>(true).All(t => t.name != RecompWrist.TabName) && (int)h.CurrentState < RecompWrist.GameStates;
        }

        IEnumerator Built(Action<RecompWrist.Screen> done)
        {
            RecompWrist.Scan();
            yield return WaitFor(() => Live() != null && RecompWrist.ScreenOf(Live()) != null, 20f);
            done(Live() != null ? RecompWrist.ScreenOf(Live()) : null);
        }

        IEnumerator TabObject()
        {
            RecompWrist.Screen s = null;
            yield return Built(x => s = x);
            if (!Check("tab object: the RETUBED tab is on the Hub's wrist menu first", s != null, s != null ? s.Measured : "no RETUBED page in 20 s: " + RecompWrist.Report())) yield break;
            var h = s.Handler;
            // the tab shown, as a player would have it, so giving it up must leave the menu on a game state
            h.CurrentState = (Footlong.WristMenuStateHandler.WristMenuState)s.State;
            yield return null;
            var row = new GameObject(RecompWrist.TubeKitRowName, typeof(RectTransform));
            row.transform.SetParent(s.GameRow.parent, false);
            new GameObject(RecompWrist.TubeKitTabName, typeof(RectTransform)).transform.SetParent(row.transform, false);
            standIn = row;
            yield return WaitFor(() => Gone(h), 2f);
            Check("tab object: TubeKit's tab makes RETUBED take its tab and page off within 2 s", Gone(h), State(h));
            Check("tab object: the reason names TubeKit's tab", RecompWrist.YieldReason != null && RecompWrist.YieldReason.StartsWith("TubeKit's tab", StringComparison.Ordinal), RecompWrist.YieldReason ?? "none");
            yield return Wait(6f);
            Check("tab object: 6 s later there is still no RETUBED tab (the 5 s look does not build it again)", Gone(h), State(h));
            Destroy(standIn);
            standIn = null;
            yield return null;
            RecompWrist.LookAgain();
            yield return Built(x => s = x);
            Check("tab object: TubeKit's tab gone and RETUBED told to look again, the RETUBED tab is back", s != null && s.Handler == h, State(h));
        }

        static Assembly MakeTubeKit(bool client)
        {
            var ab = AssemblyBuilder.DefineDynamicAssembly(new AssemblyName(RecompWrist.TubeKitAssembly) { Version = new Version(1, 2, 9, 0) }, AssemblyBuilderAccess.Run);
            if (client)
            {
                var ctor = typeof(AssemblyMetadataAttribute).GetConstructor(new[] { typeof(string), typeof(string) });
                ab.SetCustomAttribute(new CustomAttributeBuilder(ctor, new object[] { RecompWrist.ClientMarker, "1" }));
            }
            ab.DefineDynamicModule("TubeKit").DefineType("TubeKit.PortTestStandIn", TypeAttributes.Public).CreateType();
            return ab;
        }

        IEnumerator Assemblies()
        {
            RecompWrist.Screen s = null;
            yield return Built(x => s = x);
            if (!Check("assembly: the RETUBED tab is on the menu first", s != null, RecompWrist.Report())) yield break;
            var h = s.Handler;
            Assembly marked = null;
            try { marked = MakeTubeKit(true); } catch (Exception e) { Log("INFO making an assembly threw " + Ex(e)); }
            if (!Check("assembly: a made-up TubeKit with the client marker is loaded", marked != null && AppDomain.CurrentDomain.GetAssemblies().Contains(marked), "")) yield break;
            RecompWrist.LookAgain();
            yield return Wait(1f);
            Check("assembly: a TubeKit with the client marker keeps the RETUBED tab", RecompWrist.ScreenOf(h) != null && RecompWrist.YieldReason == null, State(h));
            Assembly plain = null;
            try { plain = MakeTubeKit(false); } catch (Exception e) { Log("INFO making an assembly threw " + Ex(e)); }
            RecompWrist.LookAgain();
            yield return WaitFor(() => Gone(h), 2f);
            Check("assembly: a TubeKit without the marker takes the RETUBED tab off", plain != null && Gone(h) && RecompWrist.YieldReason != null && RecompWrist.YieldReason.StartsWith("TubeKit ", StringComparison.Ordinal), State(h));
            WristHandshake.Claim(RecompWrist.TubeKitAssembly, "probe");
            yield return Built(x => s = x);
            Check("assembly: WristHandshake.Claim brings the RETUBED tab back", s != null && s.Handler == h && RecompWrist.YieldReason == null, State(h));
        }
    }
}
