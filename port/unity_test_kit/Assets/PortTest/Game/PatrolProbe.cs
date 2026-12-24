using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Footlong;
using Footlong.AI;
using Footlong.Content;
using Footlong.PCG;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.SceneManagement;

namespace PortTest
{
    // -porttest-patrol  with  -porttest-facility -porttest-facility-mode free (desktop, no headset): unalerted patrols
    // walk their route, per enemy type, in a real Facility level (player report: patrolling sosigs, Greydogs in the
    // screenshot, stood where they spawned until the player got their attention; port/REPAIRS.md #565).
    //   -porttest-patrol-level <FLevel_*>   the free-play level (default FLevel_Bunker1_InfectedReach: Greydog hall and
    //                                       room patrols); -porttest-patrol-seed <n> its seed (default 20261213)
    //   -porttest-patrol-window <s>         game seconds each group is watched unalerted (default 45)
    //
    // 0. The nav mesh the level built (GridLevelGenerator: NavMeshSurface.BuildNavMesh at run time, agent type 0):
    //      nav: agent settings          agent type 0 has the game's dimensions (APK NavMeshProjectSettings: radius 0.4,
    //                                   height 1.7, climb 0.55, slope 45), not Unity's 0.5 / 2.0 / 0.75 (#566)
    //      nav: patrol routes connected every leg of every patrol route in the level (hall routes and the rooms' own) is
    //                                   a complete nav mesh path both ways; for each broken leg (up to 8) an INFO "nav
    //                                   break" line: the line sampled every 0.5 m (reachable / not / no nav mesh), where
    //                                   it stops, NavMesh.Raycast and the closest edge, the floor, headroom and width
    //                                   there, the grid cell (value, edges, hall tileset), and the doors, NavMeshLinks
    //                                   (activated, ends on the nav mesh or not), other navigation components,
    //                                   NavMeshObstacles, and colliders around it
    // 1. The level's own patrollers (every sosig with a Patrol behavior that has a route, and every squad member) are
    //    watched for the window and reported per family (Greydog / other): walked or not, with the diagnosis of each
    //    one that did not (INFO lines: the level decides how many there are). Then they are removed, so the groups below
    //    meet nobody.
    // 2. Groups spawned through the game's own spawning paths, one at a time, on a route far from the player:
    //      greydog-hall    LevelLayoutUtils.SpawnPatrollingEnemies x4, EE_Bunker_HallPatrol_GreyDog_Basic, the default
    //                      patrol (as FLevel_Bunker1_InfectedReach's hall patrols), route from CreatePatrolRoute; the
    //                      same seeds for every hall group, so they spawn on the same route points (several on one
    //                      point, as a busy hall gets them: the report's screenshot shows four Greydogs on one spot)
    //      operator-hall   the same with EE_Bunker_HallPatrol_OperatorGuardT0 (as FLevel_Bunker3_Warehouses')
    //      greydog-hall-lazy  the Greydog group with Patrol Lazy (idle at points, walk), as FLevel_Bunker4_Habs' halls
    //      boss-squad      LevelLayoutUtils.SpawnSquad(Squad_Boss_Warehouse, Patrol Boss, points) - the Warehouses
    //                      boss squad, points from GetPatrolRouteThroughRooms (rooms far from the player), as
    //                      LevelLayoutCreatorLinear2Layer does
    //      greydog-squad   SpawnSquad with a squad of four Greydogs (a SosigSquadDef made here: leader and three
    //                      followers SProfile_Greydog_Basic_Melee), default patrol
    //      operator-squad  SpawnSquad with four SProfile_OperatorGuard_T0, default patrol
    //    Checks per group ("[PortTest] patrol: <group>: <check>: PASS|FAIL (...)"):
    //      spawned        sosigs came out of the call
    //      spawn point    squads: the leader stands where the machine code puts it: route point [first Next(0, n)] plus
    //                     the jitter (Next(-2, 2) for x, then z) of the same DeterministicRandom(seed) - SpawnSquad
    //                     0x4D8B64C (one Next) / JitteredSpawnPos 0x4D8BDD8, v200596 - within 1.5 m (the agent may
    //                     snap it onto the nav mesh) and nearer to it than to the point the pre-#565 code computed
    //                     (three draws: z, x, y of three route points, the jitter two draws later). Hall groups: within
    //                     3 m of a route point (SpawnPatrollingEnemies samples one)
    //      patrol order   every member has its patrol (a Patrol behavior with a route of 2+ points; squad followers
    //                     the Squad behavior), ran it during the window, and 8 s in runs it or one of the behaviors an
    //                     unalerted sosig may pick over it for a while (SosigBrain.PriorityTick takes the highest
    //                     priority): ScavengeWeapon (5: it saw a weapon it can pick up, unarmed), InvestigateSound (6:
    //                     it heard something), LookAtDistraction (its own priority); any other (Combat, Flee,
    //                     TriggerAlarm need a threat or an alert) fails unless the member was alerted
    //      walks          every member never alerted in the window walked 6 m or more and got 3 m or more from where
    //                     it spawned, or was held by an excused stand of 20 s or more (its own, or its squad leader's:
    //                     see waypoints)
    //      waypoints      every patrolling member (not a squad follower) makes progress along its route: it arrived at
    //                     the next point twice (a zero leg, which begins where its target point already is - a route
    //                     point repeated, as GetPatrolRouteThroughRooms makes them in small rooms, or a spawn on the
    //                     point - is not counted), or (a leg longer than it can walk in the window) did half of its
    //                     current leg's nav mesh path or 10 m of it, or (route following, independent of the coin flip
    //                     that picks its first direction) it arrived once and walked at least half of what its uncrowded,
    //                     non-idle time allows at its agent's speed; it never moved away from its own target along its nav
    //                     path for more than 3 s with no other sosig within 1.2 m, never stood more than 2.5 m off a hall
    //                     route for more than 2 s; and it never stood for more than 8 s (a stall: within
    //                     0.5 m of one spot, unalerted, and not at its patrol's route point, whatever its agent wants).
    //                     Excused stalls, reported as INFO with what was around the member (door state, the neighbors'
    //                     agents, the nav mesh corridor widths, a capsule cast ahead, the squad state) and a failure only
    //                     past 60 s: at a door (within 3 m) with other sosigs within 1.5 m (two-way door traffic); with
    //                     another member of its own squad within 1 m (squad traffic); running a behavior an unalerted
    //                     sosig may run first (see patrol order); and, on the room route only, at the reachable end of a
    //                     leg the nav mesh does not connect. GetPatrolRouteThroughRooms checks the first point of the
    //                     first room against each other room's first point, and each further point against its room's
    //                     first point, never consecutive points of two rooms (the machine code does the same), and the
    //                     patrol walks to the end of a partial path and holds there (AtDestination never comes), so such
    //                     a leg is the original's: the leg is reported up front ("squad route as made" and "squad route"
    //                     lines) and per member (INFO: the reachable part, where it ends, how far from the point, and the
    //                     gap sampled along the line as in "nav break"). On a hall route a partial leg is not excused (the
    //                     level's own routes must be connected). An excused stand of 20 s or more also explains a member,
    //                     and its squad's followers, that did not walk or progress (INFO)
    //      engages        an opposing sosig (SProfile_SoSecGuard_T0, team Friendly) is spawned in front of one member
    //                     (inside half of its sight range and its vision cone, on the nav mesh, with a clear line from
    //                     its head on the vision sensor's layer mask; re-picked for up to 10 s): within 20 s a member
    //                     has it as main threat and runs another behavior than its patrol
    //    A member that had a main threat during the unalerted window is reported (INFO) and left out of walks /
    //    waypoints; if every member was, those checks fail as "could not be measured".
    // Every 10 s and for every member that fails, a diagnosis: current behavior and the behavior list, threat, last
    // sound, the patrol's target index / idling, the locomotor (destination set, at destination, moving) and the agent
    // (on nav mesh, path status, speed, velocity), and how far the route points are from the nav mesh.
    // Summary: "[PortTest] patrol: N passed, M failed".
    // Counts SosigLocomotor.MoveTo's "Sosig is trying to move off the nav mesh" warnings per probe phase and per sosig,
    // from the log call's context object (the locomotor: Debug.LogWarning(message, this)), and forwards every message
    // unchanged. A warning from a squad follower standing within 0.5 m of the sosig ahead of it is the original's quirk
    // (SosigBehaviorSquad.Tick then calls MoveTo with a bare direction vector, a point near the world origin).
    sealed class NavLogTap : ILogHandler
    {
        readonly ILogHandler inner;
        public string phase = "start";
        public readonly Dictionary<string, Dictionary<string, int>> counts = new Dictionary<string, Dictionary<string, int>>();
        public NavLogTap(ILogHandler inner) { this.inner = inner; }
        public void LogException(Exception exception, UnityEngine.Object context) => inner.LogException(exception, context);
        public void LogFormat(LogType logType, UnityEngine.Object context, string format, params object[] args)
        {
            try
            {
                if (logType == LogType.Warning && (format.Contains("move off the nav mesh") || (args != null && args.Length > 0 && args[0] is string a0 && a0.Contains("move off the nav mesh"))))
                {
                    string key = "unknown";
                    var loc = context as SosigLocomotor;
                    var s = loc != null ? loc.sosig : null;
                    if (s != null)
                    {
                        string role = "no squad";
                        try
                        {
                            if (s.IsSquadFollower)
                            {
                                var sq = s.Squad; int i = sq.followers.IndexOf(s);
                                var ahead = i - 1 >= 0 ? sq.followers[i - 1] : sq.leader;
                                float d = ahead != null ? Vector3.Distance(s.transform.position, ahead.transform.position) : -1f;
                                role = d >= 0f && d < 0.5f ? "squad follower within 0.5 m of the sosig ahead (the original's quirk)" : $"squad follower {d:F1} m from the sosig ahead";
                            }
                            else if (s.IsSquadLeader) role = "squad leader";
                        }
                        catch (Exception) { }
                        var cur = s.brain != null ? s.brain.CurrentBehavior : null;
                        key = $"{(s.profile != null ? s.profile.name : "?")}#{s.GetInstanceID()} {role}, running {(cur != null ? cur.GetType().Name : "none")}";
                    }
                    if (!counts.TryGetValue(phase, out var byKey)) counts[phase] = byKey = new Dictionary<string, int>();
                    byKey[key] = (byKey.TryGetValue(key, out int n) ? n : 0) + 1;
                }
            }
            catch (Exception) { }
            inner.LogFormat(logType, context, format, args);
        }
        public string Report(string ph)
        {
            if (!counts.TryGetValue(ph, out var byKey) || byKey.Count == 0) return $"nav messages in {ph}: 0";
            int total = byKey.Values.Sum(), quirk = byKey.Where(kv => kv.Key.Contains("original's quirk")).Sum(kv => kv.Value);
            return $"nav messages in {ph}: {total} ({quirk} from followers within 0.5 m of the sosig ahead, {total - quirk} other): " +
                   string.Join("; ", byKey.OrderByDescending(kv => kv.Value).Select(kv => $"{kv.Value}x {kv.Key}"));
        }
    }

    public sealed class PatrolProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-patrol") < 0) return;
            var go = new GameObject("PortTest.PatrolProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<PatrolProbe>();
        }

        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;

        static readonly Dictionary<string, string> Levels = new Dictionary<string, string>
        {
            { "FLevel_Bunker1_UpperReach", "extref://footlong.base/FLevel_Bunker1_UpperReach" },
            { "FLevel_Bunker1_InfectedReach", "extref://footlong.base/FacilityLevel/FLevel_Bunker1_InfectedReach" },
            { "FLevel_Bunker2_Offices", "extref://footlong.base/FLevel_Bunker2_Offices" },
            { "FLevel_Bunker3_Warehouses", "extref://footlong.base/FLevel_Bunker3_Warehouses" },
            { "FLevel_Bunker4_Habs", "extref://footlong.base/FacilityLevel/FLevel_Bunker4_Habs" },
            { "FLevel_Bunker5_Stilts", "extref://footlong.base/FacilityLevel/FLevel_Bunker5_Stilts" },
        };
        const string GreydogProfile = "extref://footlong.base/SosigProfile/SProfile_Greydog_Basic_Melee";
        const string OperatorProfile = "extref://footlong.base/SosigProfile/SProfile_OperatorGuard_T0";
        const string TargetProfile = "extref://footlong.base/SosigProfile/SProfile_SoSecGuard_T0";

        int passed, failed;
        float window = 45f;

        static string[] Args => Environment.GetCommandLineArgs();
        static string Arg(string name, int k = 1)
        {
            var a = Args; int i = Array.IndexOf(a, name);
            return i >= 0 && i + k < a.Length ? a[i + k] : null;
        }
        static void Log(string s) => Debug.Log("[PortTest] patrol: " + s);
        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Log($"{name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }
        static void Info(string s) => Log("INFO " + s);
        static string V(Vector3 v) => $"({v.x:F1}, {v.y:F1}, {v.z:F1})";
        static float Flat(Vector3 a, Vector3 b) { a.y = 0; b.y = 0; return Vector3.Distance(a, b); }

        static object Get(object o, string name)
        {
            if (o == null) return null;
            for (var t = o.GetType(); t != null; t = t.BaseType)
            {
                var f = t.GetField(name, Any); if (f != null) return f.GetValue(o);
                var p = t.GetProperty(name, Any); if (p != null) return p.GetValue(o);
            }
            return null;
        }
        static void Set(object o, string name, object value)
        {
            for (var t = o.GetType(); t != null; t = t.BaseType)
            {
                var f = t.GetField(name, Any);
                if (f != null) { f.SetValue(o, value); return; }
            }
            throw new MissingFieldException(o.GetType().Name, name);
        }

        // ---------------------------------------------------------------------------------------- one watched sosig
        sealed class Member
        {
            public Sosig s;
            public string name;
            public bool follower;
            public Vector3 spawn, last;
            public float path, maxDisp, firstThreat = -1f;
            public int idxChanges;
            public readonly Dictionary<string, int> seen = new Dictionary<string, int>();
            public string ThreatText = "";
            // the leg it walks now: from the previous target index (int.MinValue: from where it spawned) to the current
            // one, the nav mesh path to the target when the leg began and now (to the reachable end when the path is
            // partial), and where a partial path ends. A leg that begins where its target point already is (a route
            // point repeated, or a spawn on the point) is a zero leg: not listed, not counted as a move.
            public int legFrom = int.MinValue, legTo = int.MinValue, moves, zeroLegs, retargets;
            public float legStartLen = -1f, legNowLen = -1f, legGap;
            public bool legPartial, legZero, nowPartial;
            public Vector3 legTarget, legEnd;
            // partialOk: the route came from GetPatrolRouteThroughRooms, which leaves consecutive legs between rooms
            // unchecked (the hall routes are the level's own: "nav: patrol routes connected" holds them connected)
            public bool partialOk, patrolStarted;
            public readonly List<string> partialLegs = new List<string>();
            public Vector3 firstPartialEnd, firstPartialTarget;
            // stall: time it stays within 0.5 m of one spot, unalerted, and not at its patrol's route point (where it
            // idles or waits for its squad by design), whatever its agent wants
            public float stall, maxStall, lastSampleTime = -1f;
            public Vector3 stallAnchor, maxStallAt;
            public bool stallOn;
            public int stallId, maxStallId = -1;
            // what was around it during its longest stall: doors within 3 m (state), sosigs within 1.5 m, link state,
            // whether it stood at the reachable end of a partial leg, and the behavior it ran
            public string maxStallCtx = "", maxStallBehavior = "";
            public bool maxStallAtDoorWithOthers, maxStallAmongSquad, maxStallAtPartialEnd;
            public readonly List<string> legs = new List<string>();
            // route following, sample by sample while its patrol runs unalerted: time it spends with another sosig within
            // CrowdRadius (crowding: the single-lane halls make members shove each other) and the closest such distance;
            // time it moves away from its own current target with nobody that close (turning back for no reason); time it
            // stands more than OffRoute from its hall route; and the walking it owes: the time neither crowded nor idling
            // at a route point, at its agent's speed
            public float crowdTime, minCrowd = 99f, wrongWayTime, offRouteTime, maxOffRoute, owed, lastTargetDist = -1f;
            public int lastIdx = int.MinValue;
            public string wrongWayAt = "";
        }

        const float CrowdRadius = 1.2f, OffRoute = 2.5f;

        // the distance in the horizontal plane from p to the route's polyline
        static float RouteDistance(PatrolRoute r, Vector3 p)
        {
            float best = float.MaxValue;
            for (int i = 0; i + 1 < r.Length; i++)
            {
                Vector3 a = r.GetPoint(i), b = r.GetPoint(i + 1);
                a.y = b.y = p.y = 0f;
                var ab = b - a;
                float t = ab.sqrMagnitude > 1e-6f ? Mathf.Clamp01(Vector3.Dot(p - a, ab) / ab.sqrMagnitude) : 0f;
                best = Mathf.Min(best, Vector3.Distance(p, a + ab * t));
            }
            return best == float.MaxValue ? 0f : best;
        }

        // the reachable end of a partial leg: the member's own nav mesh path to the target is partial and ends within
        // 1.5 m of it (its agent stops 0.5 m short: the stopping distance)
        static bool AtPartialEnd(Member m) => m.nowPartial && m.legNowLen >= 0f && m.legNowLen < 1.5f;

        static List<SosigBehavior> Behaviors(Sosig s) => (Get(s.brain, "behaviors") as List<SosigBehavior>) ?? new List<SosigBehavior>();
        static SosigBehaviorPatrol Patrol(Sosig s) => Behaviors(s).OfType<SosigBehaviorPatrol>().FirstOrDefault();
        static bool IsSquadBehavior(SosigBehavior b) => b != null && b.GetType().Name == "SosigBehaviorSquad";
        static bool IsFollower(Sosig s) { try { return s.IsSquadFollower; } catch (Exception) { return false; } }
        static bool InSquad(Sosig s) { try { return s.IsInSquad; } catch (Exception) { return false; } }
        static bool Alive(Sosig s) { try { return s != null && s.Alive; } catch (Exception) { return false; } }
        static string ProfileName(Sosig s) => s.profile != null ? s.profile.name : "(no profile)";
        static string Family(Sosig s) => ProfileName(s).IndexOf("Greydog", StringComparison.OrdinalIgnoreCase) >= 0 ? "greydog" : "other";

        static Member Watch(Sosig s)
        {
            var m = new Member { s = s, name = $"{ProfileName(s)}#{s.GetInstanceID()}", follower = IsFollower(s) };
            m.spawn = m.last = m.stallAnchor = s.transform.position;
            return m;
        }

        static void Sample(Member m)
        {
            if (!Alive(m.s)) return;
            var p = m.s.transform.position;
            m.path += Vector3.Distance(p, m.last);
            m.last = p;
            m.maxDisp = Mathf.Max(m.maxDisp, Vector3.Distance(p, m.spawn));
            var cur = m.s.brain.CurrentBehavior;
            string bn = cur != null ? cur.GetType().Name : "none";
            m.seen[bn] = (m.seen.TryGetValue(bn, out int c) ? c : 0) + 1;
            bool threat = false;
            try { threat = m.s.brain.HasMainThreat; } catch (Exception) { }
            if (threat && m.firstThreat < 0f) { m.firstThreat = Time.time; m.ThreatText = ThreatOf(m.s); }
            var pat = Patrol(m.s);
            if (pat != null && pat.patrolRoute != null && !m.follower)
            {
                var loc = m.s.locomotor;
                // within this of a point it is there: the locomotor's AtDestination radius (1.2 x the stopping distance)
                // and 0.5 m for the 0.25 s between samples
                float reach = (loc.nav != null ? loc.nav.stoppingDistance * 1.2f : 0.6f) + 0.5f;
                // legs from the first sample its patrol runs on (before that the index is the field's default: OnStart
                // sets it to the route point nearest the member)
                if (cur == pat) m.patrolStarted = true;
                int idx = (int)(Get(pat, "targetIndex") ?? -1);
                if (m.legTo != int.MinValue && idx != m.legTo) { m.idxChanges++; CloseLeg(m, p, reach); }
                if (!m.patrolStarted) { }
                else if (idx >= 0 && idx < pat.patrolRoute.Length)
                {
                    var target = pat.patrolRoute.GetPoint(idx);
                    bool ok = PathTo(p, target, out var status, out float len, out var end);
                    bool partial = ok && status == NavMeshPathStatus.PathPartial;
                    if (idx != m.legTo)
                    {
                        m.legFrom = m.legTo; m.legTo = idx; m.legTarget = target;
                        m.legZero = Vector3.Distance(p, target) < reach;
                        m.legStartLen = ok ? len : -1f;
                        m.legPartial = partial;
                        m.legGap = partial ? Vector3.Distance(end, target) : 0f;
                        if (partial)
                        {
                            if (m.partialLegs.Count == 0) { m.firstPartialEnd = end; m.firstPartialTarget = target; }
                            m.partialLegs.Add($"{LegName(m.legFrom)}->{idx}: from {V(p)} the reachable part is {len:F1} m and ends at {V(end)}, " +
                                              $"{m.legGap:F1} m from point {idx} {V(target)} (height difference {target.y - end.y:F1} m)");
                        }
                    }
                    m.legNowLen = ok ? len : -1f;
                    m.nowPartial = partial;
                    if (partial) m.legEnd = end;
                }
                else if (idx != m.legTo) { m.legFrom = m.legTo; m.legTo = idx; m.legZero = true; m.legStartLen = m.legNowLen = -1f; m.legPartial = m.nowPartial = false; }

                // stall: it stays within 0.5 m of one spot while unalerted and not at its patrol's route point (there it
                // idles, or the leader waits for its squad), counted whatever its agent wants: an agent at the end of a
                // partial path wants no speed, yet the member stands
                float now = Time.time, dt = m.lastSampleTime < 0f ? 0f : now - m.lastSampleTime;
                bool atPoint = cur == pat && loc.AtDestination;
                bool moved = Vector3.Distance(p, m.stallAnchor) > 0.5f;
                if (threat || atPoint || moved || dt <= 0f)
                {
                    m.stall = 0f; m.stallAnchor = p; m.stallOn = false;
                }
                else
                {
                    if (!m.stallOn) { m.stallOn = true; m.stallId++; }
                    m.stall += dt;
                    if (m.stall > m.maxStall)
                    {
                        m.maxStall = m.stall; m.maxStallAt = p;
                        m.maxStallAtPartialEnd = AtPartialEnd(m);
                        m.maxStallBehavior = cur != null ? cur.GetType().Name : "none";
                        // the context once a stall passes 2 s, then every 2 s while it is the longest
                        if (m.stall > 2f && (m.maxStallId != m.stallId || Mathf.Repeat(m.stall, 2f) < dt)) { m.maxStallId = m.stallId; StallContext(m, p); }
                    }
                }
                if (m.patrolStarted && cur == pat && !threat && dt > 0f && idx >= 0 && idx < pat.patrolRoute.Length)
                {
                    var tp = pat.patrolRoute.GetPoint(idx);
                    // how far it still has to go: its nav mesh path to the target (measured this sample), so walking
                    // round a corner or through a door is not "away"; the straight distance only when no path was found
                    float d = m.legTo == idx && m.legNowLen >= 0f ? m.legNowLen : Vector3.Distance(new Vector3(p.x, 0f, p.z), new Vector3(tp.x, 0f, tp.z));
                    float near = 99f;
                    foreach (var o in Singleton<AIManager>.I.sosigs)
                        if (o != null && o != m.s) near = Mathf.Min(near, Vector3.Distance(o.transform.position, p));
                    bool crowded = near < CrowdRadius;
                    if (crowded) { m.crowdTime += dt; m.minCrowd = Mathf.Min(m.minCrowd, near); }
                    else if (!atPoint) m.owed += dt * (loc.nav != null ? loc.nav.speed : 1f);
                    if (!crowded && !atPoint && m.lastIdx == idx && m.lastTargetDist >= 0f && d > m.lastTargetDist + 0.15f)
                    {
                        m.wrongWayTime += dt;
                        if (m.wrongWayAt.Length == 0) m.wrongWayAt = $"{V(p)} heading for point {idx} {V(tp)}, nearest sosig {near:F1} m";
                    }
                    if (!m.partialOk)
                    {
                        float off = RouteDistance(pat.patrolRoute, p);
                        m.maxOffRoute = Mathf.Max(m.maxOffRoute, off);
                        if (off > OffRoute) m.offRouteTime += dt;
                    }
                    m.lastIdx = idx; m.lastTargetDist = d;
                }
                m.lastSampleTime = now;
            }
        }

        // the target index changed: the leg it walked ends. Arrived when it stands at the old target point; a zero leg
        // (it began at its target point) is counted apart
        static void CloseLeg(Member m, Vector3 p, float reach)
        {
            if (m.legTo < 0) return;
            if (m.legZero) { m.zeroLegs++; return; }
            bool arrived = Vector3.Distance(p, m.legTarget) <= reach + 1f;
            if (arrived) m.moves++; else m.retargets++;
            m.legs.Add($"{LegName(m.legFrom)}->{m.legTo} {(m.legStartLen < 0f ? "?" : m.legStartLen.ToString("F0"))} m" +
                       (m.legPartial ? $" (partial: {m.legGap:F0} m short of the point)" : "") + (arrived ? "" : " (target changed before it got there)"));
        }

        static string AgentText(Sosig o)
        {
            var nav = o.locomotor != null ? o.locomotor.nav : null;
            if (nav == null) return "no agent";
            var core = o.body != null ? Get(o.body, "CoreLink") as Component : null;   // SosigLink: by reflection, its interfaces come from assemblies outside the asmdef
            var rb = core != null ? core.GetComponent<Rigidbody>() : null;
            string t = $"agent enabled {nav.enabled} radius {nav.radius:F2} height {nav.height:F2} priority {nav.avoidancePriority} avoidance {nav.obstacleAvoidanceType} updatePosition {nav.updatePosition} updateRotation {nav.updateRotation}";
            if (nav.enabled && nav.isOnNavMesh)
                t += $" stopped {nav.isStopped} pending {nav.pathPending} hasPath {nav.hasPath} steering {V(nav.steeringTarget)} destination {V(o.locomotor.Destination)} atDestination {o.locomotor.AtDestination} velocity {nav.velocity.magnitude:F2} desired {nav.desiredVelocity.magnitude:F2} nextPosition {V(nav.nextPosition)}";
            if (rb != null) t += $" core body velocity {rb.linearVelocity.magnitude:F2}";
            var cur = o.brain != null ? o.brain.CurrentBehavior : null;
            return t + $" running {(cur != null ? cur.GetType().Name : "none")}";
        }

        static string LegName(int i) => i == int.MinValue || i < 0 ? "spawn" : i.ToString();

        // what stands around a stalled patroller: doors within 3 m (open, animating, locked, agents may open them),
        // the sosigs within 1.5 m (which way they are headed), and whether it is at an off-mesh link
        static void StallContext(Member m, Vector3 p)
        {
            var parts = new List<string>();
            bool door = false;
            foreach (var d in FindObjectsByType<Door>(FindObjectsSortMode.None))
                if (d != null && Vector3.Distance(d.transform.position, p) < 3f)
                {
                    door = true;
                    parts.Add($"door {d.name} at {V(d.transform.position)} {Vector3.Distance(d.transform.position, p):F1} m: open {d.IsOpen} animating {d.Animating} locked {d.IsLocked} agentCanOpen {d.CanAgentUseControlButton}");
                }
            var near = Singleton<AIManager>.I.sosigs.Where(o => o != null && o != m.s && Vector3.Distance(o.transform.position, p) < 1.5f).ToList();
            var nav = m.s.locomotor.nav;
            // the member's agent: what Unity's crowd simulation decides with
            parts.Add("own " + AgentText(m.s));
            Vector3 steer = nav != null && nav.enabled && nav.isOnNavMesh && nav.hasPath ? nav.steeringTarget : m.s.locomotor.Destination;
            Vector3 dir = steer - p; dir.y = 0; float dlen = dir.magnitude; if (dlen > 1e-3f) dir /= dlen;
            foreach (var o in near)
            {
                // where the neighbor stands relative to the member's way to its steering target: ahead / lateral offset
                var rel = o.transform.position - p; rel.y = 0;
                float ahead = Vector3.Dot(rel, dir), lateral = Vector3.Cross(dir, rel).y;
                parts.Add($"sosig {(o.profile != null ? o.profile.name : "?")}#{o.GetInstanceID()} {Vector3.Distance(o.transform.position, p):F2} m away, {ahead:F2} m ahead / {lateral:F2} m to the side of the way to the steering target; " + AgentText(o));
            }
            // the nav mesh corridor there: distance to the closest edge, and free nav mesh to both sides of the way
            if (NavMesh.SamplePosition(p, out var hp, 1f, -1))
            {
                var side = Vector3.Cross(Vector3.up, dir);
                string Edge(Vector3 d) => NavMesh.Raycast(hp.position, hp.position + d * 3f, out var eh, -1) ? $"{eh.distance:F2}" : ">3";
                string closest = NavMesh.FindClosestEdge(hp.position, out var ce, -1) ? $"{ce.distance:F2} m" : "?";
                parts.Add($"nav mesh at the member: closest edge {closest}; free to the left {Edge(side)} m, to the right {Edge(-side)} m, ahead {Edge(dir)} m (agent radius {(nav != null ? nav.radius : 0f):F2}, the build's agent radius {NavMesh.GetSettingsByID(0).agentRadius:F2})");
            }
            // physics in front: a capsule of the agent's own size along the way to the steering target (2 m)
            if (nav != null && dlen > 1e-3f)
            {
                float r = nav.radius, h = Mathf.Max(nav.height, 2f * r);
                var a = p + Vector3.up * (r + 0.05f); var b = p + Vector3.up * (h - r);
                var hits = Physics.CapsuleCastAll(a, b, r, dir, 2f, ~0, QueryTriggerInteraction.Ignore)
                    .Where(hh => hh.collider.GetComponentInParent<Sosig>() != m.s).OrderBy(hh => hh.distance).Take(6).ToList();
                parts.Add("capsule ahead (2 m): " + (hits.Count == 0 ? "clear" : string.Join(", ", hits.Select(hh =>
                    $"{hh.collider.name} (layer {LayerMask.LayerToName(hh.collider.gameObject.layer)}{(hh.collider.GetComponentInParent<Sosig>() != null ? ", a sosig" : "")}) at {hh.distance:F2} m"))));
            }
            // squad: what ReadyToMoveSquad asks (leader: AreAllFollowersNearLeader, followers within 5 m) and each
            // follower's distance to the leader and to the sosig ahead of it
            try
            {
                var sq = m.s.Squad;
                if (sq != null && sq.leader != null)
                {
                    var fl = sq.followers.Where(f => f != null).Select((f, i) =>
                    {
                        var ah = i > 0 ? sq.followers[i - 1] : sq.leader;
                        return $"{(f.profile != null ? f.profile.name : "?")}#{f.GetInstanceID()} {Vector3.Distance(f.transform.position, sq.leader.transform.position):F2} m from the leader, {(ah != null ? Vector3.Distance(f.transform.position, ah.transform.position) : -1f):F2} m from the sosig ahead";
                    });
                    parts.Add($"squad: leader {(sq.leader == m.s ? "is this member" : sq.leader.name)}, AreAllFollowersNearLeader {sq.AreAllFollowersNearLeader()} (5 m, no timer): {string.Join("; ", fl)}");
                }
            }
            catch (Exception e) { parts.Add("squad state threw " + e.GetType().Name); }
            m.maxStallCtx = string.Join("; ", parts);
            m.maxStallAtDoorWithOthers = door && near.Count > 0;
            // squad traffic: another member of its own squad within 1 m
            var sqd = m.s.Squad;
            m.maxStallAmongSquad = sqd != null && near.Any(o => o.Squad == sqd && Vector3.Distance(o.transform.position, p) < 1f);
        }

        // the nav mesh path from a to b: its status, its length (sum of the corners: to the reachable end when partial),
        // and where it ends; false when there is none (a or b not within 1 m of the nav mesh, or an invalid path)
        static bool PathTo(Vector3 a, Vector3 b, out NavMeshPathStatus status, out float len, out Vector3 end)
        {
            status = NavMeshPathStatus.PathInvalid; len = -1f; end = a;
            if (!NavMesh.SamplePosition(a, out var ha, 1f, -1)) return false;
            var to = NavMesh.SamplePosition(b, out var hb, 1f, -1) ? hb.position : b;
            var path = new NavMeshPath();
            if (!NavMesh.CalculatePath(ha.position, to, -1, path) || path.status == NavMeshPathStatus.PathInvalid) return false;
            status = path.status;
            var c = path.corners;
            len = 0f;
            for (int i = 1; i < c.Length; i++) len += Vector3.Distance(c[i - 1], c[i]);
            end = c.Length > 0 ? c[c.Length - 1] : ha.position;
            return true;
        }

        static string ThreatOf(Sosig s)
        {
            try
            {
                if (!s.brain.HasMainThreat) return "none";
                var t = s.brain.MainThreat;
                string who = "?";
                var pl = Singleton<Player>.I;
                if (pl != null && t.entity == pl.AIEntity) who = "the player";
                else
                {
                    var other = Singleton<AIManager>.I.sosigs.FirstOrDefault(o => o != null && o.AIEntity == t.entity);
                    if (other != null) who = $"sosig {ProfileName(other)} team {other.team}";
                }
                return $"{who} canSee {t.canSee} last seen {V(t.lastSeenPosition)} {Time.timeSinceLevelLoad - t.lastSeenTime:F1} s ago";
            }
            catch (Exception e) { return "threat? " + e.GetType().Name; }
        }

        static string Diag(Sosig s)
        {
            if (s == null) return "destroyed";
            var parts = new List<string>();
            try
            {
                var brain = s.brain;
                var cur = brain.CurrentBehavior;
                parts.Add($"at {V(s.transform.position)} state {s.body.BodyState} inControl {s.body.FullyInControl}");
                parts.Add($"current {(cur != null ? cur.GetType().Name : "none")}; behaviors [{string.Join(", ", Behaviors(s).Select(b => b != null ? b.GetType().Name : "null"))}]");
                parts.Add($"squad {(InSquad(s) ? (s.IsSquadLeader ? "leader" : "follower") : "no")}; threat {ThreatOf(s)}");
                // SoundMemory carries a FootlongAI enum (AIAudio.SoundType): read by reflection, FootlongAI is not in the
                // kit's asmdef
                object snd = Get(Get(brain, "memory"), "lastSound");
                float st = snd != null ? (float)Get(snd, "time") : float.NegativeInfinity;
                parts.Add($"last sound {Get(snd, "type")} {(float.IsInfinity(st) ? "never" : $"{Time.timeSinceLevelLoad - st:F1} s ago at {V((Vector3)Get(snd, "position"))}")}");
                var pat = Patrol(s);
                if (pat != null)
                {
                    var r = pat.patrolRoute;
                    parts.Add($"patrol route {(r != null ? $"{r.name} {r.Length} pts {r.loopMode}" : "NONE")} targetIndex {Get(pat, "targetIndex")} direction {Get(pat, "direction")} idling {Get(pat, "idling")}");
                    if (r != null)
                    {
                        var pts = new List<string>();
                        for (int i = 0; i < r.Length && i < 8; i++)
                        {
                            var p = r.GetPoint(i);
                            string nav = NavMesh.SamplePosition(p, out var hit, 2f, -1) ? $"{Vector3.Distance(hit.position, p):F2}" : ">2";
                            pts.Add($"{i}:{V(p)} nav {nav}");
                        }
                        parts.Add("points " + string.Join(" ", pts));
                    }
                }
                var loc = s.locomotor;
                parts.Add($"locomotor hasDestination {Get(loc, "hasDestination")} destination {V(loc.Destination)} atDestination {loc.AtDestination} moving {loc.Moving} walking {loc.Walking} running {loc.Running}");
                var nav2 = loc.nav;
                if (nav2 != null)
                {
                    string agent = $"agent enabled {nav2.enabled}";
                    if (nav2.enabled)
                    {
                        agent += $" onNavMesh {nav2.isOnNavMesh}";
                        if (nav2.isOnNavMesh)
                            agent += $" hasPath {nav2.hasPath} pending {nav2.pathPending} status {nav2.pathStatus} remaining {nav2.remainingDistance:F1} stopped {nav2.isStopped}";
                        agent += $" speed {nav2.speed:F2} velocity {nav2.velocity.magnitude:F2} desired {nav2.desiredVelocity.magnitude:F2}";
                        if (nav2.isOnNavMesh)
                        {
                            // links: the agent at an off-mesh link (SosigLocomotor traverses them itself) and what owns it
                            agent += $"; offMeshLink {nav2.isOnOffMeshLink}";
                            if (nav2.isOnOffMeshLink)
                            {
                                var ld = nav2.currentOffMeshLinkData;
                                agent += $" {V(ld.startPos)} -> {V(ld.endPos)} owner {(ld.owner != null ? ld.owner.name : "-")}";
                            }
                            agent += $"; locomotor link {Get(loc, "IsOnNavMeshLink")} ext {(Get(loc, "OnNavMeshLinkExt") is Component ex && ex != null ? ex.name + " " + Get(ex, "type") : "-")} progress {Get(loc, "navMeshLinkProgress")}";
                            if (nav2.hasPath)
                            {
                                var cs = nav2.path.corners;
                                agent += $"; path corners {cs.Length}{(cs.Length > 1 ? $" next {V(cs[1])}" : "")}";
                            }
                            agent += $"; next position {V(nav2.nextPosition)}";
                        }
                    }
                    // what stands around it: doors within 3 m, other sosigs within 1.2 m
                    foreach (var d in FindObjectsByType<Door>(FindObjectsSortMode.None))
                        if (d != null && Vector3.Distance(d.transform.position, s.transform.position) < 3f)
                            agent += $"; door {d.name} {Vector3.Distance(d.transform.position, s.transform.position):F1} m open {d.IsOpen} animating {d.Animating} locked {d.IsLocked} agentCanOpen {d.CanAgentUseControlButton}";
                    var close = Singleton<AIManager>.I.sosigs.Where(o => o != null && o != s && Vector3.Distance(o.transform.position, s.transform.position) < 1.2f).ToList();
                    if (close.Count > 0) agent += $"; {close.Count} sosig(s) within 1.2 m";
                    agent += NavMesh.SamplePosition(s.transform.position, out var h2, 2f, -1) ? $"; nav mesh {Vector3.Distance(h2.position, s.transform.position):F2} m away" : "; no nav mesh within 2 m";
                    if (pat != null && pat.patrolRoute != null && NavMesh.SamplePosition(s.transform.position, out var from, 2f, -1))
                    {
                        int ti = (int)(Get(pat, "targetIndex") ?? 0);
                        if (ti >= 0 && ti < pat.patrolRoute.Length)
                        {
                            var path = new NavMeshPath();
                            NavMesh.CalculatePath(from.position, pat.patrolRoute.GetPoint(ti), -1, path);
                            agent += $"; path to target point {path.status}";
                        }
                    }
                    parts.Add(agent);
                }
            }
            catch (Exception e) { parts.Add("diag threw " + e.GetType().Name + ": " + e.Message); }
            return string.Join("; ", parts);
        }

        // ---------------------------------------------------------------------------------------- set-up
        static T Asset<T>(string refId) where T : UnityEngine.Object, IReferencableAsset
        {
            try { if (ExternalReference<T>.Create(refId).TryGetAsset(out T a) && a != null) return a; } catch (Exception) { }
            string tail = refId.Substring(refId.LastIndexOf('/') + 1);
            return Resources.FindObjectsOfTypeAll<T>().FirstOrDefault(o => o != null && o.name == tail);
        }

        static IEnumerator Wait(float gameSeconds)
        {
            for (float t = Time.time + gameSeconds; Time.time < t;) yield return null;
        }

        NavLogTap tap;
        ILogHandler tapInner;

        void SetPhase(string ph)
        {
            if (tap == null) return;
            if (tap.phase != ph) Info(tap.Report(tap.phase));
            tap.phase = ph;
        }

        IEnumerator Start()
        {
            tapInner = Debug.unityLogger.logHandler;
            tap = new NavLogTap(tapInner);
            Debug.unityLogger.logHandler = tap;
            tap.phase = "boot and level generation";
            if (float.TryParse(Arg("-porttest-patrol-window"), out float w) && w > 5f) window = w;
            string levelArg = Arg("-porttest-patrol-level") ?? "FLevel_Bunker1_InfectedReach";
            int seed = int.TryParse(Arg("-porttest-patrol-seed"), out int sd) ? sd : 20261213;
            string refId = levelArg.StartsWith("extref://") ? levelArg : (Levels.TryGetValue(levelArg, out var r) ? r : null);
            if (refId == null) { Check("setup: level", false, "unknown level " + levelArg); Done(); yield break; }

            // 1. the free-play screen's level until the run exists, then its seed (and no weather) on the run object -
            //    as LevelVoidProbe does it (FacilityRun ctor: a single-level run's level seed is Run.seed)
            FacilityLevel level = null;
            float t0 = Time.realtimeSinceStartup;
            bool forced = false;
            while (Facility.Run == null)
            {
                if (Time.realtimeSinceStartup - t0 > 400f) { Check("setup: a Facility run", false, "no run within 400 s (boot with -porttest-facility -porttest-facility-mode free)"); Done(); yield break; }
                if (level == null) { try { ExternalReference<FacilityLevel>.Create(refId).TryGetAsset(out level); } catch (Exception) { level = null; } }
                var screen = FindFirstObjectByType<FacilityFreePlayScreen>();
                if (level != null && screen != null && screen.isActiveAndEnabled && !ReferenceEquals(Get(screen, "_level"), level))
                {
                    Set(screen, "_level", level);
                    if (!forced) Log($"forced free-play level {level.name}");
                    forced = true;
                }
                yield return null;
            }
            var run = Facility.Run;
            try
            {
                if (run.config.isMultiLevelRun)
                {
                    var cur = run.GetCurrentLevel(); cur.seed = seed; cur.weather = ExternalReference.Empty;
                    Log($"campaign run: current level {cur.level} seed {seed}");
                }
                else
                {
                    run.seed = seed;
                    if (run.singleLevel != null) { run.singleLevel.seed = seed; run.singleLevel.weather = ExternalReference.Empty; }
                    Log($"single-level run: level {run.singleLevel?.level} seed {seed}, no weather");
                }
            }
            catch (Exception e) { Check("setup: forcing the seed", false, e.GetType().Name + ": " + e.Message); Done(); yield break; }

            // 2. the generated level, the player, a few seconds for the spawned sosigs to start
            GridLevelGenerator gen = null;
            t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 300f)
            {
                gen = FindFirstObjectByType<GridLevelGenerator>();
                if (gen != null && gen.DoneGenerating && Singleton<Player>.I != null && Singleton<AIManager>.I != null) break;
                yield return null;
            }
            if (gen == null || !gen.DoneGenerating || Singleton<Player>.I == null)
            { Check("setup: the level", false, $"generator done {(gen != null && gen.DoneGenerating)}, player {(Singleton<Player>.I != null)} within 300 s"); Done(); yield break; }
            bool blockBefore = Pause.BlockPauseUnpause;
            try { if (Pause.IsPaused) Pause.ForceUnpauseGame(); Pause.BlockPauseUnpause = true; } catch (Exception) { }
            yield return Wait(5f);
            Log($"level {levelArg} generated (seed {gen.seed}); player at {V(Singleton<Player>.I.transform.position)}; {Singleton<AIManager>.I.sosigs.Count} sosigs");

            // 3. the nav mesh the level built: the agent settings it was built for, and every patrol route's legs
            genLevel = gen.level;
            NavChecks();
            SquadRoute(gen.level, seed);

            // 4. the level's own patrollers
            SetPhase("natives");
            yield return Natives();

            // 5. the groups
            yield return Groups(gen.level, seed);

            try { Pause.BlockPauseUnpause = blockBefore; } catch (Exception) { }
            Done();
        }

        void Done()
        {
            if (tap != null)
            {
                SetPhase("end");
                if (ReferenceEquals(Debug.unityLogger.logHandler, tap)) Debug.unityLogger.logHandler = tapInner;
                tap = null;
            }
            Log($"{passed} passed, {failed} failed");
        }

        // ---------------------------------------------------------------------------------------- nav mesh
        GeneratedLevel genLevel;

        // The game's own agent type 0 ("Humanoid") as the APK's globalgamemanagers has it (NavMeshProjectSettings, read
        // with UnityPy: agentRadius 0.4, agentHeight 1.7, agentSlope 45, agentClimb 0.55). GridLevelGenerator builds the
        // Facility nav mesh at run time with NavMeshSurface (agent type 0, physics colliders, voxel 0.1), which takes the
        // agent's dimensions from these settings (port/REPAIRS.md #566).
        void NavChecks()
        {
            var st = NavMesh.GetSettingsByID(0);
            bool same = Mathf.Abs(st.agentRadius - 0.4f) < 1e-4f && Mathf.Abs(st.agentHeight - 1.7f) < 1e-4f &&
                        Mathf.Abs(st.agentClimb - 0.55f) < 1e-4f && Mathf.Abs(st.agentSlope - 45f) < 1e-4f;
            Check("nav: agent settings", same, $"agent type 0 '{NavMesh.GetSettingsNameFromID(0)}' radius {st.agentRadius:F2}, height {st.agentHeight:F2}, " +
                  $"climb {st.agentClimb:F2}, slope {st.agentSlope:F0}; the game's: 0.40 / 1.70 / 0.55 / 45; {NavMesh.GetSettingsCount()} agent type(s)");

            // every patrol route of the level (the hall routes SpawnHallPatrol made and the rooms' own): each leg (and the
            // closing leg of a looping route) has a complete nav mesh path both ways, as ArePointsConnectedByNavMesh asks
            var broken = new List<string>();
            int routes = 0, legs = 0, diags = 0;
            foreach (var route in FindObjectsByType<PatrolRoute>(FindObjectsSortMode.None))
            {
                if (route == null || route.Length < 2) continue;
                routes++;
                var pts = Enumerable.Range(0, route.Length).Select(route.GetPoint).ToList();
                var pairs = Enumerable.Range(1, pts.Count - 1).Select(i => (i - 1, i)).ToList();
                if (route.loopMode == PatrolRoute.LoopMode.Loop && pts.Count > 2) pairs.Add((pts.Count - 1, 0));
                foreach (var (i, j) in pairs)
                {
                    legs++;
                    var a = new NavMeshPath(); var b = new NavMeshPath();
                    bool fa = NavMesh.CalculatePath(pts[i], pts[j], -1, a), fb = NavMesh.CalculatePath(pts[j], pts[i], -1, b);
                    if (fa && fb && a.status == NavMeshPathStatus.PathComplete && b.status == NavMeshPathStatus.PathComplete) continue;
                    string where = $"{route.name}{(route.transform.parent != null ? " in " + route.transform.root.name : "")} leg {i}-{j} {V(pts[i])} -> {V(pts[j])}: " +
                                   $"{(fa ? a.status.ToString() : "no path")}/{(fb ? b.status.ToString() : "no path")}";
                    broken.Add(where);
                    if (diags++ < 8) Info("nav break: " + where + "; " + NavBreak(pts[i], pts[j]));
                }
            }
            Check("nav: patrol routes connected", broken.Count == 0, $"{routes} routes, {legs} legs" + (broken.Count == 0 ? ", every leg a complete path both ways" : $", {broken.Count} not connected: " + string.Join(" | ", broken.Take(12))));
        }

        // Where the nav mesh between a and b stops, and what is there.
        string NavBreak(Vector3 a, Vector3 b)
        {
            var parts = new List<string>();
            try
            {
                // walk the straight line in 0.5 m steps: on the nav mesh (within 0.6 m) and reachable from a
                float len = Vector3.Distance(a, b);
                int n = Mathf.Max(1, Mathf.CeilToInt(len / 0.5f));
                Vector3 lastOk = a, firstBad = b; bool found = false;
                var sb = new System.Text.StringBuilder();
                char prev = ' ';
                for (int k = 0; k <= n; k++)
                {
                    var p = Vector3.Lerp(a, b, k / (float)n);
                    char c;
                    if (!NavMesh.SamplePosition(p, out var hit, 0.6f, -1)) c = '_';
                    else
                    {
                        var path = new NavMeshPath();
                        c = NavMesh.CalculatePath(a, hit.position, -1, path) && path.status == NavMeshPathStatus.PathComplete ? '=' : 'x';
                    }
                    if (c == '=' && !found) lastOk = p;
                    if (c != '=' && !found) { firstBad = p; found = true; }
                    if (c != prev) { sb.Append($" {c}@{Vector3.Distance(a, p):F1}"); prev = c; }
                }
                parts.Add($"along the line ('=' reachable from the start, 'x' nav mesh not reachable, '_' none within 0.6 m):{sb}");
                parts.Add($"last reachable {V(lastOk)}, first not {V(firstBad)}");
                if (NavMesh.Raycast(a, b, out var rh, -1)) parts.Add($"NavMesh.Raycast stops at {V(rh.position)} (edge normal {V(rh.normal)})");
                var at = found ? firstBad : Vector3.Lerp(a, b, 0.5f);
                if (NavMesh.SamplePosition(lastOk, out var lh, 1f, -1) && NavMesh.FindClosestEdge(lh.position, out var eh, -1))
                    parts.Add($"closest edge to the last reachable point {V(eh.position)} {eh.distance:F2} m away");
                // the room around the break: headroom and width (the agent needs agentHeight above and 2 x agentRadius across)
                var floorTop = at + Vector3.up * 1.0f;
                if (Physics.Raycast(floorTop, Vector3.down, out var fh, 3f, ~0, QueryTriggerInteraction.Ignore))
                {
                    var floor = fh.point;
                    float up = Physics.Raycast(floor + Vector3.up * 0.05f, Vector3.up, out var ch, 6f, ~0, QueryTriggerInteraction.Ignore) ? ch.distance + 0.05f : -1f;
                    var dir = (b - a); dir.y = 0; dir.Normalize();
                    var side = Vector3.Cross(Vector3.up, dir);
                    float w1 = Physics.Raycast(floor + Vector3.up * 1f, side, out var s1, 10f, ~0, QueryTriggerInteraction.Ignore) ? s1.distance : 10f;
                    float w2 = Physics.Raycast(floor + Vector3.up * 1f, -side, out var s2, 10f, ~0, QueryTriggerInteraction.Ignore) ? s2.distance : 10f;
                    parts.Add($"floor {V(floor)} ({fh.collider.name}, layer {LayerMask.LayerToName(fh.collider.gameObject.layer)}); headroom {(up < 0 ? ">6" : up.ToString("F2"))} m{(up < 0 ? "" : $" to {ch.collider.name} (layer {LayerMask.LayerToName(ch.collider.gameObject.layer)})")}; width at 1 m {w1 + w2:F2} m ({(s1.collider != null ? s1.collider.name : "-")} | {(s2.collider != null ? s2.collider.name : "-")})");
                }
                else parts.Add("no floor collider within 3 m below the break");
                // the grid cell there
                if (genLevel != null)
                {
                    float cell = genLevel.profile.cellSize;
                    foreach (var layer in genLevel.layers)
                    {
                        if (Mathf.Abs(layer.verticalPosition * cell - at.y) > cell * 0.75f) continue;
                        int cx = Mathf.RoundToInt(at.x / cell), cz = Mathf.RoundToInt(at.z / cell);
                        if (!layer.grid.IsCoordInBounds(cx, cz)) continue;
                        var cellv = layer.grid.ReadCell(cx, cz);
                        parts.Add($"grid layer v{layer.verticalPosition} cell ({cx},{cz}) {cellv.value} edges 0x{cellv.edges:X2} tileset {(cellv.hallTileset != null ? cellv.hallTileset.name : "-")}");
                    }
                }
                // nav mesh components and doors within 4 m of the break
                const float R = 4f;
                foreach (var mb in FindObjectsByType<MonoBehaviour>(FindObjectsSortMode.None))
                {
                    if (mb == null || Vector3.Distance(mb.transform.position, at) > R) continue;
                    var t = mb.GetType();
                    if (mb is Door door)
                        parts.Add($"Door {door.name} at {V(door.transform.position)} open {door.IsOpen} locked {door.IsLocked} agentCanOpen {door.CanAgentUseControlButton} link {(Get(door, "closedNavLink") as UnityEngine.Object)?.name ?? "-"}");
                    else if (t.FullName == "Unity.AI.Navigation.NavMeshLink")
                    {
                        var tr = mb.transform;
                        var sp = tr.TransformPoint((Vector3)Get(mb, "startPoint")); var ep = tr.TransformPoint((Vector3)Get(mb, "endPoint"));
                        string ends = $"{(NavMesh.SamplePosition(sp, out var h1, 0.5f, -1) ? "on" : "OFF")}/{(NavMesh.SamplePosition(ep, out var h2, 0.5f, -1) ? "on" : "OFF")}";
                        parts.Add($"NavMeshLink {mb.name} enabled {mb.isActiveAndEnabled} activated {Get(mb, "activated")} {V(sp)} -> {V(ep)} width {Get(mb, "width")} agent {Get(mb, "agentTypeID")} ends on nav mesh {ends}");
                    }
                    else if (t.FullName.StartsWith("Unity.AI.Navigation.") || t.Name == "NavMeshLinkExtension")
                        parts.Add($"{t.Name} {mb.name} enabled {mb.isActiveAndEnabled}");
                }
                foreach (var ob in FindObjectsByType<NavMeshObstacle>(FindObjectsSortMode.None))
                    if (ob != null && Vector3.Distance(ob.transform.position, at) <= R)
                        parts.Add($"NavMeshObstacle {ob.name} enabled {ob.isActiveAndEnabled} carving {ob.carving} size {V(ob.size)} at {V(ob.transform.position)}");
                var cols = Physics.OverlapSphere(at + Vector3.up * 1f, 2f, ~0, QueryTriggerInteraction.Ignore);
                parts.Add($"{cols.Length} colliders within 2 m of the break at 1 m height: " + string.Join(", ", cols.Take(14).Select(c => $"{c.name} (layer {c.gameObject.layer}, {V(c.bounds.size)})")));
            }
            catch (Exception e) { parts.Add("break diagnosis threw " + e.GetType().Name + ": " + e.Message); }
            return string.Join("; ", parts);
        }

        // ---------------------------------------------------------------------------------------- natives
        IEnumerator Natives()
        {
            var ai = Singleton<AIManager>.I;
            var natives = ai.sosigs.Where(s => Alive(s) && ((Patrol(s)?.patrolRoute != null) || InSquad(s))).Select(Watch).ToList();
            Info($"natives: {natives.Count} patrolling sosigs in the level ({string.Join(", ", natives.GroupBy(m => ProfileName(m.s)).Select(g => $"{g.Key} x{g.Count()}"))}); {ai.sosigs.Count} sosigs in all");
            float end = Time.time + window, next = Time.time;
            while (Time.time < end)
            {
                if (Time.time >= next) { foreach (var m in natives) Sample(m); next = Time.time + 0.25f; }
                yield return null;
            }
            foreach (var fam in new[] { "greydog", "other" })
            {
                var ms = natives.Where(m => m.s != null && Family(m.s) == fam).ToList();
                var calm = ms.Where(m => m.firstThreat < 0f && Alive(m.s)).ToList();
                var walked = calm.Where(Walked).ToList();
                Info($"natives {fam}: {ms.Count} patrolling, {calm.Count} never alerted, {walked.Count} of those walked (6 m path, 3 m from spawn) in {window:F0} s");
                foreach (var m in calm.Where(m => !Walked(m)))
                    Info($"native {fam} not walking: {m.name} path {m.path:F1} m, from spawn {m.maxDisp:F1} m, behaviors seen {Seen(m)}; {Diag(m.s)}");
            }
            // remove every sosig of the level, so the groups below meet no one (their deaths are not counted: destroyed)
            int removed = 0;
            foreach (var s in ai.sosigs.ToList()) if (s != null) { Destroy(s.gameObject); removed++; }
            foreach (var wn in FindObjectsByType<Weenie>(FindObjectsSortMode.None)) if (wn != null) { Destroy(wn.gameObject); removed++; }
            foreach (var route in FindObjectsByType<PatrolRoute>(FindObjectsSortMode.None)) keepRoutes.Add(route);
            yield return Wait(2f);
            Info($"natives: removed {removed} sosigs and weenies");
        }

        readonly List<PatrolRoute> keepRoutes = new List<PatrolRoute>();

        // behaviors an unalerted patroller may run before its patrol for a while (priorities above the patrol's 1 without
        // a threat): picking up a weapon it saw, investigating or looking at a sound, looking at a distraction
        static readonly HashSet<string> AllowedFirst = new HashSet<string> { "SosigBehaviorScavengeWeapon", "SosigBehaviorInvestigateSound", "SosigBehaviorLookAtDistraction" };

        bool Walked(Member m) => m.path >= 6f && m.maxDisp >= 3f;
        static string Seen(Member m) => string.Join(" ", m.seen.OrderByDescending(kv => kv.Value).Select(kv => $"{kv.Key}x{kv.Value}"));

        // ---------------------------------------------------------------------------------------- groups
        // The squad route: GetPatrolRouteThroughRooms over the three rooms (not the start room) farthest from the player,
        // as LevelLayoutCreatorLinear2Layer does for its boss squad. Made right after generation: the function retries
        // until the points are connected on the nav mesh, and closed doors carve it, so made later (after sosigs opened
        // doors) the retries, and with them the points, differed from run to run.
        Vector3[] squadRoute;
        void SquadRoute(GeneratedLevel level, int seed)
        {
            var player = Singleton<Player>.I.transform.position;
            Vector3[] roomPts = null;
            try
            {
                float cell = level.layout.cellSize;
                var rooms = level.layout.rooms.Skip(1).Where(rp => rp != null && rp.instance != null)
                    .OrderByDescending(rp => { var b = rp.Bounds2D; return Flat(new Vector3((b.Min.x + b.Max.x) * 0.5f * cell, 0, (b.Min.y + b.Max.y) * 0.5f * cell), player); })
                    .Take(3).ToArray();
                if (rooms.Length >= 2) roomPts = LevelLayoutUtils.GetPatrolRouteThroughRooms(rooms, level.layout, 2, seed + 7);
                Info($"squad route: rooms {string.Join(", ", rooms.Select(rp => rp.profile != null ? rp.profile.name : "?"))}, points {(roomPts != null ? string.Join(" ", roomPts.Select(V)) : "none")}");
                // the legs as the function left them, before any sosig opened a door: GetPatrolRouteThroughRooms checks
                // the first point of the first room against the first point of each other room, and each further point
                // against its room's first point (complete paths both ways, ArePointsConnectedByNavMesh), never
                // consecutive points of two rooms; the machine code (0x4D89604, 0x4D89BC8, v200596) does the same
                if (roomPts != null && roomPts.Length >= 2) Info($"squad route as made: {Links(roomPts)}");
            }
            catch (Exception e) { Info("GetPatrolRouteThroughRooms threw " + e.GetType().Name + ": " + e.Message); }
            squadRoute = roomPts;
        }

        IEnumerator Groups(GeneratedLevel level, int seed)
        {
            var player = Singleton<Player>.I.transform.position;

            // hall route: the level's hall route (CreatePatrolRoute names them "patrolRoute") farthest from the player
            Vector3[] hallPts = null;
            float best = -1f;
            foreach (var route in keepRoutes)
            {
                if (route == null || route.Length < 2) continue;
                var pts = Enumerable.Range(0, route.Length).Select(route.GetPoint).ToArray();
                float span = 0f; for (int i = 1; i < pts.Length; i++) span += Vector3.Distance(pts[i - 1], pts[i]);
                if (span < 8f) continue;
                float d = pts.Min(p => Vector3.Distance(p, player));
                if (d > best) { best = d; hallPts = pts; }
            }
            // squad route: made right after generation (SquadRoute), before any sosig opened or closed a door
            Vector3[] roomPts = squadRoute;
            if (roomPts != null && roomPts.Length < 2) roomPts = null;
            if (hallPts == null) hallPts = roomPts;
            if (roomPts == null) roomPts = hallPts;
            if (hallPts == null)
            {
                Check("setup: a route far from the player", false, $"{keepRoutes.Count} routes in the level, none 8 m long, and no room route");
                yield break;
            }
            Info($"hall route: {hallPts.Length} points {string.Join(" ", hallPts.Select(V))}, nearest {hallPts.Min(p => Vector3.Distance(p, player)):F0} m from the player; {Links(hallPts)}");
            if (!ReferenceEquals(roomPts, hallPts)) Info($"squad route: {Links(roomPts)}");

            var encGreydog = Asset<EnemyEncounter>("extref://footlong.base/EnemyEncounter/EE_Bunker_HallPatrol_GreyDog_Basic");
            var encOperator = Asset<EnemyEncounter>("extref://footlong.base/EnemyEncounter/EE_Bunker_HallPatrol_OperatorGuardT0");
            var bossSquad = Asset<SosigSquadDef>("extref://footlong.base/SosigSquad/Squad_Boss_Warehouse");
            var bossPatrol = Asset<SosigBehaviorPatrol>("extref://footlong.base/SosigBehaviorPatrol/Patrol Boss");
            var lazyPatrol = Asset<SosigBehaviorPatrol>("extref://footlong.base/Patrol Lazy");

            // the same seeds for every hall group: SpawnPatrollingEnemies' first draw picks the route point, so the
            // groups spawn on the same points (several encounters on one point, as a busy hall gets them)
            yield return Hall("greydog-hall", encGreydog, null, hallPts, level, seed + 101);
            yield return Hall("operator-hall", encOperator, null, hallPts, level, seed + 101);
            if (lazyPatrol != null) yield return Hall("greydog-hall-lazy", encGreydog, lazyPatrol, hallPts, level, seed + 101);
            else Info("Patrol Lazy did not resolve: greydog-hall-lazy left out");
            // a leg the nav mesh does not connect is the game's own on the room route only (see waypoints in Observe)
            bool throughRooms = squadRoute != null && ReferenceEquals(roomPts, squadRoute);
            yield return Squad("boss-squad", bossSquad, bossPatrol, roomPts, seed + 303, throughRooms);
            yield return Squad("greydog-squad", MakeSquad(GreydogProfile), null, roomPts, seed + 404, throughRooms);
            yield return Squad("operator-squad", MakeSquad(OperatorProfile), null, roomPts, seed + 505, throughRooms);
        }

        // nav mesh paths between consecutive route points (both ways), as ArePointsConnectedByNavMesh asks
        string Links(Vector3[] pts)
        {
            var parts = new List<string>();
            int diag = 0;
            for (int i = 1; i < pts.Length; i++)
            {
                var a = new NavMeshPath(); var b = new NavMeshPath();
                bool fa = NavMesh.CalculatePath(pts[i - 1], pts[i], -1, a), fb = NavMesh.CalculatePath(pts[i], pts[i - 1], -1, b);
                parts.Add($"{i - 1}-{i} {(fa ? a.status.ToString() : "none")}/{(fb ? b.status.ToString() : "none")}");
                if ((!fa || a.status != NavMeshPathStatus.PathComplete) && diag++ < 2) Info($"nav break on leg {i - 1}-{i}: {NavBreak(pts[i - 1], pts[i])}");
            }
            return "paths " + string.Join(", ", parts);
        }

        static SosigSquadDef MakeSquad(string profile)
        {
            var def = ScriptableObject.CreateInstance<SosigSquadDef>();
            var p = ExternalReference<SosigProfile>.Create(profile);
            Set(def, "leader", p);
            Set(def, "followers", new[] { p, p, p });
            Set(def, "bots", new ExternalReference<ItemDef>[0]);
            def.name = "PortTest squad " + profile.Substring(profile.LastIndexOf('/') + 1);
            return def;
        }

        static HashSet<GameObject> Roots() => new HashSet<GameObject>(SceneManager.GetActiveScene().GetRootGameObjects());

        IEnumerator Hall(string g, EnemyEncounter enc, SosigBehaviorPatrol patrol, Vector3[] pts, GeneratedLevel level, int seed)
        {
            if (enc == null) { Check($"{g}: spawned", false, "the encounter asset did not resolve"); yield break; }
            var before = Roots();
            var sosigsBefore = new HashSet<Sosig>(FindObjectsByType<Sosig>(FindObjectsSortMode.None));
            PatrolRoute route = null;
            try
            {
                route = LevelLayoutUtils.CreatePatrolRoute(pts);
                for (int k = 0; k < 4; k++) LevelLayoutUtils.SpawnPatrollingEnemies(route, enc, patrol, level, seed + k);
            }
            catch (Exception e) { Check($"{g}: spawned", false, "threw " + e.GetType().Name + ": " + e.Message); }
            var members = FindObjectsByType<Sosig>(FindObjectsSortMode.None).Where(s => !sosigsBefore.Contains(s)).Select(Watch).ToList();
            var routePts = route != null ? Enumerable.Range(0, route.Length).Select(route.GetPoint).ToArray() : pts;
            Check($"{g}: spawned", members.Count > 0, $"{members.Count} sosigs: {string.Join(", ", members.Select(m => $"{m.name} team {m.s.team} at {V(m.spawn)}"))}");
            if (members.Count > 0)
            {
                var off = members.Where(m => routePts.Min(p => Vector3.Distance(p, m.spawn)) > 3f).ToList();
                Check($"{g}: spawn point", off.Count == 0, off.Count == 0 ? "every member within 3 m of a route point" : string.Join("; ", off.Select(m => $"{m.name} {routePts.Min(p => Vector3.Distance(p, m.spawn)):F1} m from the route")));
                int together = members.Count(m => members.Any(o => o != m && Vector3.Distance(o.spawn, m.spawn) < 0.3f));
                Info($"{g}: {together} of {members.Count} members spawned within 0.3 m of another member; route {string.Join(" ", routePts.Select(V))}");
                // the start of each patrol: SosigBehaviorPatrol.OnStart takes the closest route point and a direction
                // (`!route.randomDirection || 0.5 < UnityEngine.Random.value`, the global generator); members in spawn
                // order (instance ids, newest last), with the generator's state when the group was spawned
                Info($"{g}: UnityEngine.Random state at spawn {RandomStateText()}; members in spawn order: " +
                     string.Join(", ", members.OrderByDescending(m => m.s.GetInstanceID()).Select(m => $"{m.name} at {V(m.spawn)}")));
                StartCoroutine(LogPatrolStarts(g, members, route));
                yield return Observe(g, members);
            }
            Cleanup(before);
            yield return Wait(2f);
        }

        IEnumerator Squad(string g, SosigSquadDef def, SosigBehaviorPatrol patrol, Vector3[] pts, int seed, bool throughRooms)
        {
            if (def == null) { Check($"{g}: spawned", false, "the squad asset did not resolve"); yield break; }
            if (pts == null || pts.Length < 2) { Check($"{g}: spawned", false, "no route of 2+ points for the squad"); yield break; }
            if (patrol == null) patrol = ScriptableObject.CreateInstance<SosigBehaviorPatrol>();
            var before = Roots();
            var sosigsBefore = new HashSet<Sosig>(FindObjectsByType<Sosig>(FindObjectsSortMode.None));
            // where the machine code puts the leader: one Next(0, n) picks the point, then Next(-2, 2) for x and z
            var dr = new DeterministicRandom(seed).random;
            int i0 = dr.Next(0, pts.Length);
            int jx = dr.Next(-2, 2), jz = dr.Next(-2, 2);
            var expect = new Vector3(pts[i0].x + jx, pts[i0].y, pts[i0].z + jz);
            // and where the code before #565 put it: three draws (z, x, y from three points), the jitter two draws later
            var dw = new DeterministicRandom(seed).random;
            int wz = dw.Next(0, pts.Length), wx = dw.Next(0, pts.Length), wy = dw.Next(0, pts.Length);
            int wjx = dw.Next(-2, 2), wjz = dw.Next(-2, 2);
            var wrong = new Vector3(pts[wx].x + wjx, pts[wy].y, pts[wz].z + wjz);
            Exception thrown = null;
            try { LevelLayoutUtils.SpawnSquad(def, patrol, pts, seed); }
            catch (Exception e) { thrown = e; }
            var news = FindObjectsByType<Sosig>(FindObjectsSortMode.None).Where(s => !sosigsBefore.Contains(s)).ToList();
            var leader = news.FirstOrDefault(s => s.Squad != null && s.Squad.leader == s);
            var members = news.Select(Watch).ToList();
            foreach (var m in members) { m.follower = m.s != leader; m.partialOk = throughRooms; }
            Check($"{g}: spawned", members.Count > 0 && thrown == null, $"{members.Count} sosigs{(thrown != null ? ", threw " + thrown.GetType().Name + ": " + thrown.Message : "")}: {string.Join(", ", members.Select(m => $"{m.name}{(m.follower ? "" : " (leader)")} team {m.s.team} at {V(m.spawn)}"))}");
            if (leader != null)
            {
                // the spawn position as SpawnSosig got it (the agent may still snap it onto the nav mesh: a tolerance,
                // and the nearer of the two candidates decides)
                var at = members.First(m => m.s == leader).spawn;
                float dOk = Flat(at, expect), dWrong = Flat(at, wrong);
                bool same = Flat(expect, wrong) < 0.5f;
                bool ok = dOk < 1.5f && (same || dOk < dWrong);
                Check($"{g}: spawn point", ok, $"leader at {V(at)}; the machine code's spawn point {V(expect)} (route point {i0} {V(pts[i0])} + ({jx}, 0, {jz})) {dOk:F2} m away; " +
                      $"the three-draw point {V(wrong)} {dWrong:F2} m away{(same ? " (the two coincide for this seed: not decisive)" : "")}; nearest route point {pts.Min(p => Flat(p, at)):F1} m");
            }
            else if (members.Count > 0) Check($"{g}: spawn point", false, "no squad leader among the spawned sosigs");
            if (members.Count > 0) yield return Observe(g, members);
            Cleanup(before);
            yield return Wait(2f);
        }

        static string RandomStateText()
        {
            var st = UnityEngine.Random.state;
            return JsonUtility.ToJson(st);
        }

        // each member's patrol start once its behavior has started: the target index and direction OnStart chose
        IEnumerator LogPatrolStarts(string g, List<Member> members, PatrolRoute route)
        {
            yield return Wait(1f);
            var parts = new List<string>();
            foreach (var m in members.OrderByDescending(x => x.s != null ? x.s.GetInstanceID() : 0))
            {
                try
                {
                    var pb = m.s != null ? Patrol(m.s) : null;
                    parts.Add(pb == null ? $"{m.name}: no patrol" : $"{m.name}: target {Get(pb, "targetIndex")}, direction {Get(pb, "direction")}");
                }
                catch (Exception e) { parts.Add($"{m.name}: {e.GetType().Name}"); }
            }
            Info($"{g}: patrol starts (1 s in; route randomDirection {(route != null ? route.randomDirection.ToString() : "-")}): {string.Join("; ", parts)}");
        }

        void Cleanup(HashSet<GameObject> before)
        {
            SetPhase("between groups");
            // every new root of the active scene, except VfxManager's pooled impact effect instances (inactive at the
            // scene root): destroying those left destroyed instances in the pool, and the next shot that drew one threw
            // and lost the rest of that frame's hits
            int n = 0;
            foreach (var go in SceneManager.GetActiveScene().GetRootGameObjects())
                if (!before.Contains(go) && go != gameObject && go.GetComponentInChildren<ProjectileImpactEffect>(true) == null) { Destroy(go); n++; }
            Info($"removed {n} objects the group brought");
        }

        // ---------------------------------------------------------------------------------------- watching a group
        IEnumerator Observe(string g, List<Member> members)
        {
            SetPhase(g);
            float start = Time.time, end = start + window, next = start, report = start + 10f;
            bool ordersChecked = false;
            var at8 = new Dictionary<Member, string>();
            while (Time.time < end)
            {
                if (Time.time >= next) { foreach (var m in members) Sample(m); next = Time.time + 0.25f; }
                if (!ordersChecked && Time.time - start >= 8f)
                {
                    ordersChecked = true;
                    foreach (var m in members)
                        at8[m] = Alive(m.s) && m.s.brain.CurrentBehavior != null ? m.s.brain.CurrentBehavior.GetType().Name : "none";
                }
                if (Time.time >= report)
                {
                    report += 10f;
                    foreach (var m in members) Log($"{g} t+{Time.time - start:F0} s {m.name}: path {m.path:F1} m, from spawn {m.maxDisp:F1} m, waypoints {m.idxChanges}; {Diag(m.s)}");
                }
                yield return null;
            }

            // patrol order: the order exists, the member ran it in the window, and 8 s in it ran its patrol or a behavior
            // an unalerted sosig may legitimately run first (see the header)
            {
                var bad = new List<string>();
                foreach (var m in members)
                {
                    if (!Alive(m.s)) { bad.Add(m.name + " dead"); continue; }
                    var pat = Patrol(m.s);
                    bool hasOrder = m.follower ? Behaviors(m.s).Any(IsSquadBehavior) : (pat != null && pat.patrolRoute != null && pat.patrolRoute.Length >= 2);
                    string own = m.follower ? "SosigBehaviorSquad" : nameof(SosigBehaviorPatrol);
                    bool ran = m.seen.ContainsKey(own);
                    string b8 = at8.TryGetValue(m, out var x) ? x : "?";
                    bool ok8 = b8 == own || AllowedFirst.Contains(b8) || m.firstThreat >= 0f;
                    if (!hasOrder || !ran || !ok8)
                        bad.Add($"{m.name}: {(hasOrder ? "" : "no patrol / squad order; ")}{(ran ? "" : $"never ran {own}; ")}{(ok8 ? "" : $"8 s in ran {b8}; ")}behaviors seen {Seen(m)}");
                }
                Check($"{g}: patrol order", bad.Count == 0, bad.Count == 0
                    ? $"{members.Count} members ran their patrol; 8 s in: {string.Join(", ", members.Select(m => at8.TryGetValue(m, out var x) ? x : "?").GroupBy(n => n).Select(gr => $"{gr.Key} x{gr.Count()}"))}"
                    : string.Join(" | ", bad));
            }

            var alerted = members.Where(m => m.firstThreat >= 0f).ToList();
            foreach (var m in alerted) Info($"{g}: {m.name} had a main threat {m.firstThreat - start:F1} s in ({m.ThreatText}): left out of walks / waypoints");
            var calm = members.Where(m => m.firstThreat < 0f && Alive(m.s)).ToList();
            if (calm.Count == 0)
            {
                Check($"{g}: walks", false, "could not be measured: every member was alerted or dead");
            }
            else
            {
                // A stall is excused when what held the member is the original's own behavior (see the notes below):
                // door traffic, squad traffic, the reachable end of a partial leg of the room route, or a behavior an
                // unalerted sosig may run before its patrol. Past 60 s it fails all the same.
                bool Excused(Member m) => m.maxStallAtDoorWithOthers || m.maxStallAmongSquad || (m.maxStallAtPartialEnd && m.partialOk) ||
                                          AllowedFirst.Contains(m.maxStallBehavior);
                string Why(Member m) => m.maxStallAtPartialEnd ? "at the reachable end of a partial leg" : m.maxStallAtDoorWithOthers ? "at a door with others in the way"
                                      : m.maxStallAmongSquad ? "among its own squad" : AllowedFirst.Contains(m.maxStallBehavior) ? "running " + m.maxStallBehavior : "with nothing to explain it";
                // a stand of 20 s or more that is excused explains a member that did not walk, and its squad's
                // followers (they hold station behind their leader)
                Member Lead(Member m) => m.follower ? members.FirstOrDefault(o => !o.follower && o != m) : m;
                bool HeldExcused(Member m) { var l = Lead(m); return l != null && l.maxStall >= 20f && Excused(l) && l.maxStall <= 60f; }

                var stuck = calm.Where(m => !Walked(m) && !HeldExcused(m)).ToList();
                foreach (var m in calm.Where(m => !Walked(m) && HeldExcused(m)))
                    Info($"{g}: {m.name} walked {m.path:F1} m ({m.maxDisp:F1} m from spawn): {(m.follower ? "its leader" : "it")} stood {Lead(m).maxStall:F1} s {Why(Lead(m))}");
                Check($"{g}: walks", stuck.Count == 0, stuck.Count == 0
                    ? string.Join("; ", calm.Select(m => $"{m.name} {m.path:F1} m, {m.maxDisp:F1} m from spawn{(!Walked(m) ? " (held: see the INFO line)" : "")}"))
                    : $"{stuck.Count} of {calm.Count} did not: " + string.Join(" | ", stuck.Select(m => $"{m.name} path {m.path:F1} m, from spawn {m.maxDisp:F1} m, behaviors seen {Seen(m)}; {Diag(m.s)}")));
                var patrollers = calm.Where(m => !m.follower).ToList();
                if (patrollers.Count > 0)
                {
                    // route progress: two arrivals at the next point (zero legs, where a route point repeats, not
                    // counted), or (a long leg) half of the current leg's nav mesh path or 10 m of it done, or it stands
                    // at the reachable end of a partial leg of the room route; and no stall over 8 s (60 s when excused)
                    string Leg(Member m) => $"{m.name}: arrived {m.moves} times{(m.zeroLegs > 0 ? $" (and {m.zeroLegs} zero legs: a repeated point or a spawn on the point)" : "")}" +
                                            $"{(m.retargets > 0 ? $", target changed {m.retargets} times before it got there" : "")}, legs [{string.Join(", ", m.legs)}], " +
                                            $"current leg {LegName(m.legFrom)}->{LegName(m.legTo)} {(m.legStartLen < 0 ? "?" : m.legStartLen.ToString("F0"))} m, {(m.legNowLen < 0 ? "?" : m.legNowLen.ToString("F0"))} m left" +
                                            $"{(m.nowPartial ? $" (partial: the reachable part; {m.legGap:F0} m short of the point)" : "")}; longest stall {m.maxStall:F1} s{(m.maxStall > 8f ? " " + Why(m) : "")}; {Follow(m)}";
                    bool Progress(Member m) => m.moves >= 2 || (m.legStartLen > 0f && m.legNowLen >= 0f && m.legStartLen - m.legNowLen >= Mathf.Min(10f, 0.5f * m.legStartLen)) ||
                                               (m.partialOk && AtPartialEnd(m)) || HeldExcused(m) || (m.moves >= 1 && m.path >= 0.5f * m.owed);
                    // Route following, the same purpose without depending on where the member starts: its first direction is
                    // a coin flip on Unity's global random generator (SosigBehaviorPatrol.OnStart with randomDirection), so a
                    // member can start against the others and lose its time to crowding in a single-lane hall. Progress
                    // (above) also holds for a member that arrived at a point at least once and walked at least half of what
                    // its uncrowded, non-idle time allows at its agent's speed. Every patroller, whatever its progress,
                    // fails when it moved away from its own current target for more than 3 s with no other sosig within
                    // CrowdRadius (turning back for no reason) or stood more than OffRoute from its hall route for more than
                    // 2 s (leaving the route). Crowded time is reported with the closest distance. The stall rule stands
                    // apart (StallBad), unchanged.
                    bool TurnsOrLeaves(Member m) => m.wrongWayTime > 3f || m.offRouteTime > 2f;
                    bool RouteFollowing(Member m) => m.moves >= 1 && m.path >= 0.5f * m.owed && !TurnsOrLeaves(m);
                    string Follow(Member m) => $"route following: arrived {m.moves}, away from its target uncrowded {m.wrongWayTime:F1} s{(m.wrongWayAt.Length > 0 ? $" (first at {m.wrongWayAt})" : "")}, " +
                                               $"crowded {m.crowdTime:F1} s (closest {(m.minCrowd < 99f ? m.minCrowd.ToString("F1") : "-")} m), off route {m.offRouteTime:F1} s (farthest {m.maxOffRoute:F1} m{(m.partialOk ? ", room route: not judged" : "")}), " +
                                               $"walked {m.path:F1} m of {0.5f * m.owed:F1} m owed (half of {m.owed:F1} m) -> {(RouteFollowing(m) ? "follows" : TurnsOrLeaves(m) ? "turns back or leaves the route" : "does NOT follow")}";
                    // a stall at a door with other sosigs in the way is door traffic: two-way traffic through one doorway
                    // (the door's link and obstacle switching, the agent's door traversal, its button and auto-close, and
                    // the sliding panels match the machine code and the content: checked 2026-12-14).
                    // a stall among its own squad (another member within 1 m) is squad traffic: Unity's avoidance among the
                    // squad's members where the route doubles back (followers hold station 1 m behind the sosig ahead
                    // and are not pushed aside; the squad, patrol, and locomotor code and the agents' data match the
                    // original).
                    // a stand at the reachable end of a partial leg of the room route: the patrol walks to the end of
                    // its partial path and holds there, since AtDestination never comes (SosigBehaviorPatrol and
                    // SosigLocomotor match the original), on a leg GetPatrolRouteThroughRooms left unchecked.
                    // All reported with what was around the member, counted as a failure only past 60 s.
                    bool StallBad(Member m) => m.maxStall > (Excused(m) ? 60f : 8f);
                    foreach (var m in patrollers.Where(m => m.maxStall > 8f && Excused(m)))
                        Info($"{g}: {m.name} stood {m.maxStall:F1} s {Why(m)} at {V(m.maxStallAt)}: {m.maxStallCtx}");
                    foreach (var m in patrollers.Where(m => m.partialLegs.Count > 0))
                        Info($"{g}: {m.name} was sent along {m.partialLegs.Count} leg(s) the nav mesh does not connect " +
                             $"({(m.partialOk ? "the room route: GetPatrolRouteThroughRooms leaves consecutive points of two rooms unchecked" : "a hall route: the level's own, it must be connected")}): " +
                             string.Join(" | ", m.partialLegs) + $"; now {(AtPartialEnd(m) ? $"it holds at the reachable end {V(m.legEnd)}" : m.nowPartial ? $"{m.legNowLen:F1} m short of the reachable end" : "on a connected leg")}; " +
                             $"the gap: {NavBreak(m.firstPartialEnd, m.firstPartialTarget)}");
                    var bad = patrollers.Where(m => !Progress(m) || StallBad(m) || TurnsOrLeaves(m)).ToList();
                    Check($"{g}: waypoints", bad.Count == 0, bad.Count == 0 ? string.Join("; ", patrollers.Select(Leg))
                        : string.Join(" | ", bad.Select(m => Leg(m) + (StallBad(m) ? $" (stalled at {V(m.maxStallAt)}; around it then: {m.maxStallCtx}; now: {Diag(m.s)})" : ""))));
                }
            }
            yield return Engage(g, members);
        }

        // the vision sensor of a sosig as its brain has it (AISensor is FootlongAI's: read by reflection) and the
        // perception multiplier of what it runs now (a patrol: Attentive, sight distance x0.35, angle x0.6)
        static void Vision(Sosig s, out int mask, out float radius, out float halfAngle)
        {
            object sensor = Get(s.brain, "visionSensor");
            mask = sensor != null && Get(sensor, "LayerMask") is LayerMask lm ? lm.value : ~0;
            float maxR = sensor != null ? (float)Get(sensor, "MaxRadius") : 10f, h = sensor != null ? (float)Get(sensor, "HorizontalAngle") : 90f;
            var pm = s.brain.CurrentBehavior != null ? s.brain.CurrentBehavior.GetPerceptionMultiplier() : default;
            float sd = s.brain.CurrentBehavior != null ? pm.sightDistance : 1f, fov = s.brain.CurrentBehavior != null ? pm.sightFOV : 1f;
            radius = maxR * sd; halfAngle = h * fov * 0.5f;
        }

        // a clear line from a to b on the mask, colliders of sosigs not counted (bodies are not walls)
        static bool Clear(Vector3 a, Vector3 b, int mask, out string blocker)
        {
            blocker = "";
            var d = b - a; float len = d.magnitude;
            foreach (var h in Physics.RaycastAll(a, d / len, len, mask, QueryTriggerInteraction.Ignore).OrderBy(h => h.distance))
            {
                if (h.collider.GetComponentInParent<Sosig>() != null) continue;
                blocker = $"{h.collider.name} (layer {LayerMask.LayerToName(h.collider.gameObject.layer)}) at {h.distance:F1} m";
                return false;
            }
            return true;
        }

        static Vector3 HeadOf(Sosig s)
        {
            try { return s.body.HeadLink.transform.position; } catch (Exception) { return s.transform.position + Vector3.up * 1.6f; }
        }

        static bool TryPlace(Member m, out Vector3 spot, out string how)
        {
            spot = default; how = "";
            Vision(m.s, out int mask, out float radius, out float half);
            var head = HeadOf(m.s);
            Vector3 fwd;
            try { fwd = m.s.body.HeadLink.transform.forward; } catch (Exception) { fwd = m.s.transform.forward; }
            fwd.y = 0; if (fwd.sqrMagnitude < 1e-4f) fwd = m.s.transform.forward; fwd.Normalize();
            float maxD = Mathf.Clamp(radius * 0.5f, 2.5f, 6f), maxA = Mathf.Min(20f, half * 0.6f);
            var tried = new List<string>();
            foreach (float dist in new[] { maxD, maxD * 0.75f, maxD * 0.5f })
                foreach (float ang in new[] { 0f, maxA * 0.5f, -maxA * 0.5f, maxA, -maxA })
                {
                    var p = m.s.transform.position + Quaternion.Euler(0, ang, 0) * fwd * dist;
                    if (!NavMesh.SamplePosition(p, out var hit, 0.75f, -1)) { tried.Add($"{dist:F1} m {ang:F0} deg: no nav mesh"); continue; }
                    var chest = hit.position + Vector3.up * 1.3f;
                    if (!Clear(head, chest, mask, out string blk)) { tried.Add($"{dist:F1} m {ang:F0} deg: blocked by {blk}"); continue; }
                    var to = chest - head; float a = Vector3.Angle(new Vector3(to.x, 0, to.z), fwd);
                    spot = hit.position;
                    how = $"spot {V(spot)}, {Vector3.Distance(head, chest):F1} m from its head, {a:F0} deg off its facing; line of sight clear on mask 0x{mask:X8}; its vision now: radius {radius:F1} m, half angle {half:F0} deg";
                    return true;
                }
            how = $"{m.name}: " + string.Join("; ", tried.Take(6));
            return false;
        }

        IEnumerator Engage(string g, List<Member> members)
        {
            var live = members.Where(m => Alive(m.s)).ToList();
            if (live.Count == 0) { Check($"{g}: engages", false, "no member alive"); yield break; }
            var profile = Asset<SosigProfile>(TargetProfile);
            if (profile == null) { Check($"{g}: engages", false, "SProfile_SoSecGuard_T0 did not resolve"); yield break; }
            // Where to put the opponent: in front of one member, inside its vision cone and well inside its sight range,
            // on the nav mesh, with a clear line from the member's head (the vision sensor sits on the head link) to the
            // opponent's chest on the layers the sensor's occlusion uses (AISensor.LayerMask). Members are tried in turn,
            // then again every 0.5 s for up to 10 s (they walk); the spot, distance, and line-of-sight result are reported.
            Member watcher = null; Vector3 spot = default; string how = "";
            for (float tEnd = Time.time + 10f; watcher == null && Time.time < tEnd;)
            {
                foreach (var m in live.Where(x => Alive(x.s)))
                {
                    if (TryPlace(m, out spot, out how)) { watcher = m; break; }
                }
                if (watcher == null) yield return Wait(0.5f);
            }
            if (watcher == null)
            {
                Check($"{g}: engages", false, "could not place the opponent in sight of any member within 10 s: " + how);
                yield break;
            }
            Sosig target = null;
            var look = watcher.s.transform.position - spot; look.y = 0;
            try { target = Singleton<AIManager>.I.SpawnSosig(profile, spot, Quaternion.LookRotation(look.sqrMagnitude > 0.01f ? look : Vector3.forward), AIManager.Team.Friendly, true, 4242); }
            catch (Exception e) { Check($"{g}: engages", false, "spawning the opponent threw " + e.GetType().Name + ": " + e.Message); yield break; }
            Info($"{g}: opponent placed for {watcher.name}: {how}");
            var from = live.ToDictionary(m => m, m => m.s.transform.position);
            float t0 = Time.time;
            Member engaged = null;
            while (Time.time - t0 < 20f && engaged == null)
            {
                foreach (var m in live)
                {
                    if (!Alive(m.s) || target == null) continue;
                    bool threat = false;
                    try { threat = m.s.brain.HasMainThreat && m.s.brain.MainThreat.entity == target.AIEntity; } catch (Exception) { }
                    var cur = m.s.brain.CurrentBehavior;
                    if (threat && !(cur is SosigBehaviorPatrol) && !IsSquadBehavior(cur)) { engaged = m; break; }
                }
                yield return null;
            }
            string Sight()
            {
                if (target == null || !Alive(watcher.s)) return "opponent or watcher gone";
                Vision(watcher.s, out int mask, out float radius, out float half);
                var hd = HeadOf(watcher.s); var th = HeadOf(target);
                bool clear = Clear(hd, th, mask, out string blk);
                return $"{watcher.name} to the opponent now {Vector3.Distance(hd, th):F1} m, line of sight {(clear ? "clear" : "blocked by " + blk)}, vision radius {radius:F1} m";
            }
            if (engaged != null)
                Check($"{g}: engages", true, $"{engaged.name} took the opponent at {V(spot)} as main threat after {Time.time - t0:F1} s and runs {engaged.s.brain.CurrentBehavior.GetType().Name}; moved {Vector3.Distance(from[engaged], engaged.s.transform.position):F1} m so far; placed: {how}");
            else
                Check($"{g}: engages", false, $"no member took the opponent at {V(spot)} as main threat and left its patrol within 20 s; placed: {how}; {Sight()}: " + string.Join(" | ", live.Select(m => $"{m.name}: {Diag(m.s)}")));
            yield return Wait(3f);
            if (engaged != null) Info($"{g}: 3 s later {engaged.name} moved {Vector3.Distance(from[engaged], engaged.s != null ? engaged.s.transform.position : from[engaged]):F1} m");
            if (target != null) Destroy(target.gameObject);
        }
    }
}
