// RETUBED.exe: the one program of the release, and the only file a person needs to double-click. Built by
// recomp/release/build_release.py for .NET Framework 4 (part of Windows 10 and 11).
//
// The release folder: RETUBED.exe and README.txt at the top, everything else in app\ (python, converter, tools, ...).
// <app> below is that app folder (a release folder of the earlier layout, with everything at the top, still works:
// then <app> is this program's own folder). <data> is RECOMPLAUNCHER_DATA when RecompLauncher starts it, else the
// recompdata folder next to this program.
//
// Started by a person without options it opens one small window: set the game up, play, update.
//   not built yet     where the game comes from: "From my Quest", "Coming from Venture?" (the Quest emulator on this PC:
//                     a page that shows what Venture has - game, build, saves - and brings both over; "From Venture"
//                     on the later pages takes the game straight away) or
//                     "From this PC..." (the two files), then the build with a progress bar
//   built             "Play"; and "Update to X" when an earlier look at the release page found a newer RETUBED.
//                     With Shift held the button is "Play (Debug)": the game writes a detailed log, and rl_play.py
//                     --debug records the PC around it (<data>\logs\debug); the page after the game offers the zip
//   after an update   the game is built again (at once when the person has just said yes to the update)
//   Saves             the save slots of this PC and of the Quest: copy one across, swap two (SavesView.cs)
//   Options           the update setting, look for an update now, set up again; a link to the Mods page
//                     and Add to Steam (gui.py steam add: RETUBED.exe --play as a non-Steam game, also offered once
//                     on the page after a build); the language of the window (launcher/Lang.cs: one entry per file in
//                     launcher/lang/, saved with gui.py set --lang; the window starts again in it)
//   Mods              every mod, BepInEx plugins and Quest mods, in one list (ModsView.cs; gui.py mods ...): install,
//                     turn on and off, uninstall, and the master switch (off by default: gui.py mods on|off; on
//                     downloads BepInEx once into <data>\mods). Files dropped there are installed. Before Play, Quest
//                     mods that changed are prepared (gui.py mods prepare) with the progress page. Mod browser opens
//                     the mod list of the project's RETUBED-Mods repository (gui.py mods browse): search, install
//                     with a click
// The window shows and asks; the work is recomp/release/gui.py, run hidden with the release's own Python, one command
// per run, whose JSON lines it reads (see there). A command that is running is ended, with everything it started,
// when Stop is pressed or the window is closed (a Windows job object); a build continues the next time.
// One window per data folder (a named mutex), and one build at a time per data folder: a build, an update, and the
// pre-order DLC hold <data>\setup.lock (rl_build.py SetupLock; ApplyUpdate here too). While another RETUBED holds it
// (a build from a command line, the console setup, RecompLauncher), gui.py says "busy" and the window shows only
// "Setup in progress" with Try again and Close; nothing is changed.
// The game is started as before (rl_play.py through pythonw.exe); the window steps aside and comes back when the
// game is closed.
//
//   RETUBED.exe                 the window
//   RETUBED.exe --setup         the window, on its set-up page (copy the game files again)
//   RETUBED.exe --update [zip]  the window, updating: from the release page, or from the given zip (a RETUBED zip
//                               dragged onto this program or into the window is the same). gui.py leaves the new
//                               release in <data>\update\staged; this program moves it into place (the app folder
//                               it replaces is set aside as app.old and this program itself renamed aside, which
//                               Windows allows while it runs; the new RETUBED.exe removes both) and starts the new
//                               RETUBED.exe.
//   RETUBED.exe --play [flags]  start the game at once, no window (a shortcut, or from inside the headset); so does
//                               any other option: [--desktop] [--hub | --range] [--no-sound] [--check] [--debug]
//                               [-- <player flags>]   (--debug: as Play (Debug))
//                               The window opens instead on the rebuild page when the game was built by another
//                               release, and on the update page (Update to X, or Play) when a newer release is known
//                               and Play was not pressed for it yet (gui.py playcheck; --play-anyway skips this)
//   RETUBED.exe --headset [..]  the headset tool (recomp/headset.py) in a console window
//   RETUBED.exe --console       the set-up as questions in a console window (first_run.py), as in earlier releases
//   tests: --data DIR (another data folder), --auto "a;b;..." (press these by itself: quest, pick=PATH, build,
//          continue, update, play-as-is, nosaves, noupdates, options, check, back, ok, exit; saves, and on that
//          page SavesView's own: drag=pc,1,hs,3, pickfile=PATH, dest=pc|hs|venture, select=pc,2, export=PATH,
//          holddelete=SECONDS ... (SavesView.Auto); modspage (the Mods page, from the main page or Options), and on
//          it: mods / nomods (the switch), install=PATH[|PATH...], toggle=ID (turning off a mod others that are on
//          need: then confirm or cancel), select=ID, uninstall=ID (then confirm or
//          cancel, keepsettings=off before confirm unticks Keep settings), move=ID,up|down, option=ID,OPTION,on|off,
//          console=on|off (the Console window box), settings=ID
//          (a plugin's Settings view, and on it: set=KEY=VALUE or set=SECTION/KEY=VALUE, defaults, save, cancel),
//          prepare (the Quest mods prepared as before Play, then
//          back to the page), updates (waits for the background look for mod updates and the list it changes),
//          update=ID, updateall, undo=ID, notes=ID (a mod update from its GitHub repository), search=TEXT, back,
//          browse (the mod list, and on it: search=TEXT, select=ID, install or install=ID, refresh, back);
//          drop=PATH[|PATH...] there installs too); in Options, modsauto=on|off (Update mods automatically) and
//          lang=CODE (the language: the window starts again in it, with the steps left);
//          --shots DIR (a PNG of every page), --saves-dest DIR and
//          --saves-adb EXE (the Saves page works on that saves folder / with that adb); Play (Debug): --test-shift
//          (Shift counts as held), steps shift / unshift (the same, with a picture), playcmd=FILE (what Play would run,
//          written to FILE; nothing is started), debug-running and debug-finished=CODE (the two debug pages, no game)
//
// For RecompLauncher (RECOMPLAUNCHER=1, or --prepare) there is no window at all:
//   RETUBED.exe --prepare --apk=<apk> --data=<footlong.base.hdog> [--datadir <data>] [more rl_build.py options]
//       the setup step: runs <app>\python\python.exe -E -s <app>\converter\recomp\release\rl_build.py --install <app>
//       ... and passes its lines (progress / wrong-input / messages, UTF-8) through to this program's own output
//   RETUBED.exe [flags]
//       play: runs <app>\python\pythonw.exe -E -s <app>\converter\recomp\release\rl_play.py --game <data>\game ...
// The exit code is the step's or the game's. This program itself never uses the network: looking for a newer release
// and downloading it is update.py's work, through gui.py.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using Microsoft.Win32;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

// Every text of the window's own pages (the Mods page's are in ModsView.cs, ModsText; the Saves page's in SavesView.cs,
// SavesText). One place, so it can be reworded without touching the code. {0}, {1}: filled in where it is shown (the
// comment says with what). The sentences gui.py sends are in recomp/release/gui.py and modman.py, TEXT.
internal static class LauncherText
{
    // ---- always there
    public static string Title { get { return Lang.T("LauncherText.Title", "RETUBED"); } }                                   // the window's title and headline
    public static string Version { get { return Lang.T("LauncherText.Version", "Version {0} for game build {1}"); } }          // under the headline; {0}: RETUBED's version, {1}: the game build
    public static string VersionDated { get { return Lang.T("LauncherText.VersionDated", "Version {0} for game build {1} ({2})"); } }  // the same with the store's name of the build; {2}: that name
    public static string Saves { get { return Lang.T("LauncherText.Saves", "Saves"); } }                                     // link, bottom row
    public static string Options { get { return Lang.T("LauncherText.Options", "Options"); } }                                 // link, bottom row
    public static string Details { get { return Lang.T("LauncherText.Details", "Details"); } }                                 // link, bottom row: shows the log under the page
    public static string Stop { get { return Lang.T("LauncherText.Stop", "Stop"); } }                                       // button on progress pages
    public static string Back { get { return Lang.T("LauncherText.Back", "Back"); } }                                       // button
    public static string Ok { get { return Lang.T("LauncherText.Ok", "OK"); } }                                           // button
    public static string Cancel { get { return Lang.T("LauncherText.Cancel", "Cancel"); } }                                   // button
    public static string Close { get { return Lang.T("LauncherText.Close", "Close"); } }                                     // button
    public static string TryAgain { get { return Lang.T("LauncherText.TryAgain", "Try again"); } }                              // button
    public static string Failed { get { return Lang.T("LauncherText.Failed", "Something went wrong. Details has more."); } }  // a message's text when the step gave no reason
    public static string Loading { get { return Lang.T("LauncherText.Loading", "Loading..."); } }                              // the page while the window looks at its folder

    // ---- the first page and setting up again
    public static string NoStatusTitle { get { return Lang.T("LauncherText.NoStatusTitle", "Something went wrong"); } }              // message headline: the window could not read its own folder
    public static string NoStatus { get { return Lang.T("LauncherText.NoStatus", "RETUBED could not read its own folder."); } } // its text
    public static string BringSaves { get { return Lang.T("LauncherText.BringSaves", "Bring my saves over"); } }                  // checkbox on the setup pages
    public static string UpdatesAuto { get { return Lang.T("LauncherText.UpdatesAuto", "Check for updates automatically"); } }     // checkbox on the setup pages and in Options
    public static string CheckDlc { get { return Lang.T("LauncherText.CheckDlc", "Check for pre-order DLC"); } }                // checkbox on the setup pages
    public static string ImportDlc { get { return Lang.T("LauncherText.ImportDlc", "Import pre-order DLC"); } }                  // checkbox on the Venture page
    public static string BrowseDlc { get { return Lang.T("LauncherText.BrowseDlc", "Browse for the pre-order DLC file..."); } }  // link under the checkboxes
    public static string DlcIncluded { get { return Lang.T("LauncherText.DlcIncluded", "Pre-order DLC included. Choose another file..."); } }  // the same link once the file is here
    public static string PathTitle { get { return Lang.T("LauncherText.PathTitle", "Move RETUBED to a shorter folder"); } }      // message headline: the folder's path is too long for the build
    public static string PathText { get { return Lang.T("LauncherText.PathText", "This folder's path is {0} characters long. The build needs {1} or fewer.\n1. Close RETUBED.\n2. Move this folder somewhere short, like C:\\RETUBED.\n3. Start RETUBED.exe there.\nZip programs often put the folder inside a second folder with the same name. Move the inner one."); } }  // its text; {0}: the length, {1}: the most
    public static string OpenFolder { get { return Lang.T("LauncherText.OpenFolder", "Open this folder"); } }                     // its button
    public static string LowSpace { get { return Lang.T("LauncherText.LowSpace", "Only {0} GB free on this drive. About {1} GB are needed."); } }  // added to the setup pages' text; {0}, {1}: GB
    public static string FromQuest { get { return Lang.T("LauncherText.FromQuest", "From my Quest"); } }                         // button
    public static string FromVenture { get { return Lang.T("LauncherText.FromVenture", "From Venture"); } }                        // button
    public static string FromPc { get { return Lang.T("LauncherText.FromPc", "From this PC..."); } }                          // button
    public static string ComingFromVenture { get { return Lang.T("LauncherText.ComingFromVenture", "Coming from Venture?"); } }          // button on the first page
    public static string Continue { get { return Lang.T("LauncherText.Continue", "Continue"); } }                               // button: the build goes on
    public static string AgainTitle { get { return Lang.T("LauncherText.AgainTitle", "Set up again"); } }                         // headline (Options, Restart setup)
    public static string AgainText { get { return Lang.T("LauncherText.AgainText", "The game will be built again."); } }         // its text
    public static string ContinueTitle { get { return Lang.T("LauncherText.ContinueTitle", "Continue the setup"); } }                // headline: the game files are here, the build stopped earlier
    public static string ContinueText { get { return Lang.T("LauncherText.ContinueText", "The build picks up where it stopped."); } }  // its text
    public static string WhereTitle { get { return Lang.T("LauncherText.WhereTitle", "Where is your copy of the game?"); } }      // headline of the first page

    // ---- after an update of RETUBED
    public static string UpdatedTitle { get { return Lang.T("LauncherText.UpdatedTitle", "RETUBED was updated"); } }                // headline
    public static string UpdatedRebuild { get { return Lang.T("LauncherText.UpdatedRebuild", "Version {0} rebuilds the game from the files already on this PC. No headset needed. It is quicker than the first build. Your saves and settings stay."); } }  // its text; {0}: the version
    public static string UpdatedOtherBuild { get { return Lang.T("LauncherText.UpdatedOtherBuild", "Version {0} is for game build {1}. Update the game on your Quest or in Venture, then get the new game files. Until then, you can play the game as it is."); } }  // its text when the game build changed; {0}: version, {1}: build
    public static string BuildNow { get { return Lang.T("LauncherText.BuildNow", "Build now"); } }                              // button
    public static string PlayAsIs { get { return Lang.T("LauncherText.PlayAsIs", "Play as it is"); } }                          // button

    // ---- ready to play
    public static string ReadyTitle { get { return Lang.T("LauncherText.ReadyTitle", "Ready to play"); } }                        // headline
    public static string ReadyText { get { return Lang.T("LauncherText.ReadyText", "Start Quest Link, Air Link, Virtual Desktop, or SteamVR. Then put on your headset and press Play."); } }  // its text
    public static string MetaMainInstructions { get { return Lang.T("LauncherText.MetaMainInstructions", "Connect the Meta account that owns H3VR2 before playing. RETUBED uses it for daily runs and score submission, then checks ownership once before the first launch."); } }
    public static string MetaAccount { get { return Lang.T("LauncherText.MetaAccount", "Meta account"); } }
    public static string MetaNotSignedIn { get { return Lang.T("LauncherText.MetaNotSignedIn", "No Meta account is signed in. Sign in with the account that owns H3VR2."); } }
    public static string MetaSignedIn { get { return Lang.T("LauncherText.MetaSignedIn", "Signed in as {0}. RETUBED checks ownership once before the first launch."); } }
    public static string MetaSignedInNoName { get { return Lang.T("LauncherText.MetaSignedInNoName", "A Meta account is signed in. RETUBED checks ownership once before the first launch."); } }
    public static string MetaSignIn { get { return Lang.T("LauncherText.MetaSignIn", "Sign in with Meta"); } }
    public static string MetaSignOut { get { return Lang.T("LauncherText.MetaSignOut", "Sign out"); } }
    public static string MetaDisconnect { get { return Lang.T("LauncherText.MetaDisconnect", "Disconnect Meta account"); } }
    public static string MetaOpenBrowser { get { return Lang.T("LauncherText.MetaOpenBrowser", "Complete the Meta sign-in in your browser. RETUBED will continue automatically."); } }
    public static string MetaCallback { get { return Lang.T("LauncherText.MetaCallback", "Paste Meta's returned address:"); } }
    public static string MetaPaste { get { return Lang.T("LauncherText.MetaPaste", "Paste"); } }
    public static string MetaCopy { get { return Lang.T("LauncherText.MetaCopy", "Copy"); } }
    public static string MetaOwnership { get { return Lang.T("LauncherText.MetaOwnership", "Checking H3VR2 ownership..."); } }
    public static string MetaOwnershipFailed { get { return Lang.T("LauncherText.MetaOwnershipFailed", "RETUBED could not verify that this Meta account owns H3VR2."); } }
    public static string EnableOnline { get { return Lang.T("LauncherText.EnableOnline", "Enable online communications"); } }
    public static string OnlineEnabledWarning { get { return Lang.T("LauncherText.OnlineEnabledWarning", "Online communications carry risks. Use them at your own discretion."); } }
    public static string NoRuntime { get { return Lang.T("LauncherText.NoRuntime", "No VR software found. Install and start Quest Link, Virtual Desktop, or SteamVR, then press Play."); } }  // its text when no OpenXR runtime is set up
    public static string Play { get { return Lang.T("LauncherText.Play", "Play"); } }                                       // button
    public static string PlayDebug { get { return Lang.T("LauncherText.PlayDebug", "Play (Debug)"); } }                          // the same button while Shift is held
    public static string UpdateTo { get { return Lang.T("LauncherText.UpdateTo", "Update to {0}"); } }                          // button; {0}: the version
    public static string CheckUpdates { get { return Lang.T("LauncherText.CheckUpdates", "Check for updates"); } }                  // button
    public static string AvailableTitle { get { return Lang.T("LauncherText.AvailableTitle", "RETUBED {0} is available"); } }         // headline of the page that offers it before the game is set up or rebuilt; {0}: its version
    public static string Available { get { return Lang.T("LauncherText.Available", "RETUBED {0} is available."); } }             // the page's text when a newer release was found; {0}: its version (its notes follow, a line each)
    public static string NeedsQuest { get { return Lang.T("LauncherText.NeedsQuest", "It is for a newer game version. You will need your Quest with the game updated."); } }  // added to it
    public static string LastToday { get { return Lang.T("LauncherText.LastToday", "today"); } }                                 // {0} of LastChecked
    public static string LastYesterday { get { return Lang.T("LauncherText.LastYesterday", "yesterday"); } }                         // {0} of LastChecked
    public static string LastChecked { get { return Lang.T("LauncherText.LastChecked", "Last checked for updates {0} at {1}."); } }  // under the ready text; {0}: today, yesterday, or a date, {1}: the time
    public static string NeverChecked { get { return Lang.T("LauncherText.NeverChecked", "Never checked for updates."); } }         // the same, before the first look
    public static string AutoOff { get { return Lang.T("LauncherText.AutoOff", "Automatic checks are off."); } }               // added to the two above

    // ---- copying from the Quest
    public static string CopyTitle { get { return Lang.T("LauncherText.CopyTitle", "Copying the game from your Quest"); } }      // progress page headline
    public static string CopyText { get { return Lang.T("LauncherText.CopyText", "Keep the Quest connected and awake. About 3 GB. A minute or two over USB 3, longer over USB 2."); } }  // its text
    public static string NotCopiedTitle { get { return Lang.T("LauncherText.NotCopiedTitle", "The game files were not copied"); } }   // message headline
    public static string NoHeadsetTitle { get { return Lang.T("LauncherText.NoHeadsetTitle", "No headset found"); } }                 // message headline
    public static string NoHeadsetText { get { return Lang.T("LauncherText.NoHeadsetText", "Connect your Quest with a USB cable, turn it on, and put it on. When it asks \"Allow USB debugging?\", choose Allow.\nDeveloper mode must be on. In the Meta Horizon app on your phone, go to Devices, your headset, Headset settings, Developer mode."); } }  // its text
    public static string OtherVersionTitle { get { return Lang.T("LauncherText.OtherVersionTitle", "The game on your Quest is another version"); } }  // message headline
    public static string NoPackTitle { get { return Lang.T("LauncherText.NoPackTitle", "Pre-order DLC not found"); } }             // message headline: the Quest copy had no pre-order DLC
    public static string NoPackText { get { return Lang.T("LauncherText.NoPackText", "Install it in the game first. It is on the panel left of the mirror in the Hub. Then try again."); } }  // its text
    public static string ContinueWithout { get { return Lang.T("LauncherText.ContinueWithout", "Continue without it"); } }             // its button
    public static string Browse { get { return Lang.T("LauncherText.Browse", "Browse..."); } }                                // its button

    // ---- Venture
    public static string LookingVenture { get { return Lang.T("LauncherText.LookingVenture", "Looking at Venture"); } }               // the page while it looks
    public static string LookAgain { get { return Lang.T("LauncherText.LookAgain", "Look again"); } }                            // button
    public static string VentureFailedTitle { get { return Lang.T("LauncherText.VentureFailedTitle", "Could not read Venture"); } }       // message headline
    public static string NoVentureTitle { get { return Lang.T("LauncherText.NoVentureTitle", "Coming from Venture?"); } }             // message headline: Venture is not on this PC
    public static string NoVentureText { get { return Lang.T("LauncherText.NoVentureText", "Venture is not on this PC.\n1. Install Venture and sign in with your Meta account.\n2. Install Hot Dogs, Horseshoes & Hand Grenades 2 in it. Start it once to have a save to bring.\n3. Press Look again."); } }  // its text
    public static string NoGameTitle { get { return Lang.T("LauncherText.NoGameTitle", "The game is not in Venture yet"); } }      // message headline
    public static string NoGameText { get { return Lang.T("LauncherText.NoGameText", "Venture is on this PC, but the game is not.\n1. Install Hot Dogs, Horseshoes & Hand Grenades 2 in Venture and let it finish downloading.\n2. Press Look again.\nIf Venture keeps its games in another folder, press From this PC... and choose it."); } }  // its text
    public static string VentureTitle { get { return Lang.T("LauncherText.VentureTitle", "Coming from Venture"); } }                // headline: what was found
    public static string GameFound { get { return Lang.T("LauncherText.GameFound", "Game files found."); } }                     // its lines
    public static string SavesFoundOne { get { return Lang.T("LauncherText.SavesFoundOne", "1 Venture save found."); } }
    public static string SavesFound { get { return Lang.T("LauncherText.SavesFound", "{0} Venture saves found."); } }             // {0}: how many
    public static string NoSavesFound { get { return Lang.T("LauncherText.NoSavesFound", "No Venture saves found."); } }
    public static string DlcFound { get { return Lang.T("LauncherText.DlcFound", "Pre-order DLC found."); } }
    public static string DlcNotFound { get { return Lang.T("LauncherText.DlcNotFound", "Pre-order DLC not found."); } }
    public static string Start { get { return Lang.T("LauncherText.Start", "Start"); } }                                     // its button
    public static string LookingGame { get { return Lang.T("LauncherText.LookingGame", "Looking for the game in Venture"); } }     // the page while it looks
    public static string NoGameInVenture { get { return Lang.T("LauncherText.NoGameInVenture", "The game was not found in Venture"); } }  // message headline

    // ---- game files from this PC
    public static string PickFolder { get { return Lang.T("LauncherText.PickFolder", "Choose the folder with com.rustltd.h3vr2.apk and footlong.base.hdog."); } }  // the folder window's text
    public static string LookingFiles { get { return Lang.T("LauncherText.LookingFiles", "Looking at the files"); } }               // the page while it looks
    public static string FilesNotFound { get { return Lang.T("LauncherText.FilesNotFound", "The game files were not found"); } }     // message headline
    public static string OtherFolder { get { return Lang.T("LauncherText.OtherFolder", "Choose another folder..."); } }            // its button

    // ---- the build
    public static string BuildTitle { get { return Lang.T("LauncherText.BuildTitle", "Building the game"); } }                    // progress page headline
    public static string BuildAgainText { get { return Lang.T("LauncherText.BuildAgainText", "Only changed parts are rebuilt. Your saves and settings stay."); } }  // its text when the game was built before
    public static string BuildText { get { return Lang.T("LauncherText.BuildText", "This takes about {0} minutes. Keep this window open. If you close it, the build continues next time."); } }  // its text the first time; {0}: "10 to 30"
    public static string LowMemory { get { return Lang.T("LauncherText.LowMemory", "Warning: system memory is less than 16 GB. Build times may be extended."); } }  // in red under its text, on a PC with less than 16 GB (gui.py status "low_memory"; rl_build.py LOW_MEMORY_LINE says the same)
    public static string FilesProblem { get { return Lang.T("LauncherText.FilesProblem", "There is a problem with your game files"); } }  // message headline
    public static string BuildStopped { get { return Lang.T("LauncherText.BuildStopped", "The build stopped"); } }                  // message headline
    public static string Unsupported { get { return Lang.T("LauncherText.Unsupported", "This RETUBED does not support this game version, and there is no support for it. Update the game, or wait for a RETUBED release for your version."); } }  // its text after the checksum bypass
    public static string BuildRetry { get { return Lang.T("LauncherText.BuildRetry", "Try again to continue where it stopped. If it stops at the same place, report it on the project page with the log."); } }  // its text
    public static string OpenLog { get { return Lang.T("LauncherText.OpenLog", "Open the log"); } }                            // button
    public static string BusyTitle { get { return Lang.T("LauncherText.BusyTitle", "Setup in progress"); } }                     // message headline: another RETUBED builds or updates in this folder (gui.py "busy"), nothing was changed
    public static string Busy { get { return Lang.T("LauncherText.Busy", "RETUBED is already setting up the game in another window."); } }  // its text when gui.py gives none; also the update's when it cannot be put in place then (gui.py TEXT busy says the same)

    // ---- updating RETUBED
    public static string UpdateTitle { get { return Lang.T("LauncherText.UpdateTitle", "Updating RETUBED"); } }                    // progress page headline
    public static string UpdateText { get { return Lang.T("LauncherText.UpdateText", "The game is rebuilt afterwards. Your saves and settings stay."); } }  // its text
    public static string UpdateTextNoGame { get { return Lang.T("LauncherText.UpdateTextNoGame", "Setup continues afterwards."); } }    // its text before the game was ever set up here
    public static string NotPlacedTitle { get { return Lang.T("LauncherText.NotPlacedTitle", "The update could not be put in place"); } }  // message headline
    public static string NothingToUpdate { get { return Lang.T("LauncherText.NothingToUpdate", "Nothing to update"); } }               // message headline
    public static string Newest { get { return Lang.T("LauncherText.Newest", "This is the newest version."); } }              // its text when the release page says nothing
    public static string UpdateFailed { get { return Lang.T("LauncherText.UpdateFailed", "The update did not work"); } }            // message headline
    public static string OldLayout { get { return Lang.T("LauncherText.OldLayout", "This RETUBED folder uses an old layout. Unpack the new zip into a new folder."); } }  // update refused
    public static string StagedIncomplete { get { return Lang.T("LauncherText.StagedIncomplete", "The unpacked update is incomplete. Start the update again."); } }  // update refused
    public static string AppInUse { get { return Lang.T("LauncherText.AppInUse", "The folder {0} is in use and could not be removed. Close other RETUBED windows and try again."); } }  // update refused; {0}: the folder
    public static string NotPlaced { get { return Lang.T("LauncherText.NotPlaced", "The update could not be put in place. {0} Close other RETUBED windows and start RETUBED.exe again."); } }  // update refused; {0}: Windows' reason
    public static string Relaunch { get { return Lang.T("LauncherText.Relaunch", "RETUBED was updated. Start RETUBED.exe again. {0}"); } }  // message box; {0}: Windows' reason

    // ---- Options
    public static string OptionsTitle { get { return Lang.T("LauncherText.OptionsTitle", "Options"); } }                            // headline
    public static string ZipLogs { get { return Lang.T("LauncherText.ZipLogs", "Zip my logs..."); } }                          // button
    public static string CheckNow { get { return Lang.T("LauncherText.CheckNow", "Check for updates now"); } }                  // link
    public static string RestartSetup { get { return Lang.T("LauncherText.RestartSetup", "Restart setup"); } }                      // link
    public static string OpenLogs { get { return Lang.T("LauncherText.OpenLogs", "Open log folder"); } }                        // link
    public static string LookForDlc { get { return Lang.T("LauncherText.LookForDlc", "Look for the pre-order DLC"); } }           // link
    public static string LookingDlc { get { return Lang.T("LauncherText.LookingDlc", "Looking for the pre-order DLC"); } }        // progress page headline
    public static string LookingDlcText { get { return Lang.T("LauncherText.LookingDlcText", "Checking Venture on this PC and your Quest, if it is connected."); } }  // its text
    public static string DlcDialog { get { return Lang.T("LauncherText.DlcDialog", "Choose footlong.preorder_meta.hdog"); } }    // the file window's title
    public static string DlcFilter { get { return Lang.T("LauncherText.DlcFilter", "Pre-order DLC (footlong.preorder_meta.hdog)|footlong.preorder_meta.hdog"); } }  // its file type: "label|file name"
    public static string LookingFile { get { return Lang.T("LauncherText.LookingFile", "Looking at the file"); } }                 // the page while it looks
    public static string DidNotWork { get { return Lang.T("LauncherText.DidNotWork", "That did not work"); } }                    // message headline
    public static string DlcFoundTitle { get { return Lang.T("LauncherText.DlcFoundTitle", "Pre-order DLC found"); } }               // message headline
    public static string DlcFoundText { get { return Lang.T("LauncherText.DlcFoundText", "Adding it takes a few minutes. Your saves and settings stay."); } }  // its text
    public static string AddNow { get { return Lang.T("LauncherText.AddNow", "Add it now"); } }                               // its button
    public static string Later { get { return Lang.T("LauncherText.Later", "Later"); } }                                     // its button
    public static string DlcInGame { get { return Lang.T("LauncherText.DlcInGame", "Pre-order DLC already added"); } }           // message headline (no text)
    public static string NoDlcTitle { get { return Lang.T("LauncherText.NoDlcTitle", "Pre-order DLC not found"); } }              // message headline
    public static string NoDlcText { get { return Lang.T("LauncherText.NoDlcText", "If you own it, install it on your Quest or in Venture, connect the Quest, and look again. Or browse for footlong.preorder_meta.hdog."); } }  // its text, after what was looked at

    // ---- Steam (gui.py steam): RETUBED as a non-Steam game, started with --play
    public static string SteamAdd { get { return Lang.T("LauncherText.SteamAdd", "Add to Steam"); } }                           // button on the page after a build, and link in Options
    public static string SteamSkip { get { return Lang.T("LauncherText.SteamSkip", "Not now"); } }                               // button beside it
    public static string SteamAdded { get { return Lang.T("LauncherText.SteamAdded", "Added to Steam"); } }                       // message headline (no text); Options: in place of the link
    public static string SteamNotFound { get { return Lang.T("LauncherText.SteamNotFound", "Steam not found"); } }                   // Options: in place of the link
    public static string SteamRunning { get { return Lang.T("LauncherText.SteamRunning", "Steam has to restart for this"); } }      // the page's text, or a message headline, while Steam runs
    public static string SteamRestart { get { return Lang.T("LauncherText.SteamRestart", "Restart Steam and add"); } }              // its button
    public static string SteamAdding { get { return Lang.T("LauncherText.SteamAdding", "Adding to Steam"); } }                     // progress page headline

    // ---- another build of the game (the checksum bypass)
    public static string Anyway { get { return Lang.T("LauncherText.Anyway", "I DON'T CARE, DO IT ANYWAY!"); } }              // link under a wrong-build message
    public static string AnywayText { get { return Lang.T("LauncherText.AnywayText", "Doing this will bypass the checksum verification and attempt patching an unsupported build. I will not provide support for patching unsupported builds. You will be on your own. Are you sure?"); } }  // its window
    public static string AnywayHint { get { return Lang.T("LauncherText.AnywayHint", "Type this exactly: \"{0}\""); } }           // under the box; {0}: the sentence
    public static string AnywayScared { get { return Lang.T("LauncherText.AnywayScared", "Please take me back, I'm scared"); } }    // button
    public static string AnywayConfirm { get { return Lang.T("LauncherText.AnywayConfirm", "Confirm"); } }                           // button
    public static string AnywayError { get { return Lang.T("LauncherText.AnywayError", "error: {0}"); } }                          // under the box after a wrong sentence; {0}: what is wrong
    public static string ErrCaps { get { return Lang.T("LauncherText.ErrCaps", "capitalization"); } }                          // {0} of AnywayError
    public static string ErrMarks { get { return Lang.T("LauncherText.ErrMarks", "punctuation"); } }
    public static string ErrSpelling { get { return Lang.T("LauncherText.ErrSpelling", "spelling"); } }

    // ---- the logs zip
    public static string SaveLogsAs { get { return Lang.T("LauncherText.SaveLogsAs", "Save your RETUBED logs as"); } }            // the save window's title
    public static string ZipFilter { get { return Lang.T("LauncherText.ZipFilter", "Zip file (*.zip)|*.zip"); } }                // its file type
    public static string Zipping { get { return Lang.T("LauncherText.Zipping", "Zipping your logs"); } }                       // the page while it zips
    public static string NotZipped { get { return Lang.T("LauncherText.NotZipped", "The logs were not zipped"); } }              // message headline
    public static string ZippedTitle { get { return Lang.T("LauncherText.ZippedTitle", "Your logs are zipped"); } }                // message headline
    public static string ZipFile { get { return Lang.T("LauncherText.ZipFile", "{0}, {1} MB"); } }                             // its first line; {0}: the zip, {1}: its size
    public static string NoSessions { get { return Lang.T("LauncherText.NoSessions", "No play sessions yet."); } }                // its text
    public static string SessionsOne { get { return Lang.T("LauncherText.SessionsOne", "Logs of your last play session, the latest setup, and your VR app."); } }
    public static string Sessions { get { return Lang.T("LauncherText.Sessions", "Logs of your last {0} play sessions, the latest setup, and your VR app."); } }  // {0}: how many
    public static string Trimmed { get { return Lang.T("LauncherText.Trimmed", "A debug log was too large, so only its start, its end, and its important lines are in the zip."); } }
    public static string Dropped { get { return Lang.T("LauncherText.Dropped", "Only the newest {0} of {1} sessions fit under {2} MB. The older {3} were left out."); } }  // {0} kept, {1} found, {2} the limit, {3} left out
    public static string ShowInFolder { get { return Lang.T("LauncherText.ShowInFolder", "Show in folder"); } }                     // button

    // ---- looking for a newer RETUBED
    public static string LookingNewer { get { return Lang.T("LauncherText.LookingNewer", "Looking for a newer version"); } }        // the page while it looks
    public static string NoReleasePage { get { return Lang.T("LauncherText.NoReleasePage", "The release page could not be read"); } }  // message headline
    public static string NoNewer { get { return Lang.T("LauncherText.NoNewer", "No newer version"); } }                        // message headline

    // ---- the game
    public static string RunningTitle { get { return Lang.T("LauncherText.RunningTitle", "The game is running"); } }                // headline while the game runs
    public static string RunningText { get { return Lang.T("LauncherText.RunningText", "This window comes back when you close the game."); } }  // its text
    public static string StartingAgain { get { return Lang.T("LauncherText.StartingAgain", "Starting again (try {0} of {1})."); } }  // under it: the PC VR app refused the start, rl_play.py starts the game again; {0} this try, {1} the most
    public static string DebugTitle { get { return Lang.T("LauncherText.DebugTitle", "Debug session running"); } }                // the same for Play (Debug)
    public static string DebugText { get { return Lang.T("LauncherText.DebugText", "A detailed log is being written. Play until the problem happens. This window comes back when you close the game."); } }  // its text
    public static string NotStarted { get { return Lang.T("LauncherText.NotStarted", "The game could not be started"); } }        // message headline: the program could not be run
    public static string DidNotStart { get { return Lang.T("LauncherText.DidNotStart", "The game did not start"); } }              // message headline: it ended within a minute, with an error
    public static string Stopped { get { return Lang.T("LauncherText.Stopped", "The game stopped"); } }                        // message headline: it ended later, with an error
    public static string DebugDoneTitle { get { return Lang.T("LauncherText.DebugDoneTitle", "Debug session finished"); } }           // headline
    public static string Ended { get { return Lang.T("LauncherText.Ended", "The game ended."); } }                           // its text
    public static string EndedCode { get { return Lang.T("LauncherText.EndedCode", "The game ended with code {0}."); } }         // the same with an error; {0}: the code
    public static string DebugWhere { get { return Lang.T("LauncherText.DebugWhere", "Debug logs are in {0}."); } }               // its text; {0}: the folder
    public static string DebugSend { get { return Lang.T("LauncherText.DebugSend", "Press Zip my logs... and attach the zip to your report."); } }
    public static string DebugPrivacy { get { return Lang.T("LauncherText.DebugPrivacy", "Debug logs include your PC's hardware, Windows version, your Windows user name in folder paths, and recent driver and crash events."); } }
    public static string OpenLogFolder { get { return Lang.T("LauncherText.OpenLogFolder", "Open the log folder"); } }               // button

    // ---- errors of the window itself
    public static string Incomplete { get { return Lang.T("LauncherText.Incomplete", "This RETUBED folder is incomplete"); } }    // message headline
    public static string Missing { get { return Lang.T("LauncherText.Missing", "{0} is missing. Unpack the RETUBED zip again."); } }  // its text; {0}: the file
    public static string IncompleteBox { get { return Lang.T("LauncherText.IncompleteBox", "This RETUBED folder is incomplete. {0} is missing. Unpack the RETUBED zip again."); } }  // message box; {0}: the file
    public static string NoPython { get { return Lang.T("LauncherText.NoPython", "RETUBED's Python could not start. {0}"); } }  // message text; {0}: Windows' reason
    public static string CannotOpen { get { return Lang.T("LauncherText.CannotOpen", "Could not open {0}. {1}"); } }              // message box; {0}: what, {1}: Windows' reason
    public static string NoWindow { get { return Lang.T("LauncherText.NoWindow", "Could not open the window. {0}"); } }         // message box; {0}: Windows' reason
    public static string NotSetUp { get { return Lang.T("LauncherText.NotSetUp", "The game is not set up yet. Start RETUBED.exe without options first."); } }  // message box
    public static string AlreadyOpen { get { return Lang.T("LauncherText.AlreadyOpen", "RETUBED is already open."); } }            // message box
    public static string StopBuild { get { return Lang.T("LauncherText.StopBuild", "Stop the build? It continues next time."); } }  // question when the window is closed during a build
    public static string StopCopy { get { return Lang.T("LauncherText.StopCopy", "Stop copying? It starts over next time."); } }   // the same while copying
    public static string StopUpdate { get { return Lang.T("LauncherText.StopUpdate", "Stop the update?"); } }                     // the same while updating
    public static string Sentence { get { return Lang.T("LauncherText.Sentence", "Yes, I'm sure, and I accept liability."); } }   // the sentence typed to bypass the build check (AnywayDialog)
    // ---- the language of the window (Options -> Language, Lang.cs)
    public static string Language { get { return Lang.T("LauncherText.Language", "Language:"); } }                                 // Options, right column: the label left of the language list
}

internal sealed class Act
{
    public string Key, Text;
    public Action Do;
    public bool Primary;
    public Act(string key, string text, Action act, bool primary = false) { Key = key; Text = text; Do = act; Primary = primary; }
}

// a thin progress line: a value from 0 to 1, or (below 0) a block that moves while something of unknown length runs
internal sealed class Bar : Control
{
    public float Value = -1;
    public int Phase;
    public Color Track, Fill;

    public Bar() { SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer, true); }

    protected override void OnPaint(PaintEventArgs e)
    {
        using (var b = new SolidBrush(Track)) e.Graphics.FillRectangle(b, ClientRectangle);
        using (var b = new SolidBrush(Fill))
        {
            if (Value >= 0) e.Graphics.FillRectangle(b, 0, 0, (int)(Width * Math.Min(1f, Value)), Height);
            else
            {
                int w = Width / 5, x = Phase % (Width + w) - w;
                e.Graphics.FillRectangle(b, x, 0, w, Height);
            }
        }
    }
}

internal sealed class Launcher : Form
{
    // plain dark gray; the one button that matters on a page is light
    static readonly Color Bg = Color.FromArgb(43, 43, 43), Panel_ = Color.FromArgb(60, 60, 60), Edge = Color.FromArgb(98, 98, 98);
    static readonly Color Ink = Color.FromArgb(236, 236, 236), Soft = Color.FromArgb(206, 206, 206), Dim = Color.FromArgb(150, 150, 150);
    static readonly Color Accent = Color.FromArgb(228, 228, 228), AccentOver = Color.White, OnAccent = Color.FromArgb(30, 30, 30);
    const int W = 560, H = 392, LogH = 190, Left_ = 32, Wide = W - 2 * Left_;

    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int value, int size);
    [DllImport("user32.dll")] static extern bool FlashWindow(IntPtr hwnd, bool invert);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr hwnd, int cmd);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr CreateJobObject(IntPtr attributes, string name);
    [DllImport("kernel32.dll")] static extern bool SetInformationJobObject(IntPtr job, int infoClass, IntPtr info, uint length);
    [DllImport("kernel32.dll")] static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
    [DllImport("kernel32.dll")] static extern bool TerminateJobObject(IntPtr job, uint exitCode);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);

    [StructLayout(LayoutKind.Sequential)]
    struct BasicLimits
    {
        public long PerProcessUserTimeLimit, PerJobUserTimeLimit;
        public uint LimitFlags;
        public UIntPtr MinimumWorkingSetSize, MaximumWorkingSetSize;
        public uint ActiveProcessLimit;
        public UIntPtr Affinity;
        public uint PriorityClass, SchedulingClass;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct ExtendedLimits
    {
        public BasicLimits Basic;
        public ulong Io1, Io2, Io3, Io4, Io5, Io6;
        public UIntPtr ProcessMemoryLimit, JobMemoryLimit, PeakProcessMemoryUsed, PeakJobMemoryUsed;
    }

    readonly string here, app, data, python, script, shots;
    readonly Queue<string> auto = new Queue<string>();
    string mode, zip;                 // what the command line asked for: "", "setup", "update", "addon" (zip: the file)
    IDictionary st;                   // gui.py status
    readonly float scale;
    readonly Label title, sub, head, body, stat, warn;     // warn: a red line under a progress page's text (Work)
    readonly Bar bar;
    readonly CheckBox chkSaves, chkAsk, chkOpt, chkDlc, chkKeep, chkOnline;    // chkKeep: "Keep settings", asked before Uninstall
    CheckBox chkModsAuto;             // Options: "Update mods automatically", under Mods...
    Label lblLang, lblOnlineWarning;  // Options: "Language", left of the language list; ready-page online warning
    ComboBox cmbLang;                 // Options: the language of the window (Lang.Available: English, then each file in launcher/lang)
    bool modsAutoDone;                // the automatic mod updates ran once since the window opened
    bool offerShown;                  // the newer RETUBED had its own page before the setup or rebuild page (once a window, and after each check by hand)
    readonly ToolTip tip = new ToolTip { InitialDelay = 300, AutoPopDelay = 30000 };
    // the Mods page follows the background look for mod updates (modupdate.py): updates.json changes, or the marker
    // updates.running goes away, and the list is read again, the selection kept
    readonly System.Windows.Forms.Timer modsTick = new System.Windows.Forms.Timer { Interval = 1000 };
    string modsStamp = "";            // what UpdatesStamp() said when the list on the page was read
    DateTime updatesWait = DateTime.MinValue;     // tests: the step "updates" waits from then, a minute at most
    readonly Button[] buttons = new Button[4];
    readonly LinkLabel lnkSaves, lnkOptions, lnkDetails;
    readonly LinkLabel lnkMeta;
    readonly LinkLabel[] optLinks = new LinkLabel[4];
    LinkLabel lnkBrowse;              // "Browse this PC...": the pre-order pack file, chosen by hand
    LinkLabel lnkAnyway;              // "I DON'T CARE, DO IT ANYWAY!": build from another build of the game
    readonly ModsView modsView;       // the Mods page (ModsView.cs)
    readonly SettingsView settingsView;   // a BepInEx plugin's settings, in place of the Mods page (ModsView.cs)
    readonly BrowseView browseView;   // the mod list (Mod browser on the Mods page), in place of the Mods page (ModsView.cs)
    LinkLabel lnkModsPage;            // the main page: "Mods", beside Saves and Options
    LinkLabel lnkModsOpt;             // Options: "Manage mods...", to the Mods page
    LinkLabel lnkSteam;               // Options: "Add to Steam", or what is so instead (added, not found)
    bool justBuilt;                   // a build has just finished: the page after it offers Add to Steam (once)
    Action modsAfter;                 // what to do once the Mods page has its list (install the files dropped on the main page)
    bool anyBuild;                    // the player typed the sentence: the build check is bypassed from now on
    Action afterAnyway;               // what to try again once it is
    string anyFiles = "";             // " --apk X --content Y": the refused files, for that build
    readonly TextBox log;
    readonly Panel main;              // every page but Saves
    readonly SavesView saves;
    readonly System.Windows.Forms.Timer tick = new System.Windows.Forms.Timer { Interval = 100 };
    readonly List<Act> acts = new List<Act>();
    readonly List<string> notes = new List<string>();
    string page = "", statText = "", askArg = "", dlcArg = "";
    Action afterAddon;                // where a pack file chosen on a setup page leads back to (null: the first page)
    Process task;
    IntPtr job = IntPtr.Zero;
    bool stopping, playing, details, settingOpt, settingOnline, wantSaves, progressShot, canOptions;
    Action afterMetaPlay;
    readonly bool automated;      // a test presses the buttons: never wait for a person
    DateTime started;
    int shotCount;
    public int ExitCode;
    public bool Restart;              // an update was put in place: the new RETUBED.exe is to be started
    public bool PlayAfter;            // RETUBED.exe --play: Play pressed on the update or rebuild page, the game starts with its options
    readonly bool playMode;           // RETUBED.exe --play opened the window (gui.py playcheck): its pages play the way --play does
    public string StepsLeft { get { return string.Join(";", auto.ToArray()); } }       // tests: for the new RETUBED.exe
    // Play (Debug): Play with Shift held (see ShiftLabel, PlayChosen)
    public static bool TestShift;     // tests: Shift counts as held (--test-shift, the steps shift / unshift)
    bool debugPlay;                   // the start that is running (or about to) is a debug start
    readonly System.Windows.Forms.Timer shiftTick = new System.Windows.Forms.Timer { Interval = 100 };
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);

    public Launcher(string here, string app, string data, string mode, string zip, string autoSteps, string shots,
                    string savesDest, string savesAdb)
    {
        this.here = here; this.app = app; this.data = data; this.mode = mode; this.zip = zip; this.shots = shots;
        playMode = mode == "play";
        python = Path.Combine(app, "python", "python.exe");
        script = Path.Combine(app, "converter", "recomp", "release", "gui.py");
        if (!string.IsNullOrEmpty(autoSteps))
            foreach (string s in autoSteps.Split(';')) if (s.Trim().Length > 0) auto.Enqueue(s.Trim());
        automated = auto.Count > 0;

        Text = LauncherText.Title;
        BackColor = Bg;
        ForeColor = Ink;
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (Exception) { ShowIcon = false; }   // the exe's own icon
        StartPosition = FormStartPosition.CenterScreen;
        AutoScaleMode = AutoScaleMode.None;
        using (Graphics g = CreateGraphics()) scale = g.DpiX / 96f;
        ClientSize = new Size(S(W), S(H));
        main = new Panel { BackColor = Bg, Bounds = new Rectangle(0, 0, S(W), S(H + LogH)) };
        Controls.Add(main);
        saves = new SavesView(python, Path.Combine(app, "converter", "recomp", "headset.py"), savesDest, savesAdb,
                              Path.Combine(data, "saves_import")) { Visible = false };
        saves.Back = LeaveSaves;
        saves.Changed = () => { if (page == "saves") { Shot("saves"); if (auto.Count > 0) AutoStep(); } };
        saves.MidDrag = () => Shot("saves_drag");
        saves.MidHold = () => Shot("saves_hold");
        Controls.Add(saves);
        modsView = new ModsView(scale) { Visible = false, Bounds = new Rectangle(0, 0, S(W), S(H)) };
        modsView.Toggle = ModsToggle;
        modsView.Switch = ModsSwitch;
        modsView.InstallFiles = BrowseMods;
        modsView.Uninstall = AskUninstall;
        modsView.OpenFolder = OpenMods;
        modsView.Back = LeaveMods;
        modsView.MoveMod = ModsMove;
        modsView.Option = ModsOption;
        modsView.Selected = () => { if (page == "mods" && automated) Shot("mods_select"); };
        modsView.ConsoleWindow = ModsConsole;
        modsView.Settings = ModsSettings;
        modsView.UpdateMod = id => ModsUpdate(id);
        modsView.UpdateEvery = () => ModsUpdate(null);
        modsView.UndoUpdate = ModsUndo;
        modsView.NotesShown = shown => { if (page == "mods" && automated) Shot(shown ? "mods_notes" : "mods_notes_closed"); };
        Controls.Add(modsView);
        modsTick.Tick += (s, e) => ModsTick();
        modsTick.Start();
        settingsView = new SettingsView(scale) { Visible = false, Bounds = new Rectangle(0, 0, S(W), S(ModsView.H)) };
        settingsView.SaveChanges = SettingsSave;
        settingsView.Cancel = SettingsCancel;
        Controls.Add(settingsView);
        browseView = new BrowseView(scale) { Visible = false, Bounds = new Rectangle(0, 0, S(W), S(ModsView.H)) };
        browseView.InstallMod = BrowseInstall;
        browseView.RefreshList = BrowseOpen;
        browseView.Back = LeaveBrowse;
        browseView.OpenHome = url => { if (BrowseView.SafeHome(url)) Open(url); };
        browseView.Selected = () => { if (page == "modbrowse" && automated) Shot("modbrowse_select"); };
        Controls.Add(browseView);
        modsView.BrowseList = BrowseOpen;
        KeyPreview = true;
        KeyDown += (s, e) => { if (page == "saves") saves.Key(e.KeyCode); };

        title = Text_(LauncherText.Title, "Segoe UI Semibold", 20f, Ink, Left_, 20, Wide, 42);
        sub = Text_("", "Segoe UI", 9f, Dim, Left_ + 2, 62, Wide, 20);
        head = Text_("", "Segoe UI Semibold", 15f, Ink, Left_, 104, Wide, 34);
        body = Text_("", "Segoe UI", 10f, Soft, Left_ + 1, 142, Wide, 88);
        bar = new Bar { Track = Panel_, Fill = Color.FromArgb(214, 214, 214), Bounds = new Rectangle(S(Left_), S(238), S(Wide), S(6)), Visible = false };
        main.Controls.Add(bar);
        stat = Text_("", "Segoe UI", 9f, Dim, Left_ + 1, 250, Wide, 20);
        stat.AutoEllipsis = true;
        warn = Text_("", "Segoe UI", 9f, Color.FromArgb(235, 100, 100), Left_ + 1, 210, Wide, 20);
        warn.AutoEllipsis = true;
        warn.Visible = false;
        chkSaves = Check(LauncherText.BringSaves, 212);
        chkAsk = Check(LauncherText.UpdatesAuto, 238);
        chkDlc = Check(LauncherText.CheckDlc, 238);
        chkOpt = Check(LauncherText.UpdatesAuto, 150);
        chkKeep = Check(ModsText.KeepSettings, 142);
        chkOpt.CheckedChanged += (s, e) => { if (!settingOpt) SetUpdates(chkOpt.Checked); };
        chkModsAuto = Check(ModsText.AutoUpdate, 184);
        chkModsAuto.Font = new Font("Segoe UI", 9.5f);
        chkModsAuto.CheckedChanged += (s, e) => { if (!settingOpt) SetModsAuto(chkModsAuto.Checked); };
        chkOnline = Check(LauncherText.EnableOnline, 298);
        chkOnline.CheckedChanged += (s, e) => { if (!settingOnline) SetOnline(chkOnline.Checked); };
        lblOnlineWarning = Text_("", "Segoe UI", 8.5f, Color.FromArgb(235, 100, 100), Left_ + 2, 324, Wide, 20);
        lblOnlineWarning.Visible = false;
        lblLang = new Label
        {
            Text = LauncherText.Language, Font = new Font("Segoe UI", 9.5f), ForeColor = Soft, BackColor = Bg, AutoSize = true,
            Visible = false, UseMnemonic = false,
        };
        main.Controls.Add(lblLang);
        cmbLang = new ComboBox
        {
            DropDownStyle = ComboBoxStyle.DropDownList, FlatStyle = FlatStyle.Flat, BackColor = Panel_, ForeColor = Ink,
            Font = new Font("Segoe UI", 9.5f), Width = S(140), Visible = false,
        };
        foreach (LangChoice lc in Lang.Available) cmbLang.Items.Add(lc.Name);
        cmbLang.SelectedIndexChanged += (s, e) =>
        {
            int i = cmbLang.SelectedIndex;
            if (!settingOpt && i >= 0 && i < Lang.Available.Count) ChooseLanguage(Lang.Available[i].Code);
        };
        main.Controls.Add(cmbLang);
        for (int i = 0; i < buttons.Length; i++)
        {
            var b = new Button
            {
                FlatStyle = FlatStyle.Standard, Font = new Font("Segoe UI Semibold", 10f), AutoSize = false,
                TextAlign = ContentAlignment.MiddleCenter, Height = S(38), Top = S(290),
                Cursor = Cursors.Hand, UseVisualStyleBackColor = false, Visible = false, TabIndex = i,
            };
            int n = i;
            b.Click += (s, e) => { if (n < acts.Count && acts[n].Do != null) acts[n].Do(); };
            buttons[i] = b;
            main.Controls.Add(b);
        }
        string[] optText = { LauncherText.CheckNow, LauncherText.RestartSetup, LauncherText.OpenLogs, LauncherText.LookForDlc };
        Action[] optDo = { CheckNow, () => Welcome(true), OpenLogs, LookForAddons };
        for (int i = 0; i < optLinks.Length; i++)
        {
            optLinks[i] = Link(optText[i], Left_ + 1, 186 + 26 * i, optDo[i]);
            optLinks[i].LinkColor = Soft;
        }
        lnkSaves = Link(LauncherText.Saves, Left_ + 1, 352, () => { if (canOptions) Saves(); });
        lnkOptions = Link(LauncherText.Options, Left_ + 62, 352, () => { if (canOptions && task == null && !playing) Options(); });
        lnkModsPage = Link(ModsText.MainLink, Left_ + 135, 352, () => { if (canOptions) ModsPage(); });
        lnkDetails = Link(LauncherText.Details, Left_ + 135, 352, ToggleDetails);
        int gap = lnkOptions.Left - lnkSaves.Left - lnkSaves.PreferredWidth;           // the space between Saves and Options
        lnkModsPage.Left = lnkOptions.Left + lnkOptions.PreferredWidth + gap;
        lnkDetails.Left = lnkModsPage.Left + lnkModsPage.PreferredWidth + gap;
        lnkBrowse = Link(LauncherText.BrowseDlc, Left_ + 1, 290, BrowseAddon);
        lnkBrowse.LinkColor = Dim;
        lnkBrowse.AutoSize = true;
        lnkBrowse.Visible = false;
        lnkAnyway = Link(LauncherText.Anyway, Left_ + 1, 292, AskAnyway);
        lnkAnyway.LinkColor = Dim;
        lnkAnyway.Font = new Font("Segoe UI", 8f);
        lnkMeta = Link(LauncherText.MetaAccount, Left_ + 300, 186, MetaPage);
        lnkMeta.LinkColor = Soft;
        MakeMods();
        lnkSteam = Link(LauncherText.SteamAdd, Left_ + 300, 218, () => { if (task == null) SteamAdd(false, Options); });
        lnkSteam.LinkColor = Soft;
        log = new TextBox
        {
            Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, BorderStyle = BorderStyle.FixedSingle,
            BackColor = Color.FromArgb(34, 34, 34), ForeColor = Dim, Font = new Font("Consolas", 8.5f), WordWrap = false,
            Bounds = new Rectangle(S(Left_), S(H - 4), S(Wide), S(LogH - 16)), Visible = false, TabStop = false,
        };
        main.Controls.Add(log);

        tick.Tick += (s, e) => Tick();
        shiftTick.Tick += (s, e) => ShiftLabel();         // Shift, however the window got the focus (or none)
        shiftTick.Start();
        KeyDown += (s, e) => { if (e.KeyCode == Keys.ShiftKey) ShiftLabel(); };
        KeyUp += (s, e) => { if (e.KeyCode == Keys.ShiftKey) ShiftLabel(); if (page == "saves") saves.KeyUp_(e.KeyCode); };
        // files dropped anywhere on a page: every control of it takes them
        var drops = new List<Control> { this, main, modsView };
        foreach (Control c in main.Controls) drops.Add(c);
        foreach (Control c in modsView.Controls) { drops.Add(c); foreach (Control d in c.Controls) drops.Add(d); }
        foreach (Control c in drops)
        {
            c.AllowDrop = true;
            c.DragEnter += (s, e) => { if (e.Data.GetDataPresent(DataFormats.FileDrop) && CanDrop()) e.Effect = DragDropEffects.Copy; };
            c.DragDrop += (s, e) => Dropped(e.Data.GetData(DataFormats.FileDrop) as string[]);
        }
        FormClosing += Closing_;
        Shown += (s, e) => Start();
    }

    protected override bool ShowWithoutActivation { get { return automated; } }

    protected override void OnHandleCreated(EventArgs e)
    {
        base.OnHandleCreated(e);
        int on = 1;         // a dark title bar where Windows has one (10 from 2004, 11); elsewhere this does nothing
        try { if (DwmSetWindowAttribute(Handle, 20, ref on, 4) != 0) DwmSetWindowAttribute(Handle, 19, ref on, 4); }
        catch (Exception) { }
    }

    // ------------------------------------------------------------------------------------------------ small things
    int S(float v) { return (int)Math.Round(v * scale); }

    Label Text_(string text, string font, float size, Color color, int x, int y, int w, int h)
    {
        var l = new Label
        {
            Text = text, Font = new Font(font, size), ForeColor = color, BackColor = Bg, AutoSize = false,
            Bounds = new Rectangle(S(x), S(y), S(w), S(h)), UseMnemonic = false,
        };
        main.Controls.Add(l);
        return l;
    }

    CheckBox Check(string text, int y)
    {
        var c = new CheckBox
        {
            Text = text, Font = new Font("Segoe UI", 10f), ForeColor = Soft, BackColor = Bg, AutoSize = true,
            Location = new Point(S(Left_ + 2), S(y)), Visible = false, Cursor = Cursors.Hand, FlatStyle = FlatStyle.Flat,
        };
        c.FlatAppearance.BorderColor = Edge;
        c.FlatAppearance.CheckedBackColor = Panel_;
        c.FlatAppearance.MouseOverBackColor = Panel_;
        main.Controls.Add(c);
        return c;
    }

    LinkLabel Link(string text, int x, int y, Action act)
    {
        var l = new LinkLabel
        {
            Text = text, Font = new Font("Segoe UI", 9.5f), LinkColor = Dim, ActiveLinkColor = Ink, VisitedLinkColor = Dim,
            DisabledLinkColor = Color.FromArgb(95, 95, 95), LinkBehavior = LinkBehavior.HoverUnderline, BackColor = Bg,
            AutoSize = true, Location = new Point(S(x), S(y)), Visible = false, UseMnemonic = false,
        };
        l.LinkClicked += (s, e) => act();
        main.Controls.Add(l);
        return l;
    }

    static T Get<T>(IDictionary d, string key, T fallback)
    {
        if (d == null || !d.Contains(key) || d[key] == null) return fallback;
        try { return (T)Convert.ChangeType(d[key], typeof(T)); } catch (Exception) { return fallback; }
    }

    static IDictionary Sub(IDictionary d, string key)
    {
        return d != null && d.Contains(key) ? d[key] as IDictionary : null;
    }

    static List<string> Lines(IDictionary d, string key = "lines")
    {
        var list = new List<string>();
        var e = d != null && d.Contains(key) ? d[key] as IEnumerable : null;
        if (e != null && !(d[key] is string)) foreach (object o in e) if (o != null) list.Add(o.ToString());
        return list;
    }

    void Log(string line)
    {
        if (line == null) return;
        if (log.TextLength > 200000) log.Text = log.Text.Substring(100000);
        log.AppendText(line + "\r\n");
    }

    void Post(Action a)
    {
        try { BeginInvoke(a); } catch (InvalidOperationException) { }   // the window was closed meanwhile
    }

    // ------------------------------------------------------------------------------------------------ pages
    // one page: a headline, a few lines, up to three buttons. Everything else is hidden until a page shows it.
    void Page(string name, string headline, string text, params Act[] actions)
    {
        if (modsView.Visible || browseView.Visible) ShowMain();     // a page of the main panel, also when asked from the Mods page or the mod list
        head.Text = headline;
        body.Text = text;
        body.Height = S(138);
        bar.Visible = stat.Visible = warn.Visible = chkSaves.Visible = chkAsk.Visible = chkOpt.Visible = chkDlc.Visible = chkKeep.Visible = chkOnline.Visible = false;
        if (lblOnlineWarning != null) lblOnlineWarning.Visible = false;
        if (chkModsAuto != null) chkModsAuto.Visible = false;
        if (lblLang != null) lblLang.Visible = false;
        if (cmbLang != null) cmbLang.Visible = false;
        afterAddon = null;
        foreach (LinkLabel l in optLinks) l.Visible = false;
        lnkBrowse.Visible = lnkAnyway.Visible = false;
        if (lnkMeta != null) lnkMeta.Visible = false;
        lnkModsOpt.Visible = false;
        if (lnkSteam != null) lnkSteam.Visible = false;
        tick.Stop();
        acts.Clear();
        acts.AddRange(actions);
        int x = S(Left_);
        for (int i = 0; i < buttons.Length; i++)
        {
            Button b = buttons[i];
            b.Visible = i < acts.Count;
            if (!b.Visible) continue;
            Act a = acts[i];
            b.Text = a.Text;
            int pad = acts.Count > 3 ? 20 : 34;          // four buttons: closer together, so they fit
            b.Width = Math.Max(S(acts.Count > 3 ? 84 : 112), TextRenderer.MeasureText(a.Text, b.Font).Width + S(pad));
            b.Left = x;
            x += b.Width + S(acts.Count > 3 ? 8 : 10);
            b.BackColor = a.Primary ? Accent : Panel_;
            b.ForeColor = a.Primary ? OnAccent : Ink;
            b.AutoSize = false;
            b.Height = S(38);
            b.TextAlign = ContentAlignment.MiddleCenter;
            b.BringToFront();
        }
        lnkSaves.Visible = lnkOptions.Visible = lnkModsPage.Visible = lnkDetails.Visible = true;
        canOptions = name == "welcome" || name == "ready" || name == "stale";
        lnkOptions.LinkColor = lnkSaves.LinkColor = lnkModsPage.LinkColor = canOptions ? Dim : Color.FromArgb(92, 92, 92);
        if (acts.Count > 0) { AcceptButton = buttons[0]; if (!automated) buttons[0].Focus(); }
        page = name;
    }

    // after a page has set its extras: pictures for the tests, and the test's next step
    void Entered()
    {
        ShiftLabel();
        Shot(page);
        if (auto.Count > 0) Post(AutoStep);
    }

    void Shot(string name)
    {
        if (shots == null) return;
        try
        {
            Directory.CreateDirectory(shots);
            Update();
            using (var bmp = new Bitmap(Width, Height))
            {
                bool real = false;
                using (Graphics g = Graphics.FromImage(bmp))
                {
                    IntPtr dc = g.GetHdc();
                    try { real = PrintWindow(Handle, dc, 2); }          // 2 = PW_RENDERFULLCONTENT
                    finally { g.ReleaseHdc(dc); }
                }
                if (!real) DrawToBitmap(bmp, new Rectangle(0, 0, Width, Height));
                bmp.Save(Path.Combine(shots, (++shotCount).ToString("00") + "_" + name + ".png"), ImageFormat.Png);
            }
        }
        catch (Exception) { }
    }

    void AutoStep()
    {
        while (auto.Count > 0)
        {
            string t = auto.Peek();
            if (page == "saves")
            {
                // one step at a time: the page says (Changed) when it has settled
                if (t == "exit") { if (saves.Busy) return; auto.Dequeue(); ExitCode = saves.Failed ? 1 : 0; Close(); return; }
                if (saves.Auto(t)) auto.Dequeue();
                return;
            }
            if (page == "mods")
            {
                if (modsView.IsBusy || task != null) return;              // one step at a time: the page says when it is settled
                if (ModsAuto(t)) return;
            }
            if (page == "modsettings")
            {
                if (settingsView.IsBusy || task != null) return;
                if (SettingsAuto(t)) return;
            }
            if (page == "modbrowse")
            {
                if (browseView.IsBusy || task != null) return;
                if (BrowseAuto(t)) return;
            }
            if (t == "saves" && canOptions) { auto.Dequeue(); Saves(); return; }
            if (t == "modspage" && (canOptions || page == "options")) { auto.Dequeue(); ModsPage(); return; }
            if (t == "nosaves" || t == "noupdates" || t == "nodlc")
            {
                if (page != "welcome" && page != "stale" && !(page == "message" && chkDlc.Visible | chkSaves.Visible)) return;
                auto.Dequeue();
                if (t == "nosaves") chkSaves.Checked = false; else if (t == "nodlc") chkDlc.Checked = false; else chkAsk.Checked = false;
                continue;
            }
            if (t == "nopack" && page == "welcome") { auto.Dequeue(); Remember(); NoPackOnQuest(); return; }     // tests: that page, without a Quest
            // keepsettings=on|off: the "Keep settings" box of Uninstall's question, with a picture
            if ((t == "keepsettings=on" || t == "keepsettings=off") && chkKeep.Visible) { auto.Dequeue(); chkKeep.Checked = t.EndsWith("on"); Shot(page + "_keepsettings_" + t.Substring(13)); continue; }
            if (t == "exit")
            {
                if (task != null || playing) return;             // when what is running has come to an end
                auto.Dequeue();
                ExitCode = page == "ready" || page == "mods" || page == "modsettings" || page == "modbrowse" ? 0 : page == "message" ? 1 : 2;
                Close();
                return;
            }
            if (t == "options" && canOptions && task == null && !playing) { auto.Dequeue(); Options(); return; }
            if (t == "check" && page == "options") { auto.Dequeue(); CheckNow(); return; }
            // modsauto=on|off: the Update mods automatically box in Options, with a picture
            if ((t == "modsauto=on" || t == "modsauto=off") && page == "options" && chkModsAuto.Enabled) { auto.Dequeue(); chkModsAuto.Checked = t.EndsWith("on"); Shot("options_modsauto_" + t.Substring(9)); continue; }
            // lang=CODE: Options -> Language (the window starts again in that language, with the steps left)
            if (t.StartsWith("lang=") && page == "options" && task == null) { auto.Dequeue(); ChooseLanguage(t.Substring(5)); return; }
            if ((t == "mods" || t == "nomods") && page == "options" && task == null) { ModsPage(); return; }      // the switch is on the Mods page now
            if (t == "addons" && page == "options") { auto.Dequeue(); LookForAddons(); return; }
            if (t.StartsWith("logs=") && (page == "options" || page == "debugdone")) { auto.Dequeue(); SaveLogsTo(t.Substring(5)); return; }
            if (t.StartsWith("addon=") && (lnkBrowse.Visible || afterAddon != null)) { auto.Dequeue(); PickAddon(t.Substring(6)); return; }
            if (t.StartsWith("drop=") && CanDrop()) { auto.Dequeue(); Dropped(t.Substring(5).Split('|')); return; }       // files dropped on the window
            // anyway=TEXT: the bypass window with TEXT typed and Confirm pressed (a wrong TEXT shows its error and closes)
            if (t.StartsWith("anyway=") && lnkAnyway.Visible)
            {
                auto.Dequeue();
                if (AnywayDialog(t.Substring(7).Replace("%3B", ";"))) { anyBuild = true; if (afterAnyway != null) afterAnyway(); return; }
                continue;
            }
            if (t.StartsWith("pick=") && (page == "welcome" || page == "stale")) { auto.Dequeue(); Remember(); PickPaths(new[] { t.Substring(5) }); return; }
            // Play (Debug): Shift held or not (a picture each), what Play would run, the two debug pages without a game
            if (t == "shift" || t == "unshift") { auto.Dequeue(); TestShift = t == "shift"; ShiftLabel(); Shot(page + "_" + t); continue; }
            if (t.StartsWith("playcmd=")) { auto.Dequeue(); WritePlayCommand(t.Substring(8)); continue; }
            if (t == "debug-running") { auto.Dequeue(); debugPlay = true; PlayingPage(); Entered(); return; }
            if (t.StartsWith("debug-finished="))
            {
                auto.Dequeue();
                int c;
                int.TryParse(t.Substring(15), out c);
                DebugFinished(c, "");
                return;
            }
            Act a = acts.Find(x => x.Key == t);
            if (a != null) { auto.Dequeue(); a.Do(); return; }
            if (page == "message") { ExitCode = 1; auto.Clear(); Close(); }       // not where the test meant to be
            return;                                                                // a later page has it
        }
    }

    void Start()
    {
        sub.Text = "";
        Reload();
    }

    // look again at what is here, then show the page that fits (no buttons of the page before in the meantime)
    void Reload() { Reload(null); }

    // the same, then the given page instead of the one that fits
    void Reload(Action then)
    {
        Page("loading", "", st == null ? LauncherText.Loading : "");
        Run("status" + (st == null ? " --start" : ""), false, null, (code, res) =>
        {
            if (res == null || !Get(res, "ok", false))
            {
                Message(LauncherText.NoStatusTitle, Join(Lines(res), LauncherText.NoStatus), new Act("retry", LauncherText.TryAgain, Reload, true));
                return;
            }
            st = res;
            IDictionary rel = Sub(st, "release");
            string dated = Get(rel, "game_version", "");        // the store's name of the game build: 20261221A
            sub.Text = string.Format(dated.Length > 0 ? LauncherText.VersionDated : LauncherText.Version, Get(rel, "version", "?"), Get(rel, "game_build", "?"), dated);
            if (then != null) then(); else Route();
        });
    }

    void Route()
    {
        if (Busy(st, Reload)) return;          // what --update or a dropped file asked for (mode) waits for Try again
        string m = mode;
        mode = "";
        if (m == "update") { StartUpdate(zip); return; }
        if (m == "addon") { PickAddon(zip); return; }          // the pre-order pack's file was dropped on the program
        if (m == "dropfile") { WhatDropped(new[] { zip }); return; }   // a zip, or a mod, dropped on the program
        if (m == "play") { PlayRoute(); return; }
        bool built = Get(st, "built", false), stale = Get(st, "stale", false);
        // a newer RETUBED: only the Play page says so itself. Before the first setup and before a rebuild it gets a page
        // of its own first (the setup and the rebuild would be done twice otherwise).
        if ((!built || stale) && OfferFirst()) return;
        if (!built) { Welcome(false); return; }
        if (stale)
        {
            if (Get(st, "accepted", false) && Sub(st, "files") != null) StartBuild();
            else Stale();
            return;
        }
        if (m == "setup") { Welcome(true); return; }
        if (justBuilt) { justBuilt = false; if (SteamOffer()) return; }
        // "Update mods automatically": once when the window opens, before Play can be pressed
        if (!modsAutoDone && !playing && Get(Sub(Sub(st, "mods"), "updates"), "ready", 0) > 0) { modsAutoDone = true; ModsAutoUpdate(); return; }
        modsAutoDone = true;
        Ready();
    }

    // the boxes of a setup page, one under the other from `top`: saves, the pre-order pack (dlc), updates
    void ShowChecks(bool saves, bool dlc = false, int top = 212)
    {
        string had = Get(st, "saves", "");
        bool venture = Get(st, "venture", false);
        chkSaves.Visible = saves && (had != "imported" || venture);
        chkSaves.Text = LauncherText.BringSaves;
        chkSaves.Checked = chkSaves.Visible;
        chkDlc.Text = LauncherText.CheckDlc;
        chkDlc.Visible = dlc;
        chkDlc.Checked = dlc && Get(st, "addons_on", true);
        chkAsk.Visible = !Get(Sub(st, "updates"), "asked", false);
        chkAsk.Checked = chkAsk.Visible;
        int y = top;
        foreach (CheckBox c in new[] { chkSaves, chkDlc, chkAsk })
            if (c.Visible) { c.Top = S(y); y += 26; }
        body.Height = S(top - 152);
    }

    // the line under the boxes of a setup page: the pre-order pack's own file, chosen by hand
    void ShowPackLink(bool have)
    {
        lnkBrowse.Text = have ? LauncherText.DlcIncluded : LauncherText.BrowseDlc;
        int last = S(186);
        foreach (CheckBox c in new[] { chkSaves, chkDlc, chkAsk })
            if (c.Visible) last = Math.Max(last, c.Top);
        lnkBrowse.Top = last + S(27);
        lnkBrowse.Visible = true;
        lnkBrowse.BringToFront();
    }

    // what the two boxes say, kept for the commands that follow (the boxes go away with the page)
    void Remember()
    {
        if (page != "welcome" && page != "stale") return;
        wantSaves = chkSaves.Visible && chkSaves.Checked;
        askArg = chkAsk.Visible ? " --updates " + (chkAsk.Checked ? "on" : "off") : "";
        dlcArg = chkDlc.Visible ? " --addons " + (chkDlc.Checked ? "on" : "off") : "";
    }

    void Welcome(bool again)
    {
        // the folder's path is too long for the build: said now, before anything is copied
        IDictionary room = Sub(st, "path");
        if (!again && Get(room, "long", false) && !Get(st, "built", false))
        {
            string folder = Get(room, "folder", here);
            Message(LauncherText.PathTitle, string.Format(LauncherText.PathText, Get(room, "length", 0), Get(room, "most", 51)),
                    new Act("open", LauncherText.OpenFolder, () => Open(folder), true), new Act("close", LauncherText.Close, Close));
            return;
        }
        IDictionary files = Sub(st, "files"), space = Sub(st, "space");
        string low = Get(space, "low", false)
            ? " " + string.Format(LauncherText.LowSpace, Get(space, "free_gb", 0.0).ToString("0.#"), Get(space, "need_gb", 13))
            : "";
        var copy = new Act("quest", LauncherText.FromQuest, () => { Remember(); Quest(); }, true);
        var vent = new Act("venture", LauncherText.FromVenture, () => { Remember(); Venture(); });
        var pick = new Act("pick", LauncherText.FromPc, () => { Remember(); Pick(); });
        if (again)
            Page("welcome", LauncherText.AgainTitle, LauncherText.AgainText + low,
                 copy, vent, pick, new Act("back", LauncherText.Back, Ready));
        else if (files != null)
        {
            copy.Primary = false;
            Page("welcome", LauncherText.ContinueTitle, LauncherText.ContinueText + low,
                 new Act("continue", LauncherText.Continue, () => { Remember(); StartBuild(); }, true), copy, vent, pick);
        }
        else
            Page("welcome", LauncherText.WhereTitle, low.Trim(), copy,
                 new Act("venture-guide", LauncherText.ComingFromVenture, () => { Remember(); VentureGuide(); }), pick);
        // the pre-order pack: it comes along from the Quest and from Venture unless its box is unticked; its file
        // can be chosen here too
        ShowChecks(true, true, 184);
        ShowPackLink(Lines(st, "addons_found").Count > 0);
        Entered();
    }

    void Stale()
    {
        IDictionary rel = Sub(st, "release");
        string v = Get(rel, "version", "?");
        var asIs = new Act("play-as-is", LauncherText.PlayAsIs, playMode ? (Action)PlayNow : PlayChosen);
        if (Sub(st, "files") != null)
            Page("stale", LauncherText.UpdatedTitle, string.Format(LauncherText.UpdatedRebuild, v),
                 new Act("build", LauncherText.BuildNow, () => { Remember(); StartBuild(); }, true), asIs);
        else
            Page("stale", LauncherText.UpdatedTitle, string.Format(LauncherText.UpdatedOtherBuild, v, Get(rel, "game_build", "?")),
                 new Act("quest", LauncherText.FromQuest, () => { Remember(); Quest(); }, true),
                 new Act("venture", LauncherText.FromVenture, () => { Remember(); Venture(); }),
                 new Act("pick", LauncherText.FromPc, () => { Remember(); Pick(); }), asIs);
        ShowChecks(false);
        Entered();
    }

    // the notes of an offered release as the pages show them: three lines at most, each cut to the window's width
    static void OfferNotes(StringBuilder sb, IDictionary offer)
    {
        List<string> what = Lines(offer, "notes");
        for (int i = 0; i < what.Count && i < 3; i++)
            sb.Append(sb.Length > 0 ? "\n" : "").Append(what[i].Length > 78 ? what[i].Substring(0, 75) + "..." : what[i]);
        if (Get(offer, "needs_quest", false)) sb.Append(sb.Length > 0 ? "\n" : "").Append(LauncherText.NeedsQuest);
    }

    // the newer RETUBED on a page of its own, where the Play page is not what follows: Update, or Later (the page that
    // fits). False when there is none, or when it was shown already.
    bool OfferFirst()
    {
        IDictionary offer = Sub(Sub(st, "updates"), "offer");
        if (offer == null || offerShown) return false;
        offerShown = true;
        string v = Get(offer, "version", "?");
        var sb = new StringBuilder();
        OfferNotes(sb, offer);
        Page("offer", string.Format(LauncherText.AvailableTitle, v), sb.ToString(),
             new Act("update", string.Format(LauncherText.UpdateTo, v), () => StartUpdate(null), true), new Act("later", LauncherText.Later, Route));
        Entered();
        return true;
    }

    // RETUBED.exe --play opened the window: the rebuild page, or the update page with Play (asked once a version: Play
    // is remembered for it, gui.py set --play-past), else the game at once
    void PlayRoute()
    {
        IDictionary offer = Sub(Sub(st, "updates"), "offer");
        if (Get(st, "built", false) && Get(st, "stale", false)) { Stale(); return; }
        if (offer == null) { PlayNow(); return; }
        offerShown = true;
        string v = Get(offer, "version", "?");
        var sb = new StringBuilder();
        OfferNotes(sb, offer);
        Page("offer", string.Format(LauncherText.AvailableTitle, v), sb.ToString(),
             new Act("update", string.Format(LauncherText.UpdateTo, v), () => StartUpdate(null), true),
             new Act("play", LauncherText.Play, () => Run("set --play-past " + Retubed.Quote(v), false, null, (code, res) => PlayNow())));
        Entered();
    }

    // the game with --play's own options, by RETUBED.exe once this window is closed
    void PlayNow()
    {
        RequireMeta(() => { PlayAfter = true; Close(); });
    }

    void Ready()
    {
        IDictionary offer = Sub(Sub(st, "updates"), "offer");
        IDictionary meta = Sub(st, "meta");
        bool connected = Get(meta, "signedIn", false);
        var play = connected
            ? new Act("play", LauncherText.Play, PlayChosen, true)
            : new Act("signin", LauncherText.MetaSignIn, MetaSignIn, true);
        string text = Get(st, "runtime", false) ? LauncherText.ReadyText : LauncherText.NoRuntime;
        if (!connected) text = LauncherText.MetaMainInstructions + "\n" + text;
        if (Get(Sub(st, "mods"), "on", false)) text += " " + ModsText.ReadyModsOn;
        if (notes.Count > 0) text = string.Join(" ", notes.ToArray()) + "\n" + text;
        notes.Clear();
        if (offer != null)
        {
            string v = Get(offer, "version", "?");
            var sb = new StringBuilder(string.Format(LauncherText.Available, v));
            OfferNotes(sb, offer);                               // its release notes, a line each
            if (Get(Sub(st, "mods"), "on", false)) sb.Append("\n" + ModsText.ReadyModsOn);
            Page("ready", LauncherText.ReadyTitle, (connected ? "" : LauncherText.MetaMainInstructions + "\n") + sb.ToString(),
                 play, new Act("update", string.Format(LauncherText.UpdateTo, v), () => StartUpdate(null)));
        }
        else Page("ready", LauncherText.ReadyTitle, text + "\n" + LastChecked(), play, new Act("check", LauncherText.CheckUpdates, CheckNow));
        if (connected)
        {
            ShowOnlineToggle(meta);
            lnkMeta.Text = LauncherText.MetaDisconnect;
            lnkMeta.Left = S(Left_ + 300);
            lnkMeta.Top = S(186);
            lnkMeta.Visible = true;
            lnkMeta.BringToFront();
        }
        Entered();
    }

    void ShowOnlineToggle(IDictionary meta)
    {
        settingOnline = true;
        chkOnline.Text = LauncherText.EnableOnline;
        chkOnline.Checked = Get(meta, "online", true);
        settingOnline = false;
        chkOnline.Visible = true;
        lblOnlineWarning.Text = LauncherText.OnlineEnabledWarning;
        lblOnlineWarning.Visible = chkOnline.Checked;
        for (int i = 0; i < buttons.Length; i++) if (buttons[i].Visible) buttons[i].Top = S(254);
        chkOnline.Top = S(298);
        lblOnlineWarning.Top = S(324);
    }

    void SetOnline(bool enabled)
    {
        if (task != null) return;
        lblOnlineWarning.Visible = enabled;
        Run("online " + (enabled ? "on" : "off"), false, null, (code, res) =>
        {
            if (res == null || !Get(res, "ok", false))
            {
                settingOnline = true;
                chkOnline.Checked = !enabled;
                settingOnline = false;
                lblOnlineWarning.Visible = !enabled;
                Message(LauncherText.DidNotWork, Join(Lines(res), LauncherText.Failed), new Act("ok", LauncherText.Ok, Ready, true));
            }
            else if (st != null)
            {
                IDictionary meta = Sub(st, "meta");
                if (meta != null) meta["online"] = enabled;
            }
        });
    }

    void Message(string headline, string text, params Act[] actions)
    {
        Page("message", headline, text, actions);
        Entered();
    }

    // another RETUBED (a build from a command line, the console setup, RecompLauncher) builds or updates in this data
    // folder: it holds <data>\setup.lock (rl_build.py SetupLock) and gui.py says "busy" (status, build, update, addons).
    // Nothing was changed. The page says so and offers only Try again and Close.
    bool Busy(IDictionary res, Action retry)
    {
        if (res == null || !Get(res, "busy", false)) return false;
        Message(LauncherText.BusyTitle, Join(Lines(res), LauncherText.Busy),
                new Act("retry", LauncherText.TryAgain, retry, true), new Act("close", LauncherText.Close, Close));
        return true;
    }

    static string Join(List<string> lines, string fallback)
    {
        var keep = new List<string>();
        foreach (string l in lines) if (l.Trim().Length > 0) keep.Add(l.Trim());
        return keep.Count > 0 ? string.Join("\n", keep.ToArray()) : fallback;
    }

    // warning: one line in red under the text, above the progress line (null: none)
    void Work(string name, string headline, string text, string warning = null)
    {
        Page(name, headline, text, new Act("stop", LauncherText.Stop, StopTask));
        body.Height = S(88);
        if (warning != null)
        {
            body.Height = S(64);         // the text's three lines at most, then the warning in the space left
            warn.Text = warning;
            warn.Visible = true;
        }
        bar.Value = -1;
        bar.Visible = stat.Visible = true;
        statText = "";
        started = DateTime.UtcNow;
        Tick();
        tick.Start();
        Entered();
    }

    void Tick()
    {
        bar.Phase += S(9);
        if (bar.Value < 0) bar.Invalidate();
        var t = DateTime.UtcNow - started;
        string el = (int)t.TotalMinutes + ":" + t.Seconds.ToString("00");
        string pct = bar.Value >= 0 && statText.IndexOf('%') < 0 ? (int)(bar.Value * 100) + "%      " : "";
        stat.Text = pct + el + (statText.Length > 0 ? "      " + statText : "");
    }

    void OnEvent(IDictionary d)
    {
        string e = Get(d, "e", "");
        if (e == "progress")
        {
            bar.Value = d.Contains("pct") && d["pct"] != null ? Get(d, "pct", 0) / 100f : -1f;
            statText = Get(d, "text", "");
            bar.Invalidate();
            Tick();
            if (shots != null && !progressShot && bar.Value > 0.3f) { progressShot = true; Shot("progress"); }
        }
        else if (e == "note") notes.Add(Get(d, "text", ""));
    }

    // ------------------------------------------------------------------------------------------------ the game files
    void Quest()
    {
        Work("copy", LauncherText.CopyTitle, LauncherText.CopyText);
        Run("quest" + (wantSaves ? " --saves" : "") + (anyBuild ? " --any-build" : "") + askArg + dlcArg, true, OnEvent, (code, res) =>
        {
            if (stopping) { Reload(); return; }
            if (Get(res, "ok", false))
            {
                // the pack was looked for ("Check for pre-order DLC") and the Quest did not have it: asked before the build
                if (dlcArg.EndsWith(" on") && res.Contains("addons") && Lines(res, "addons").Count == 0)
                {
                    NoPackOnQuest();
                    return;
                }
                StartBuild();
                return;
            }
            List<string> lines = Lines(res);
            string why = Get(res, "why", ""), first = lines.Count > 0 ? lines[0] : "";
            string headline = LauncherText.NotCopiedTitle, text = Join(lines, LauncherText.Failed);
            if (why == "headset" && (first == "No headset found." || first == Lang.Tr("No headset found.")))
            {
                headline = LauncherText.NoHeadsetTitle;
                text = LauncherText.NoHeadsetText;
            }
            else if (why == "headset" && lines.Count > 1) { headline = first.TrimEnd('.'); text = Join(lines.GetRange(1, lines.Count - 1), ""); }
            else if (why == "game") headline = LauncherText.OtherVersionTitle;
            Message(headline, text, new Act("quest", LauncherText.TryAgain, Quest, true), new Act("pick", LauncherText.FromPc, Pick), new Act("back", LauncherText.Back, Reload));
            if (why == "game" && Get(res, "wrong_build", false)) OfferAnyway(Quest);
        });
    }

    // the Quest copy brought no pre-order pack although it was looked for: asked before the build starts
    void NoPackOnQuest()
    {
        Message(LauncherText.NoPackTitle, LauncherText.NoPackText,
                new Act("continue", LauncherText.ContinueWithout, StartBuild, true),
                new Act("browse", LauncherText.Browse, BrowseAddon), new Act("cancel", LauncherText.Cancel, Reload));
        afterAddon = StartBuild;          // the file chosen: the build starts with it
    }

    // "Coming from Venture?": what Venture has on this PC (game, build, saves), then both brought over in one step
    void VentureGuide()
    {
        Page("looking", LauncherText.LookingVenture, "");
        Run("venture-look", false, OnEvent, (code, res) =>
        {
            var back = new Act("back", LauncherText.Back, Reload);
            var again = new Act("venture-guide", LauncherText.LookAgain, VentureGuide, true);
            var pick = new Act("pick", LauncherText.FromPc, Pick);
            if (!Get(res, "ok", false))
            {
                Message(LauncherText.VentureFailedTitle, Join(Lines(res), LauncherText.Failed), again, pick, back);
                return;
            }
            if (!Get(res, "installed", false))
            {
                Message(LauncherText.NoVentureTitle, LauncherText.NoVentureText, again, pick, back);
                return;
            }
            if (!Get(res, "game", false))
            {
                Message(LauncherText.NoGameTitle, LauncherText.NoGameText, again, pick, back);
                return;
            }
            var slots = new List<string>();
            var list = res.Contains("saves") ? res["saves"] as IEnumerable : null;
            if (list != null)
                foreach (object o in list)
                {
                    var s = o as IDictionary;
                    if (s != null) slots.Add("Slot " + Get(s, "slot", 0));
                }
            // only what was found: a game of another build is said by the build, when it stops on it
            bool pack = Lines(res, "addons").Count > 0;           // the pre-order pack: beside the game in Venture, or chosen before
            string text = LauncherText.GameFound + "\n"
                          + (slots.Count == 0 ? LauncherText.NoSavesFound : slots.Count == 1 ? LauncherText.SavesFoundOne : string.Format(LauncherText.SavesFound, slots.Count))
                          + "\n" + (pack ? LauncherText.DlcFound : LauncherText.DlcNotFound);
            Page("message", LauncherText.VentureTitle, text,
                    new Act("start", LauncherText.Start, () =>
                    {
                        wantSaves = chkSaves.Visible && chkSaves.Checked;
                        dlcArg = chkDlc.Visible ? " --addons " + (chkDlc.Checked ? "on" : "off") : dlcArg;
                        Venture();
                    }, true), back);
            // the two choices, each its own box, and the pack's file for someone who has it elsewhere
            chkSaves.Text = LauncherText.BringSaves;
            chkSaves.Visible = chkSaves.Checked = slots.Count > 0;
            chkDlc.Text = LauncherText.ImportDlc;
            chkDlc.Visible = pack;
            chkDlc.Checked = pack && (dlcArg.Length > 0 ? dlcArg.EndsWith(" on") : Get(st, "addons_on", true));
            int y = 210;
            foreach (CheckBox c in new[] { chkSaves, chkDlc })
                if (c.Visible) { c.Top = S(y); y += 24; }
            body.Height = S(64);
            ShowPackLink(pack);
            afterAddon = VentureGuide;
            Entered();
            return;
        });
    }

    void Venture()
    {
        Page("looking", LauncherText.LookingGame, "");
        Run("venture" + (wantSaves ? " --saves" : "") + askArg + dlcArg, false, OnEvent, (code, res) =>
        {
            if (Get(res, "ok", false)) { StartBuild(); return; }
            Message(LauncherText.NoGameInVenture, Join(Lines(res), LauncherText.Failed),
                    new Act("pick", LauncherText.FromPc, Pick, true), new Act("quest", LauncherText.FromQuest, Quest), new Act("back", LauncherText.Back, Reload));
        });
    }

    void Pick()
    {
        using (var d = new FolderBrowserDialog
        {
            Description = LauncherText.PickFolder,
            ShowNewFolderButton = false,
        })
        {
            if (d.ShowDialog(this) != DialogResult.OK) return;
            PickPaths(new[] { d.SelectedPath });
        }
    }

    void PickPaths(string[] paths)
    {
        var args = new StringBuilder("pick");
        foreach (string p in paths) args.Append(" --path ").Append(Retubed.Quote(p));
        Page("looking", LauncherText.LookingFiles, "");
        Run(args + (wantSaves ? " --saves" : "") + askArg + dlcArg, false, OnEvent, (code, res) =>
        {
            if (Get(res, "ok", false)) { StartBuild(); return; }
            Message(LauncherText.FilesNotFound, Join(Lines(res), LauncherText.Failed),
                    new Act("pick", LauncherText.OtherFolder, Pick, true), new Act("quest", LauncherText.FromQuest, Quest), new Act("back", LauncherText.Back, Reload));
        });
    }

    public static bool IsAddonFile(string path)
    {
        try { return string.Equals(Path.GetFileName(path), "footlong.preorder_meta.hdog", StringComparison.OrdinalIgnoreCase) && File.Exists(path); }
        catch (Exception) { return false; }
    }

    bool CanDrop()
    {
        if (page == "mods") return task == null && !modsView.IsBusy;
        return task == null && !playing && (page == "welcome" || page == "stale" || page == "ready" || page == "message");
    }

    // a file dropped on the main page that is looked at as a possible mod (the game's own content files are not)
    static bool ModFile(string f)
    {
        string e = Path.GetExtension(f ?? "").ToLowerInvariant();
        if (e == ".hdog" && Path.GetFileName(f).StartsWith("footlong.", StringComparison.OrdinalIgnoreCase)) return false;
        return (e == ".zip" || e == ".dll" || e == ".h3mod" || e == ".hdog") && !IsAddonFile(f) && File.Exists(f);
    }

    void Dropped(string[] files)
    {
        if (files == null || files.Length == 0 || !CanDrop()) return;
        if (page == "mods") { ModsInstall(files); return; }
        // a zip (a RETUBED release, or a mod) or a mod's own file: looked at first (gui.py mods kind)
        if (Array.Exists(files, ModFile)) { WhatDropped(files); return; }
        // the pre-order pack's own file: taken in at once (alone: on any of these pages; with game files: before them)
        var rest = new List<string>();
        string pack = null;
        foreach (string f in files) { if (IsAddonFile(f)) pack = f; else rest.Add(f); }
        if (pack != null && rest.Count == 0) { PickAddon(pack); return; }
        if (page == "ready") return;            // game files dropped on a game that is ready: "Set up again" is the way
        Remember();
        if (pack != null)
        {
            string[] after = rest.ToArray();
            Page("looking", LauncherText.LookingFiles, "");
            Run("addons --file " + Retubed.Quote(pack), false, OnEvent, (code, res) => PickPaths(after));
            return;
        }
        PickPaths(files);
    }

    // ------------------------------------------------------------------------------------------------ the build
    void StartBuild()
    {
        bool again = Get(st, "built", false);
        Work("build", LauncherText.BuildTitle,
             again ? LauncherText.BuildAgainText : string.Format(LauncherText.BuildText, Get(st, "build_minutes", "10 to 30")),
             Get(st, "low_memory", false) ? LauncherText.LowMemory : null);
        Run("build" + (anyBuild ? " --any-build" + anyFiles : "") + askArg + dlcArg, true, OnEvent, (code, res) =>
        {
            if (stopping) { Reload(); return; }
            if (Busy(res, StartBuild)) return;
            if (Get(res, "ok", false))
            {
                if (!ContainsFocus) FlashWindow(Handle, true);
                justBuilt = true;
                Reload();
                return;
            }
            if (Get(res, "need_files", false))
            {
                Message(LauncherText.FilesProblem, Join(Lines(res), ""),
                        new Act("quest", LauncherText.FromQuest, Quest, true), new Act("pick", LauncherText.FromPc, Pick), new Act("back", LauncherText.Back, Reload));
                if (res.Contains("wrong_build") && res["wrong_build"] != null)
                {
                    string apk = Get(res, "apk", ""), content = Get(res, "content", "");
                    anyFiles = apk.Length > 0 && content.Length > 0 ? " --apk " + Retubed.Quote(apk) + " --content " + Retubed.Quote(content) : "";
                    OfferAnyway(StartBuild);
                }
                return;
            }
            string logFile = Get(res, "log", "");
            if (anyBuild)
            {
                // an unsupported game version, built at the player's own wish: no "report it"
                List<string> said = Lines(res);
                Message(LauncherText.BuildStopped, (said.Count > 0 ? said[0] + "\n" : "") + LauncherText.Unsupported,
                        new Act("log", LauncherText.OpenLog, () => Open(logFile), true), new Act("back", LauncherText.Back, () => { anyBuild = false; Reload(); }));
                return;
            }
            Message(LauncherText.BuildStopped, Join(Lines(res), LauncherText.Failed) + "\n" + LauncherText.BuildRetry,
                    new Act("build", LauncherText.TryAgain, StartBuild, true), new Act("log", LauncherText.OpenLog, () => Open(logFile)), new Act("back", LauncherText.Back, Reload));
        });
    }

    // ------------------------------------------------------------------------------------------------ a newer RETUBED
    void StartUpdate(string fromZip)
    {
        Work("update", LauncherText.UpdateTitle, Get(st, "built", false) ? LauncherText.UpdateText : LauncherText.UpdateTextNoGame);
        Run("update" + (fromZip != null ? " --zip " + Retubed.Quote(fromZip) : ""), true, OnEvent, (code, res) =>
        {
            if (stopping) { Reload(); return; }
            if (Busy(res, () => StartUpdate(fromZip))) return;
            if (Get(res, "ok", false) && Get(res, "staged", false))
            {
                string why = Retubed.ApplyUpdate(here, app, data);
                if (why != null) { Message(LauncherText.NotPlacedTitle, why, new Act("ok", LauncherText.Ok, Reload, true)); return; }
                Restart = true;
                Close();
                return;
            }
            if (Get(res, "ok", false)) { Message(LauncherText.NothingToUpdate, Join(Lines(res), LauncherText.Newest), new Act("ok", LauncherText.Ok, Reload, true)); return; }
            Message(LauncherText.UpdateFailed, Join(Lines(res), LauncherText.Failed),
                    new Act("update", LauncherText.TryAgain, () => StartUpdate(fromZip), true), new Act("back", LauncherText.Back, Reload));
        });
    }

    void Options()
    {
        Page("options", LauncherText.OptionsTitle, "", new Act("back", LauncherText.Back, Route, true), new Act("logs", LauncherText.ZipLogs, SaveLogs));
        body.Height = 0;                 // nothing to read here: the box and the three lines below take its place
        settingOpt = true;
        chkOpt.Checked = Get(Sub(st, "updates"), "on", false);
        settingOpt = false;
        chkOpt.Visible = true;
        foreach (LinkLabel l in optLinks) l.Visible = true;
        optLinks[1].Visible = optLinks[3].Visible = Get(st, "built", false);       // only once the game is set up
        optLinks[3].Top = S(238);                             // "Look for the pre-order pack", then the log folder
        optLinks[2].Top = S(optLinks[1].Visible ? 264 : 212);
        // a column of its own, beside the update box: the way to the Mods page (the switch is there)
        lnkModsOpt.Text = ModsText.OptionsLink;
        lnkModsOpt.Left = Math.Max(S(Left_ + 300), chkOpt.Left + chkOpt.PreferredSize.Width + S(28));
        lnkModsOpt.Top = S(150);
        lnkModsOpt.Visible = true;
        // under it: mod updates installed by themselves when the window opens (only while updates are looked for)
        settingOpt = true;
        chkModsAuto.Checked = Get(Sub(Sub(st, "mods"), "updates"), "auto", false);
        settingOpt = false;
        chkModsAuto.Left = lnkModsOpt.Left - S(2);
        chkModsAuto.Top = S(184);
        chkModsAuto.Enabled = true;                          // by itself: it does not need Check for updates automatically
        tip.SetToolTip(chkModsAuto, ModsText.AutoUpdateTip);
        chkModsAuto.Visible = true;
        // Keep the account link on its own row. It used to share the update-checkbox row,
        // which made the two controls overlap whenever a Meta account was connected.
        IDictionary meta = st != null && st.Contains("meta") ? st["meta"] as IDictionary : null;
        bool signed = Get(meta, "signedIn", false);
        IDictionary steam = Sub(st, "steam");
        bool found = Get(steam, "found", false), added = Get(steam, "added", false);
        lnkSteam.Text = !found ? LauncherText.SteamNotFound : added ? LauncherText.SteamAdded : LauncherText.SteamAdd;
        lnkSteam.Enabled = found && !added;
        lnkSteam.Left = lnkModsOpt.Left;
        lnkSteam.Top = S(signed ? 252 : 218);
        lnkSteam.Visible = true;
        lnkMeta.Text = LauncherText.MetaDisconnect;
        lnkMeta.Left = lnkModsOpt.Left;
        lnkMeta.Top = S(218);
        lnkMeta.Visible = signed;
        // under that: the language of the window (one entry per file in launcher/lang; another one starts the window again)
        lblLang.Text = LauncherText.Language;
        lblLang.Left = lnkModsOpt.Left - S(1);
        lblLang.Top = S(signed ? 289 : 255);
        cmbLang.Left = lblLang.Left + lblLang.PreferredWidth + S(8);
        cmbLang.Top = S(signed ? 286 : 252);
        cmbLang.Width = Math.Min(S(140), Math.Max(S(90), S(W - Left_ - 2) - cmbLang.Left));   // to the window's right margin
        settingOpt = true;
        cmbLang.SelectedIndex = Math.Max(0, Lang.Available.FindIndex(x => x.Code == Lang.Current));
        settingOpt = false;
        lblLang.Visible = cmbLang.Visible = true;
        Entered();
    }

    void MetaPage()
    {
        if (task != null || playing) return;
        Run("meta status", false, null, (code, res) =>
        {
            if (!Get(res, "ok", false))
            {
                Message(LauncherText.MetaAccount, Join(Lines(res), LauncherText.Failed),
                        new Act("signin", LauncherText.MetaSignIn, MetaSignIn, true),
                        new Act("back", LauncherText.Back, Options));
                return;
            }
            bool signed = Get(res, "signedIn", false);
            string name = Get(res, "name", "");
            string text = signed ? (name.Length > 0 ? string.Format(LauncherText.MetaSignedIn, name) : LauncherText.MetaSignedInNoName)
                                : LauncherText.MetaNotSignedIn;
            Message(LauncherText.MetaAccount, text,
                    new Act("signin", LauncherText.MetaSignIn, MetaSignIn, true),
                    signed ? new Act("disconnect", LauncherText.MetaDisconnect, MetaSignOut, true) : new Act("back", LauncherText.Back, Options));
        });
    }

    void MetaSignIn()
    {
        if (task != null) return;
        Page("looking", LauncherText.MetaAccount, LauncherText.Loading);
        Run("meta begin", false, null, (code, res) =>
        {
            if (!Get(res, "ok", false))
            {
                Message(LauncherText.MetaAccount, Join(Lines(res), LauncherText.Failed),
                        new Act("retry", LauncherText.MetaSignIn, MetaSignIn, true), new Act("back", LauncherText.Back, Options));
                return;
            }
            string url = Get(res, "url", "");
            try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); }
            catch (Exception e) { Message(LauncherText.MetaAccount, e.Message, new Act("back", LauncherText.Back, Options, true)); return; }
            MetaCallbackDialog();
        });
    }

    void MetaCallbackDialog()
    {
        using (var d = new Form
        {
            Text = LauncherText.Title, BackColor = Bg, ForeColor = Ink, FormBorderStyle = FormBorderStyle.FixedDialog,
            MaximizeBox = false, MinimizeBox = false, StartPosition = FormStartPosition.CenterParent,
            ClientSize = new Size(S(640), S(150)), Font = new Font("Segoe UI", 9.5f), ShowInTaskbar = false,
            AutoScaleMode = AutoScaleMode.None, Icon = Icon, ShowIcon = Icon != null,
        })
        {
            var help = new Label { Text = LauncherText.MetaOpenBrowser, Bounds = new Rectangle(S(24), S(16), S(592), S(62)), ForeColor = Ink, Font = new Font("Segoe UI", 10f) };
            var label = new Label { Text = LauncherText.MetaCallback, Bounds = new Rectangle(S(24), S(82), S(592), S(20)), ForeColor = Soft, Visible = false };
            var box = new TextBox { Bounds = new Rectangle(S(24), S(104), S(592), S(26)), BackColor = Color.FromArgb(34, 34, 34), ForeColor = Ink, BorderStyle = BorderStyle.FixedSingle, AllowDrop = true, Visible = false };
            var paste = new Button { Text = LauncherText.MetaPaste, Visible = false };
            var copy = new Button { Text = LauncherText.MetaCopy, Visible = false };
            var cancel = new Button { Text = LauncherText.Cancel, FlatStyle = FlatStyle.Flat, BackColor = Panel_, ForeColor = Ink, Bounds = new Rectangle(S(520), S(88), S(96), S(36)), UseVisualStyleBackColor = false };
            var ok = new Button { Text = LauncherText.Ok, Visible = false };
            cancel.Click += (s, e) => d.Close();
            paste.Click += (s, e) => { try { if (Clipboard.ContainsText()) box.Text = Clipboard.GetText(); } catch (Exception) { } box.Focus(); box.SelectAll(); };
            copy.Click += (s, e) => { try { Clipboard.SetText(box.Text); } catch (Exception) { } };
            ok.Click += (s, e) =>
            {
                if (box.Text.Trim().Length == 0) return;
                string path = Path.Combine(data, "meta", "callback-" + Guid.NewGuid().ToString("N") + ".tmp");
                try
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(path));
                    File.WriteAllText(path, box.Text.Trim(), Encoding.UTF8);
                    d.Close();
                    Run("meta complete --callback-file " + Retubed.Quote(path), false, null, (code, res) =>
                    {
                        if (Get(res, "ok", false)) { Reload(); return; }
                        try { File.Delete(path); } catch (Exception) { }
                        Message(LauncherText.MetaAccount, Join(Lines(res), LauncherText.Failed),
                                new Act("retry", LauncherText.MetaSignIn, MetaSignIn, true), new Act("back", LauncherText.Back, Options));
                    });
                }
                catch (Exception ex) { Message(LauncherText.MetaAccount, ex.Message, new Act("back", LauncherText.Back, Options, true)); }
            };
            d.Controls.AddRange(new Control[] { help, label, box, paste, copy, cancel, ok });
            d.CancelButton = cancel;
            d.Shown += (s, e) => box.Focus();
            string relay = Path.Combine(data, "meta", "callback-incoming.tmp");
            var relayTimer = new System.Windows.Forms.Timer { Interval = 250 };
            relayTimer.Tick += (s, e) =>
            {
                try
                {
                    if (!File.Exists(relay)) return;
                    string incoming = File.ReadAllText(relay, Encoding.UTF8).Trim();
                    File.Delete(relay);
                    if (incoming.Length > 0) { box.Text = incoming; ok.Visible = true; ok.PerformClick(); }
                }
                catch (Exception) { }
            };
            d.Shown += (s, e) => relayTimer.Start();
            d.FormClosed += (s, e) => relayTimer.Stop();
            d.ShowDialog(this);
        }
    }

    void MetaSignOut()
    {
        if (task != null) return;
        Run("meta signout", false, null, (code, res) => { Reload(MetaPage); });
    }

    void RequireMeta(Action then)
    {
        if (task != null) return;
        if (!Get(Sub(st, "meta"), "signedIn", false)) { Ready(); return; }
        afterMetaPlay = then;
        Work("meta", LauncherText.MetaOwnership, "RETUBED checks ownership once for this Meta account, then starts the game.");
        Run("meta ownership", false, null, (code, res) =>
        {
            if (Get(res, "ok", false)) { afterMetaPlay?.Invoke(); afterMetaPlay = null; return; }
            afterMetaPlay = null;
            Message(LauncherText.MetaOwnershipFailed, Join(Lines(res), LauncherText.MetaOwnershipFailed),
                    new Act("account", LauncherText.MetaAccount, MetaPage, true), new Act("back", LauncherText.Back, Route));
        });
    }

    // Options -> Language: the choice is saved (gui.py set --lang, lang.py and Lang.cs read the same file) and the
    // window starts again in it, on the same page, with the same options (Main: Relaunch)
    void ChooseLanguage(string code)
    {
        if (task != null) return;
        if (code == Lang.Current) { Options(); return; }
        Run("set --lang " + Retubed.Quote(code), false, null, (c, res) =>
        {
            if (res == null || !Get(res, "ok", false))
            {
                Message(LauncherText.DidNotWork, Join(Lines(res), LauncherText.Failed), new Act("ok", LauncherText.Ok, Options, true));
                return;
            }
            Restart = true;
            Close();
        });
    }

    // ------------------------------------------------------------------------------------------------ Steam
    // The page after a build: Add to Steam or Not now, once (gui.py keeps the answer). Not when there is no Steam,
    // RETUBED is in it already, or a test presses the buttons.
    bool SteamOffer()
    {
        IDictionary steam = Sub(st, "steam");
        if (automated || !Get(steam, "found", false) || Get(steam, "added", false) || Get(steam, "asked", false)) return false;
        bool running = Get(steam, "running", false);
        Page("steam", LauncherText.ReadyTitle, running ? LauncherText.SteamRunning : "",
             new Act("steam", running ? LauncherText.SteamRestart : LauncherText.SteamAdd, () => SteamAdd(running, Ready), true),
             new Act("skip", LauncherText.SteamSkip, () => Run("steam skip", false, null, (code, res) => { SteamSeen(res); Ready(); })));
        Entered();
        return true;
    }

    // RETUBED into Steam; while Steam runs, first the question whether to restart it. `back`: the page after.
    // Not in the job object: the Steam it starts again must outlive the window.
    void SteamAdd(bool restart, Action back)
    {
        if (task != null) return;
        Work("steam", LauncherText.SteamAdding, "");
        Run("steam add" + (restart ? " --restart" : ""), false, OnEvent, (code, res) =>
        {
            SteamSeen(res);
            if (Get(res, "ok", false)) Message(LauncherText.SteamAdded, "", new Act("ok", LauncherText.Ok, back, true));
            else if (Get(res, "running", false))
                Message(LauncherText.SteamRunning, "", new Act("restart", LauncherText.SteamRestart, () => SteamAdd(true, back), true),
                        new Act("back", LauncherText.Back, back));
            else if (stopping) back();
            else Message(LauncherText.DidNotWork, Join(Lines(res), LauncherText.Failed), new Act("ok", LauncherText.Ok, back, true));
        });
    }

    void SteamSeen(IDictionary res)
    {
        if (res != null && st != null && res.Contains("steam") && res["steam"] != null) st["steam"] = res["steam"];
    }

    void SetModsAuto(bool on)
    {
        if (task != null) return;
        Run("mods auto " + (on ? "on" : "off"), false, null, (code, res) =>
        {
            if (res != null && st != null && res.Contains("mods") && res["mods"] != null) st["mods"] = res["mods"];
        });
    }

    // ------------------------------------------------------------------------------------------------ mods
    // The Mods page (ModsView.cs) takes the window in place of the main panel. Quick things (a box turned on or off,
    // the switch turned off) run with the page greyed out; anything that can take a while (installing, BepInEx's first
    // download, preparing Quest mods) runs on the progress page and comes back to the list.
    void MakeMods()
    {
        lnkModsOpt = Link(ModsText.OptionsLink, Left_ + 300, 150, () => { if (task == null) ModsPage(); });
        lnkModsOpt.LinkColor = Soft;
    }

    public static bool IsDroppable(string f)
    {
        string e = Path.GetExtension(f ?? "").ToLowerInvariant();
        return (e == ".zip" || e == ".dll" || e == ".h3mod" || e == ".hdog") && File.Exists(f);
    }

    void ShowMain()
    {
        modsView.Visible = false;
        settingsView.Visible = false;
        browseView.Visible = false;
        main.Visible = true;
        ClientSize = new Size(S(W), S(details ? H + LogH : H));
    }

    void ModsShown()
    {
        main.Visible = false;
        ClientSize = new Size(S(W), S(ModsView.H));            // the Mods page is taller than the other pages
        modsView.Bounds = new Rectangle(0, 0, S(W), S(ModsView.H));
        if (!automated)
        {
            Rectangle area = Screen.FromControl(this).WorkingArea;
            Location = new Point(Math.Max(area.Left, Math.Min(Left, area.Right - Width)), Math.Max(area.Top, Math.Min(Top, area.Bottom - Height)));
        }
        settingsView.Visible = false;
        browseView.Visible = false;
        modsView.Visible = true;
        acts.Clear();
        AcceptButton = null;
        canOptions = false;
        page = "mods";
    }

    // the page, with its list read again (then: after, e.g. installing files dropped on the main page)
    void ModsPage() { ModsPage(null); }

    void ModsPage(Action after)
    {
        if (task != null || playing || st == null) return;
        ModsShown();
        modsView.Busy(true, ModsText.Loading);
        modsAfter = after;
        string stamp = UpdatesStamp();             // taken before the list is read: a look that ends meanwhile is seen
        Run("mods list", false, null, (code, res) => { modsStamp = stamp; ShowModsWith(res, null, null); });
    }

    // updates.json's time, and whether a look is under way (its marker, younger than two minutes)
    string UpdatesStamp()
    {
        try
        {
            string dir = Path.Combine(data, "mods"), f = Path.Combine(dir, "updates.json"), m = Path.Combine(dir, "updates.running");
            long t = File.Exists(f) ? File.GetLastWriteTimeUtc(f).Ticks : 0;
            bool looking = File.Exists(m) && (DateTime.UtcNow - File.GetLastWriteTimeUtc(m)).TotalSeconds < 120;
            return t + "|" + (looking ? "1" : "0");
        }
        catch (Exception) { return ""; }
    }

    bool UpdatesLooking() { return UpdatesStamp().EndsWith("|1"); }

    // once a second while the Mods page shows and nothing runs: a look that ended (or wrote what it found) reads the
    // list again, quietly (no greying out, the selection and the line under the buttons stay)
    void ModsTick()
    {
        if (page != "mods" || task != null || modsView.IsBusy || playing || st == null) return;
        string now = UpdatesStamp();
        if (now != modsStamp)
        {
            modsStamp = now;
            Run("mods list", false, null, (code, res) =>
            {
                if (page != "mods") return;
                if (res != null && st != null && res.Contains("mods") && res["mods"] != null) st["mods"] = res["mods"];
                if (Get(res, "ok", false)) modsView.Fill(res);
                if (automated) Shot("mods_refreshed");
                if (auto.Count > 0) Post(AutoStep);
            });
            return;
        }
        if (auto.Count > 0 && auto.Peek() == "updates") AutoStep();
    }

    // the line under the Mods page's buttons after a quick change: nothing (the list shows it), or why it did not work
    static string Quiet(IDictionary res)
    {
        return Get(res, "ok", false) ? "" : Join(Lines(res), ModsText.Failed);
    }

    // back on the page with a command's result: its list, a mod selected, what was said in the line at the bottom
    void ShowModsWith(IDictionary res, string select, string said, string summary = null)
    {
        if (res != null && st != null && res.Contains("mods") && res["mods"] != null) st["mods"] = res["mods"];
        ModsShown();
        modsView.Fill(res, select);
        modsView.Busy(false);
        modsView.Say(said ?? (Get(res, "ok", true) ? "" : Join(Lines(res), ModsText.Failed)), summary);
        Action then = modsAfter;
        modsAfter = null;
        if (then != null) { then(); return; }
        Shot("mods");
        if (auto.Count > 0) Post(AutoStep);
    }

    void LeaveMods()
    {
        if (task != null) return;
        ShowMain();
        Route();
    }

    void ModsToggle(string id, bool on)
    {
        if (task != null) return;
        // turning off a mod other mods that are on need: asked first, on a page of its own (they would not load)
        ModItem it = on ? null : modsView.Find(id);
        if (it != null && it.Enabled && it.NeededBy.Count > 0)
        {
            ShowMain();
            Page("message", string.Format(ModsText.TurnOffTitle, it.Name), it.NeededText(),
                    new Act("confirm", ModsText.TurnOffYes, () =>
                    {
                        ModsShown();
                        modsView.Busy(true, "");
                        Run("mods disable " + Retubed.Quote(it.Id), false, null, (code, res) => ShowModsWith(res, it.Id, Quiet(res)));
                    }, true),
                    new Act("cancel", ModsText.Cancel, () => { ModsShown(); Shot("mods"); if (auto.Count > 0) Post(AutoStep); }));
            Entered();
            return;
        }
        modsView.Busy(true, "");
        Run("mods " + (on ? "enable " : "disable ") + Retubed.Quote(id), false, null, (code, res) =>
            ShowModsWith(res, id, Quiet(res)));
    }

    // a Quest mod one place up or down in the load order (they are compiled again before the next Play)
    void ModsMove(string id, string direction)
    {
        if (task != null) return;
        modsView.Busy(true, "");
        Run("mods move " + Retubed.Quote(id) + " " + direction, false, null, (code, res) => ShowModsWith(res, id, Quiet(res)));
    }

    // one option of a Quest mod on or off (ticking one turns the mod on too, as on the Quest)
    void ModsOption(string id, string option, bool on)
    {
        if (task != null) return;
        modsView.Busy(true, "");
        Run("mods option " + Retubed.Quote(id) + " " + Retubed.Quote(option) + " " + (on ? "on" : "off"), false, null,
            (code, res) => ShowModsWith(res, id, Quiet(res)));
    }

    // the Console window box: BepInEx's console on or off (one line of BepInEx.cfg)
    void ModsConsole(bool on)
    {
        if (task != null) return;
        string keep = modsView.Current != null ? modsView.Current.Id : null;
        modsView.Busy(true, "");
        Run("mods console " + (on ? "on" : "off"), false, null, (code, res) => ShowModsWith(res, keep, Quiet(res)));
    }

    // a BepInEx plugin's settings: read, then shown in place of the Mods page (a refusal stays on the Mods page)
    void ModsSettings(string id)
    {
        if (task != null) return;
        modsView.Busy(true, ModsText.Loading);
        Run("mods settings " + Retubed.Quote(id), false, null, (code, res) =>
        {
            IDictionary s = res != null && res.Contains("settings") ? res["settings"] as IDictionary : null;
            if (!Get(res, "ok", false) || s == null)
            {
                modsView.Busy(false);
                modsView.Say(Join(Lines(res), ModsText.Failed));
                Shot("mods");
                if (auto.Count > 0) Post(AutoStep);
                return;
            }
            modsView.Busy(false, "");
            settingsView.Fill(s);
            modsView.Visible = false;
            settingsView.Bounds = new Rectangle(0, 0, S(W), S(ModsView.H));
            settingsView.Visible = true;
            page = "modsettings";
            Shot("mods_settings");
            if (auto.Count > 0) Post(AutoStep);
        });
    }

    // Save on the Settings view: the values that changed are written in place; back to the Mods page when it worked,
    // else the reason under the buttons. Many changes go through a file (a command line has a length limit).
    void SettingsSave(string id, List<string[]> changed)
    {
        if (task != null) return;
        string blob = Convert.ToBase64String(Encoding.UTF8.GetBytes(new JavaScriptSerializer().Serialize(changed)));
        string arg = blob;
        if (blob.Length > 16000)
        {
            string file = Path.Combine(data, "mods", "settings_changes.tmp");
            try { Directory.CreateDirectory(Path.GetDirectoryName(file)); File.WriteAllText(file, blob); arg = "@" + file; }
            catch (Exception e) { settingsView.Say(e.Message, true); return; }
        }
        settingsView.Busy(true);
        Run("mods settings " + Retubed.Quote(id) + " " + Retubed.Quote(arg), false, null, (code, res) =>
        {
            if (Get(res, "ok", false) && res.Contains("items")) { ShowModsWith(res, id, Join(Lines(res), "")); return; }
            settingsView.Busy(false);
            settingsView.Say(Join(Lines(res), ModsText.Failed), true);
            Shot("mods_settings_refused");
            if (auto.Count > 0) Post(AutoStep);
        });
    }

    // Cancel: back to the Mods page, nothing changed
    void SettingsCancel()
    {
        ModsShown();
        modsView.Say("");
        Shot("mods");
        if (auto.Count > 0) Post(AutoStep);
    }

    // tests, on the Settings view: set=KEY=VALUE, defaults, save, cancel (back too) -> true when the step was taken
    bool SettingsAuto(string t)
    {
        if (t == "back") t = "cancel";
        if (t == "save" || t == "cancel") { auto.Dequeue(); settingsView.Auto(t); return true; }
        if (t == "defaults" || t.StartsWith("set="))
        {
            auto.Dequeue();
            if (!settingsView.Auto(t)) { Log("Not a setting on this page: " + t); Shot("mods_settings_missing"); }
            else Shot(t == "defaults" ? "mods_settings_defaults" : "mods_settings_set");
            Post(AutoStep);
            return true;
        }
        return false;
    }

    // the switch: on downloads BepInEx the first time (the progress page, as before); off is quick
    void ModsSwitch(bool on)
    {
        if (task != null) return;
        if (!on)
        {
            modsView.Busy(true, "");
            Run("mods off", false, null, (code, res) => ShowModsWith(res, null, Quiet(res)));
            return;
        }
        ShowMain();
        Work("mods", ModsText.OnTitle, ModsText.OnText);
        Run("mods on", false, OnEvent, (code, res) =>
        {
            if (stopping) { ModsPage(); return; }
            if (!Get(res, "ok", false))
            {
                if (res != null && st != null && res.Contains("mods") && res["mods"] != null) st["mods"] = res["mods"];
                Message(ModsText.OnFailedTitle, Join(Lines(res), ModsText.Failed), new Act("ok", ModsText.Ok, ModsPage, true));
                return;
            }
            ShowModsWith(res, null, "");
        });
    }

    void BrowseMods()
    {
        if (task != null) return;
        using (var d = new OpenFileDialog
        {
            Title = ModsText.DialogTitle, Multiselect = true, CheckFileExists = true, Filter = ModsText.DialogFilter,
        })
        {
            if (d.ShowDialog(this) != DialogResult.OK) return;
            ModsInstall(d.FileNames);
        }
    }

    void ModsInstall(string[] files)
    {
        if (task != null || files == null || files.Length == 0) return;
        var args = new StringBuilder("mods install");
        foreach (string f in files) args.Append(' ').Append(Retubed.Quote(f));
        ShowMain();
        Work("modsinstall", files.Length == 1 ? ModsText.InstallingOne : string.Format(ModsText.InstallingMany, files.Length), "");
        Run(args.ToString(), false, OnEvent, (code, res) =>
        {
            if (stopping) { ModsPage(); return; }
            List<string> lines = Lines(res), ids = Lines(res, "installed");
            string first = ids.Count > 0 ? ids[0] : null;
            if (Get(res, "ok", false)) { ShowModsWith(res, first, Join(lines, ""), InstallSummary(res, ids, lines)); return; }
            if (res != null && st != null && res.Contains("mods") && res["mods"] != null) st["mods"] = res["mods"];
            Message(ids.Count > 0 ? ModsText.NotEverything : ModsText.NothingInstalled, Join(lines, ModsText.Failed),
                    new Act("ok", ModsText.Ok, () => ShowModsWith(res, first, Join(lines, ""), InstallSummary(res, ids, lines)), true));
        });
    }

    // the one line under the Mods page's buttons after an install: the line itself when there is one, else how many
    // were installed (by name when few) and how many were not; every line is in its tooltip and in Details
    static string InstallSummary(IDictionary res, List<string> ids, List<string> lines)
    {
        if (lines.Count <= 1) return null;
        var names = new List<string>();
        var items = res != null && res.Contains("items") ? res["items"] as IEnumerable : null;
        foreach (string id in ids)
            if (items != null)
                foreach (object o in items)
                {
                    var d = o as IDictionary;
                    if (d != null && Get(d, "id", "") == id) { names.Add(Get(d, "name", id)); break; }
                }
        int refused = Get(res, "refused", 0);                  // gui.py counts the files it did not install
        string done = names.Count == 0 ? ModsText.SummaryNone
                    : names.Count <= 3 ? string.Format(ModsText.SummaryNames, string.Join(", ", names.ToArray()))
                    : string.Format(ModsText.SummaryCount, names.Count);
        return done + (refused == 1 ? ModsText.SummaryRefusedOne : refused > 1 ? string.Format(ModsText.SummaryRefused, refused) : "");
    }

    // Update (id) or Update all (null): on the progress page, then back to the list with what was done
    void ModsUpdate(string id)
    {
        if (task != null) return;
        ModItem it = id == null ? null : modsView.Find(id);
        ShowMain();
        Work("modsupdate", id == null ? ModsText.UpdatingMany : ModsText.UpdatingOne, "");
        Run("mods update " + (id == null ? "all" : Retubed.Quote(id)), false, OnEvent, (code, res) =>
        {
            if (stopping) { ModsPage(); return; }
            ShowModsWith(res, it != null ? it.Id : null, Join(Lines(res), ""));
        });
    }

    // Undo update: the version the last update replaced, back (quick, on the page)
    void ModsUndo(string id)
    {
        if (task != null) return;
        modsView.Busy(true, "");
        Run("mods undo " + Retubed.Quote(id), false, null, (code, res) => ShowModsWith(res, id, Join(Lines(res), "")));
    }

    // "Update mods automatically", when the window opens: the progress page, then the main page says what was updated
    void ModsAutoUpdate()
    {
        Work("modsupdate", ModsText.UpdatingMany, "");
        Run("mods autoupdate", false, OnEvent, (code, res) =>
        {
            if (res != null && st != null && res.Contains("mods") && res["mods"] != null) st["mods"] = res["mods"];
            List<string> done = Lines(res, "updated");
            if (done.Count > 0)
            {
                string names = done.Count <= 2 ? string.Join(ModsText.And, done.ToArray())
                             : string.Join(ModsText.ListComma, done.GetRange(0, done.Count - 1).ToArray()) + ModsText.ListLast + done[done.Count - 1];
                notes.Add(string.Format(ModsText.AutoUpdated, names));
            }
            Reload();
        });
    }

    // ---- the mod list (Mod browser on the Mods page; BrowseView in ModsView.cs; gui.py mods browse): in place of the Mods
    // page, at its size. Opening it and Refresh read the list (that is the player asking to look); Install runs on the
    // progress page and comes back to the list, with what was said in the line under its buttons
    void BrowseShown()
    {
        main.Visible = false;
        ClientSize = new Size(S(W), S(ModsView.H));
        browseView.Bounds = new Rectangle(0, 0, S(W), S(ModsView.H));
        if (!automated)
        {
            Rectangle area = Screen.FromControl(this).WorkingArea;
            Location = new Point(Math.Max(area.Left, Math.Min(Left, area.Right - Width)), Math.Max(area.Top, Math.Min(Top, area.Bottom - Height)));
        }
        modsView.Visible = false;
        settingsView.Visible = false;
        browseView.Visible = true;
        acts.Clear();
        AcceptButton = null;
        canOptions = false;
        page = "modbrowse";
    }

    void BrowseOpen()
    {
        if (task != null || playing || st == null) return;
        BrowseShown();
        browseView.Busy(true, ModsText.Loading);
        Run("mods browse", false, null, (code, res) => ShowBrowseWith(res, null, null));
    }

    // back on the list with a command's result: the list, a mod selected, what was said in the line at the bottom (null:
    // what the list itself says, such as the game running)
    void ShowBrowseWith(IDictionary res, string select, string said, string summary = null)
    {
        if (res != null && st != null && res.Contains("mods") && res["mods"] != null) st["mods"] = res["mods"];
        BrowseShown();
        browseView.Fill(res, select);
        browseView.Busy(false);
        if (said == null) said = res != null && res.Contains("browse") ? browseView.Note : Join(Lines(res), ModsText.Failed);
        browseView.Say(said, summary);
        Shot("modbrowse");
        if (auto.Count > 0) Post(AutoStep);
    }

    void BrowseInstall(string id)
    {
        if (task != null) return;
        BrowseItem it = browseView.Find(id);
        ShowMain();
        Work("modsinstall", it != null && it.Action == "update" ? ModsText.UpdatingOne : ModsText.InstallingOne, "");
        Run("mods browse install " + Retubed.Quote(id), false, OnEvent, (code, res) =>
        {
            if (stopping || res == null) { BrowseOpen(); return; }
            List<string> lines = Lines(res), ids = Lines(res, "installed");
            ShowBrowseWith(res, id, Join(lines, ""), InstallSummary(res, ids, lines));
        });
    }

    // Back: the Mods page, its list read again (it shows what was installed)
    void LeaveBrowse()
    {
        if (task != null) return;
        ModsPage();
    }

    // tests, on the mod list: true when the step was taken (or is under way)
    bool BrowseAuto(string t)
    {
        if (t == "back") { auto.Dequeue(); LeaveBrowse(); return true; }
        if (t == "refresh") { auto.Dequeue(); BrowseOpen(); return true; }
        if (t.StartsWith("search="))
        {
            auto.Dequeue();
            browseView.SearchFor(t.Substring(7).Replace("%3B", ";"));
            Shot("modbrowse_search");
            Post(AutoStep);
            return true;
        }
        if (t.StartsWith("select=") || t == "install" || t.StartsWith("install="))
        {
            auto.Dequeue();
            string id = t.IndexOf('=') >= 0 ? t.Substring(t.IndexOf('=') + 1) : null;
            if (id != null && !browseView.Select(id))
            {
                Log("No mod with the id " + id + " in the mod list.");
                browseView.Say(string.Format(ModsText.NoSuchMod, id));
                Shot("modbrowse_missing");
                Post(AutoStep);
                return true;
            }
            if (t.StartsWith("select=")) { Post(AutoStep); return true; }
            BrowseItem it = browseView.Current;
            if (it == null || it.Action.Length == 0 || browseView.Note.Length > 0)
            {
                Log("Nothing to install in the mod list: " + t);
                Shot("modbrowse_cannot_install");
                Post(AutoStep);
                return true;
            }
            BrowseInstall(it.Id);
            return true;
        }
        return false;
    }

    // Uninstall: asked first, on a page of its own
    void AskUninstall(string id)
    {
        if (task != null) return;
        ModItem it = modsView.Find(id);
        if (it == null) return;
        var said = new List<string>();
        if (it.Shares.Count > 0)
            said.Add(string.Format(it.ShareCount == 1 ? ModsText.UninstallSharesOne : ModsText.UninstallSharesMany, it.SharesText()));
        if (it.NeededBy.Count > 0) said.Add(it.NeededText());                 // other mods that are on need it
        string text = string.Join(" ", said.ToArray());
        ShowMain();
        Page("message", string.Format(ModsText.UninstallTitle, it.Name), text,
                new Act("confirm", ModsText.UninstallYes, () =>
                {
                    string drop = chkKeep.Visible && !chkKeep.Checked ? " --drop-settings" : "";
                    Page("looking", string.Format(ModsText.Uninstalling, it.Name), "");
                    Run("mods uninstall " + Retubed.Quote(it.Id) + drop, false, null, (code, res) => ShowModsWith(res, null, Quiet(res)));
                }, true),
                new Act("cancel", ModsText.Cancel, () => { ModsShown(); Shot("mods"); if (auto.Count > 0) Post(AutoStep); }));
        // a BepInEx mod with a settings file: "Keep settings", checked, under the text (unticked, the file goes too)
        if (it.Kind == "bepinex" && it.HasSettings)
        {
            // under the text as it wraps (two sentences can take three lines), never into the buttons
            int lines = text.Length == 0 ? 0 : TextRenderer.MeasureText(text, body.Font, new Size(body.Width, int.MaxValue),
                                                                          TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix).Height;
            int top = text.Length > 0 ? Math.Min(250, Math.Max(190, 142 + (int)Math.Ceiling(lines / scale) + 10)) : 142;
            body.Height = S(top - 142);
            chkKeep.Top = S(top);
            chkKeep.Visible = chkKeep.Checked = true;
        }
        Entered();
    }

    void OpenMods()
    {
        string dir = Get(Sub(st, "mods"), "root", Path.Combine(data, "mods"));
        try { Directory.CreateDirectory(dir); } catch (Exception) { }
        Open(dir);
    }

    // before Play: the Quest mods that were turned on or changed are compiled for this game build
    void PrepareMods(Action then)
    {
        Work("prepare", ModsText.PrepareTitle, ModsText.PrepareText);
        Run("mods prepare", false, OnEvent, (code, res) =>
        {
            if (res != null && st != null && res.Contains("mods") && res["mods"] != null) st["mods"] = res["mods"];
            if (stopping) { Reload(); return; }
            if (Get(res, "ok", false)) { then(); return; }
            Message(ModsText.PrepareFailedTitle, Join(Lines(res), ModsText.Failed),
                    new Act("playanyway", ModsText.PlayAnyway, then, true), new Act("mods", ModsText.ModsButton, ModsPage),
                    new Act("back", ModsText.BackButton, Reload));
        });
    }

    // files dropped on the main page (or on the program) that are zips or mods: a RETUBED release is an update, as
    // before; mods are offered to the Mods page; anything else is said
    void WhatDropped(string[] files)
    {
        var args = new StringBuilder("mods kind");
        foreach (string f in files) args.Append(' ').Append(Retubed.Quote(f));
        Page("looking", ModsText.LookingFiles, "");
        Run(args.ToString(), false, null, (code, res) =>
        {
            var kinds = new List<string>();
            var texts = new List<string>();
            var list = res != null && res.Contains("files") ? res["files"] as IEnumerable : null;
            if (list != null)
                foreach (object o in list)
                {
                    var d = o as IDictionary;
                    kinds.Add(Get(d, "kind", "other"));
                    texts.Add(Get(d, "text", ""));
                }
            if (kinds.Count != files.Length)
            {
                // not looked at (an older converter): a single zip is an update, as it always was
                if (files.Length == 1 && files[0].EndsWith(".zip", StringComparison.OrdinalIgnoreCase)) StartUpdate(files[0]);
                else Route();
                return;
            }
            if (files.Length == 1 && kinds[0] == "release") { StartUpdate(files[0]); return; }
            if (kinds.TrueForAll(k => k == "bepinex" || k == "quest"))
            {
                string[] paths = files;
                Message(files.Length == 1 ? ModsText.IsModTitle : ModsText.AreModsTitle, Join(texts, ""),
                        new Act("install", ModsText.InstallOnPage, () => ModsPage(() => ModsInstall(paths)), true),
                        new Act("cancel", ModsText.Cancel, Route));
                return;
            }
            Message(ModsText.NotUpdateTitle, Join(texts, "") + "\n" + ModsText.NotUpdateText,
                    new Act("ok", ModsText.Ok, Route, true), new Act("mods", ModsText.ModsButton, () => ModsPage()));
        });
    }

    // tests, on the Mods page: true when the step was taken (or is under way)
    bool ModsAuto(string t)
    {
        if (t == "mods" || t == "nomods")
        {
            auto.Dequeue();
            if (Get(Sub(st, "mods"), "on", false) == (t == "mods")) { Post(AutoStep); return true; }
            ModsSwitch(t == "mods");
            return true;
        }
        if (t.StartsWith("install=")) { auto.Dequeue(); ModsInstall(t.Substring(8).Split('|')); return true; }
        if (t.StartsWith("search="))
        {
            auto.Dequeue();
            modsView.SearchFor(t.Substring(7).Replace("%3B", ";"));
            Shot("mods_search");
            Post(AutoStep);
            return true;
        }
        if (t.StartsWith("toggle=") || t.StartsWith("select=") || t.StartsWith("uninstall="))
        {
            auto.Dequeue();
            string id = t.Substring(t.IndexOf('=') + 1);
            ModItem it = modsView.Find(id);
            if (it == null) { Log("No mod with the id " + id + " on the Mods page."); modsView.Say(string.Format(ModsText.NoSuchMod, id)); Shot("mods_missing"); Post(AutoStep); return true; }
            if (t.StartsWith("select=")) { modsView.Select(it.Id); Post(AutoStep); return true; }
            modsView.Select(it.Id);
            if (t.StartsWith("toggle=")) ModsToggle(it.Id, !it.Enabled);
            else AskUninstall(it.Id);
            return true;
        }
        // move=ID,up|down   option=ID,OPTION,on|off   (the mod is selected first, so the picture shows it)
        if (t.StartsWith("move=") || t.StartsWith("option="))
        {
            auto.Dequeue();
            string[] w = t.Substring(t.IndexOf('=') + 1).Split(',');
            ModItem it = w.Length >= 2 ? modsView.Find(w[0]) : null;
            if (it == null || (t.StartsWith("option=") && w.Length != 3))
            {
                Log("Not a step for the Mods page: " + t);
                modsView.Say(string.Format(ModsText.NoSuchMod, w[0]));
                Shot("mods_missing");
                Post(AutoStep);
                return true;
            }
            modsView.Select(it.Id);
            if (t.StartsWith("move=")) ModsMove(it.Id, w[1] == "up" ? "up" : "down");
            else ModsOption(it.Id, w[1], w[2] == "on");
            return true;
        }
        // console=on|off: the Console window box; settings=ID: that plugin's Settings view (its own steps: SettingsAuto)
        if (t.StartsWith("console=")) { auto.Dequeue(); ModsConsole(t.Substring(8) == "on"); return true; }
        if (t.StartsWith("settings="))
        {
            auto.Dequeue();
            string id = t.Substring(9);
            ModItem it = modsView.Find(id);
            if (it == null) { Log("No mod with the id " + id + " on the Mods page."); modsView.Say(string.Format(ModsText.NoSuchMod, id)); Shot("mods_missing"); Post(AutoStep); return true; }
            modsView.Select(it.Id);
            ModsSettings(it.Id);
            return true;
        }
        // prepare: the Quest mods prepared now, as Play does first (its progress page), then back here: what the compile
        // said (who wins, warnings) shows on the rows
        if (t == "prepare") { auto.Dequeue(); PrepareMods(() => ModsPage()); return true; }
        if (t == "back") { auto.Dequeue(); LeaveMods(); return true; }
        if (t == "browse") { auto.Dequeue(); BrowseOpen(); return true; }           // the mod list (its steps: BrowseAuto)
        // updates: wait until the background look for mod updates has ended and the page shows what it found (a
        // minute at most), then a picture
        if (t == "updates")
        {
            if (updatesWait == DateTime.MinValue) updatesWait = DateTime.UtcNow;
            bool settled = !UpdatesLooking() && UpdatesStamp() == modsStamp;
            if (!settled && (DateTime.UtcNow - updatesWait).TotalSeconds < 60) return true;     // ModsTick comes back
            auto.Dequeue();
            updatesWait = DateTime.MinValue;
            if (!settled) Log("The look for mod updates did not end within a minute.");
            Shot("mods_updates");
            Post(AutoStep);
            return true;
        }
        // update=ID, updateall, undo=ID, notes=ID (the notes of its update shown, with a picture)
        if (t == "updateall") { auto.Dequeue(); ModsUpdate(null); return true; }
        if (t.StartsWith("update=") || t.StartsWith("undo=") || t.StartsWith("notes="))
        {
            auto.Dequeue();
            string id = t.Substring(t.IndexOf('=') + 1);
            ModItem it = modsView.Find(id);
            if (it == null) { Log("No mod with the id " + id + " on the Mods page."); modsView.Say(string.Format(ModsText.NoSuchMod, id)); Shot("mods_missing"); Post(AutoStep); return true; }
            modsView.Select(it.Id);
            if (t.StartsWith("update=")) ModsUpdate(it.Id);
            else if (t.StartsWith("undo=")) ModsUndo(it.Id);
            else { modsView.Notes(); Post(AutoStep); }
            return true;
        }
        return false;
    }

    // Options > "Look for the pre-order pack": for someone who has it now but had not when the game was set up
    void LookForAddons()
    {
        if (task != null) return;
        Work("looking", LauncherText.LookingDlc, LauncherText.LookingDlcText);
        Run("addons", true, OnEvent, (code, res) => { if (stopping) { Reload(); return; } if (Busy(res, LookForAddons)) return; AddonsResult(res); });
    }

    // the gray "Browse this PC...": the pack's own file, chosen by hand (footlong.preorder_meta.hdog and nothing else)
    void BrowseAddon()
    {
        if (task != null) return;
        using (var d = new OpenFileDialog
        {
            Title = LauncherText.DlcDialog, Filter = LauncherText.DlcFilter,
            FileName = "footlong.preorder_meta.hdog", CheckFileExists = true,
        })
        {
            if (d.ShowDialog(this) != DialogResult.OK) return;
            PickAddon(d.FileName);
        }
    }

    void PickAddon(string path)
    {
        // before the game is built (the first pages, or the file dropped on the program then): the first page says it
        // is included, and the build takes it along
        bool setup = page == "welcome" || page == "stale" || !Get(st, "built", false);
        if (page == "welcome" || page == "stale") Remember();
        Action then = afterAddon;
        Page("looking", LauncherText.LookingFile, "");
        Run("addons --file " + Retubed.Quote(path), false, OnEvent, (code, res) =>
        {
            if (Busy(res, () => PickAddon(path))) return;
            if (setup && Get(res, "ok", false)) { if (then != null) then(); else Reload(); return; }       // that page says it is included
            AddonsResult(res);
        });
    }

    void ShowBrowse()
    {
        lnkBrowse.Text = LauncherText.Browse;
        lnkBrowse.Top = S(264);                 // above the buttons
        lnkBrowse.Visible = true;
        lnkBrowse.BringToFront();
    }

    void AddonsResult(IDictionary res)
    {
        var back = new Act("ok", LauncherText.Ok, Route, true);
        List<string> have = Lines(res, "have");
        string where = Join(Lines(res), "");
        if (!Get(res, "ok", false))
        {
            Message(LauncherText.DidNotWork, Join(Lines(res), LauncherText.Failed), back);
            ShowBrowse();
        }
        else if (Get(res, "rebuild", false) && have.Count > 0)
            Message(LauncherText.DlcFoundTitle, LauncherText.DlcFoundText,
                    new Act("build", LauncherText.AddNow, StartBuild, true), new Act("later", LauncherText.Later, Route));
        else if (have.Count > 0)
            Message(LauncherText.DlcInGame, "", back);
        else
        {
            Message(LauncherText.NoDlcTitle, where + "\n" + LauncherText.NoDlcText,
                    new Act("addons", LauncherText.LookAgain, LookForAddons, true), new Act("back", LauncherText.Back, Route));
            ShowBrowse();
        }
    }

    // ---------------------------------------------------------------------------------- another build of the game
    // The small link under a "wrong build" message. It asks once, in a window of its own, and only the sentence typed
    // exactly lets the build go on with the check bypassed (gui.py --any-build -> rl_build.py --any-build).
    // (The sentence: LauncherText.Sentence.)

    void OfferAnyway(Action retry)
    {
        afterAnyway = retry;
        lnkAnyway.Top = S(266);                 // above the buttons
        lnkAnyway.Visible = true;
        lnkAnyway.BringToFront();               // the page's text box reaches down to here: the link goes over it
        if (shots != null) Shot("anyway_link");
    }

    void AskAnyway()
    {
        if (task != null) return;
        if (!AnywayDialog(null)) return;
        anyBuild = true;
        Log("Checksum bypass activated. Unsupported from here on.");
        if (afterAnyway != null) afterAnyway();
    }

    // "" when the sentence is typed exactly; else "error: capitalization, punctuation, spelling" (the ones that apply)
    public static string SentenceErrors(string typed)
    {
        if (typed == LauncherText.Sentence) return "";
        Func<string, string> marks = t => { var sb = new StringBuilder(); foreach (char c in t) if (!char.IsLetter(c) && c != ' ') sb.Append(c); return sb.ToString(); };
        Func<string, string> words = t => { var sb = new StringBuilder(); foreach (char c in t) if (char.IsLetter(c) || c == ' ') sb.Append(c); return sb.ToString(); };
        Func<string, string> caps = t => { var sb = new StringBuilder(); foreach (char c in t) if (char.IsUpper(c)) sb.Append(c); return sb.ToString(); };
        var errors = new List<string>();
        bool spelling = words(typed).ToLowerInvariant() != words(LauncherText.Sentence).ToLowerInvariant();
        // the letters match apart from their case, or the capital letters are not the sentence's (Y, I, I)
        if (spelling ? caps(typed) != caps(LauncherText.Sentence) : words(typed) != words(LauncherText.Sentence)) errors.Add(LauncherText.ErrCaps);
        if (marks(typed) != marks(LauncherText.Sentence)) errors.Add(LauncherText.ErrMarks);
        if (spelling) errors.Add(LauncherText.ErrSpelling);
        if (errors.Count == 0) errors.Add(LauncherText.ErrSpelling);          // differs in a way none of the three names
        return string.Format(LauncherText.AnywayError, string.Join(", ", errors.ToArray()));
    }

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, string lParam);

    [DllImport("user32.dll")]
    static extern bool PrintWindow(IntPtr hWnd, IntPtr hdc, int flags);

    // tests: typed != null fills the box and presses Confirm by itself (and a picture of the window is saved)
    bool AnywayDialog(string typed)
    {
        using (var d = new Form
        {
            Text = LauncherText.Title, BackColor = Bg, ForeColor = Ink, FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false, MinimizeBox = false,
            StartPosition = FormStartPosition.CenterParent, ClientSize = new Size(S(520), S(290)), Font = new Font("Segoe UI", 9.5f), ShowInTaskbar = false,
            AutoScaleMode = AutoScaleMode.None, Icon = Icon, ShowIcon = Icon != null,
        })
        {
            var text = new Label
            {
                Text = LauncherText.AnywayText,
                Bounds = new Rectangle(S(24), S(20), S(472), S(84)), ForeColor = Ink, Font = new Font("Segoe UI", 10.5f),
            };
            var box = new TextBox { Bounds = new Rectangle(S(24), S(112), S(472), S(26)), BackColor = Color.FromArgb(34, 34, 34), ForeColor = Ink, BorderStyle = BorderStyle.FixedSingle, Font = new Font("Segoe UI", 10.5f) };
            var hint = new Label { Text = string.Format(LauncherText.AnywayHint, LauncherText.Sentence), Bounds = new Rectangle(S(24), S(144), S(472), S(20)), ForeColor = Dim };
            var error = new Label { Text = "", Bounds = new Rectangle(S(24), S(168), S(472), S(20)), ForeColor = Color.FromArgb(235, 100, 100), Font = new Font("Segoe UI", 9f) };
            Func<string, int, bool, Button> button = (label, x, primary) => new Button
            {
                Text = label, FlatStyle = FlatStyle.Flat, BackColor = primary ? Accent : Panel_, ForeColor = primary ? OnAccent : Ink,
                Font = new Font("Segoe UI Semibold", 9.5f), Height = S(38), Top = S(228), Left = S(x), UseVisualStyleBackColor = false, Cursor = Cursors.Hand,
                Width = TextRenderer.MeasureText(label, new Font("Segoe UI Semibold", 9.5f)).Width + S(34),
            };
            Button scared = button(LauncherText.AnywayScared, 24, true), confirm = button(LauncherText.AnywayConfirm, 0, false);
            confirm.Left = scared.Right + S(10);
            scared.FlatAppearance.BorderSize = 0;
            confirm.FlatAppearance.BorderColor = Edge;
            bool ok = false;
            Action check = () =>
            {
                string e = SentenceErrors(box.Text);
                if (e.Length == 0) { ok = true; d.Close(); return; }
                error.Text = e;                                  // shown only now: after Enter or Confirm
            };
            confirm.Click += (s, e) => check();
            scared.Click += (s, e) => d.Close();
            box.KeyDown += (s, e) => { if (e.KeyCode == Keys.Enter) { e.SuppressKeyPress = true; check(); } };
            d.Controls.AddRange(new Control[] { text, box, hint, error, scared, confirm });
            d.CancelButton = scared;
            d.Shown += (s, e) =>
            {
                SendMessage(box.Handle, 0x1501, (IntPtr)1, LauncherText.Sentence);        // EM_SETCUEBANNER: the hint inside the empty box
                box.Focus();
                if (typed == null) return;
                box.Text = typed;
                check();
                if (shots != null)
                    try
                    {
                        Directory.CreateDirectory(shots);
                        using (var bmp = new Bitmap(d.Width, d.Height))
                        {
                            d.DrawToBitmap(bmp, new Rectangle(0, 0, d.Width, d.Height));
                            bmp.Save(Path.Combine(shots, (++shotCount).ToString("00") + "_anyway.png"), ImageFormat.Png);
                        }
                    }
                    catch (Exception) { }
                if (!ok) d.Close();
            };
            d.ShowDialog(this);
            return ok;
        }
    }

    // Options > "Zip my logs...": one zip of the last play sessions' logs, to send with a report. The save window
    // opens at once; the page after it says what the zip holds (and warns when sessions had to be left out).
    void SaveLogs()
    {
        string path;
        using (var d = new SaveFileDialog
        {
            Title = LauncherText.SaveLogsAs, Filter = LauncherText.ZipFilter, DefaultExt = "zip", OverwritePrompt = true,
            FileName = "RETUBED-logs-" + DateTime.Now.ToString("yyyyMMdd-HHmm") + ".zip",
            InitialDirectory = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),
        })
        {
            if (d.ShowDialog(this) != DialogResult.OK) return;
            path = d.FileName;
        }
        SaveLogsTo(path);
    }

    void SaveLogsTo(string path)
    {
        Page("looking", LauncherText.Zipping, "");
        Run("logs --out " + Retubed.Quote(path), false, OnEvent, (code, res) =>
        {
            if (!Get(res, "ok", false)) { Message(LauncherText.NotZipped, Join(Lines(res), LauncherText.Failed), new Act("ok", LauncherText.Ok, Options, true)); return; }
            string made = Get(res, "path", path);
            int kept = Get(res, "sessions", 0), dropped = Get(res, "dropped", 0), found = Get(res, "found", 0);
            string text = string.Format(LauncherText.ZipFile, made, (Get(res, "size", 0L) / 1e6).ToString("0.0", System.Globalization.CultureInfo.InvariantCulture)) + "\n"
                          + (found == 0 ? LauncherText.NoSessions : kept == 1 ? LauncherText.SessionsOne : string.Format(LauncherText.Sessions, kept));
            if (Get(res, "trimmed", false)) text += "\n" + LauncherText.Trimmed;
            if (dropped > 0)
                text += "\n" + string.Format(LauncherText.Dropped, kept, found, Get(res, "limit_mb", 20), dropped);
            Message(LauncherText.ZippedTitle, text,
                    new Act("show", LauncherText.ShowInFolder, () => { try { Process.Start("explorer.exe", "/select,\"" + made + "\""); } catch (Exception) { } }, true),
                    new Act("ok", LauncherText.Ok, Options));
        });
    }

    void SetUpdates(bool on)
    {
        if (task != null) return;
        Run("set --updates " + (on ? "on" : "off"), false, null, (code, res) =>
        {
            IDictionary u = Sub(st, "updates");
            if (u != null) { u["on"] = Get(res, "on", on); u["asked"] = true; if (!on) u["offer"] = null; }
        });
    }

    // "Updates last checked: today at 7:40 PM." (the release page was last read then, by itself or with the button)
    string LastChecked()
    {
        IDictionary u = Sub(st, "updates");
        double t = Get(u, "last_check", 0.0);
        string auto = Get(u, "on", false) ? "" : " " + LauncherText.AutoOff;
        if (t <= 0) return LauncherText.NeverChecked + auto;
        DateTime when = new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc).AddSeconds(t).ToLocalTime(), today = DateTime.Now.Date;
        var us = System.Globalization.CultureInfo.GetCultureInfo("en-US");
        string day = when.Date == today ? LauncherText.LastToday : when.Date == today.AddDays(-1) ? LauncherText.LastYesterday : when.ToString("MMMM d, yyyy", us);
        return string.Format(LauncherText.LastChecked, day, when.ToString("h:mm tt", us)) + auto;
    }

    void CheckNow()
    {
        if (task != null) return;
        Page("looking", LauncherText.LookingNewer, "");
        Run("check", false, null, (code, res) =>
        {
            if (!Get(res, "ok", false)) { Message(LauncherText.NoReleasePage, Join(Lines(res), ""), new Act("ok", LauncherText.Ok, Route, true)); return; }
            IDictionary offer = Sub(res, "offer"), u = Sub(st, "updates");
            if (u != null) { u["offer"] = offer; u["last_check"] = Get(res, "last_check", 0.0); }
            if (offer == null) Message(LauncherText.NoNewer, Join(Lines(res), LauncherText.Newest) + "\n" + LastChecked(), new Act("ok", LauncherText.Ok, Route, true));
            else { offerShown = false; Route(); }       // found by hand: said again, also after Later
        });
    }

    void OpenLogs()
    {
        string dir = Get(st, "logs", Path.Combine(data, "logs"));
        try { Directory.CreateDirectory(dir); } catch (Exception) { }
        Open(dir);
    }

    void Open(string path)
    {
        if (string.IsNullOrEmpty(path)) return;
        try { Process.Start(new ProcessStartInfo(path) { UseShellExecute = true }); }
        catch (Exception e) { MessageBox.Show(this, string.Format(LauncherText.CannotOpen, path, e.Message), LauncherText.Title); }
    }

    // the Saves page takes the whole window, which grows to hold its two rows of cards (smaller on a small screen)
    void Saves()
    {
        if (task != null || playing || st == null) return;
        Rectangle area = Screen.FromControl(this).WorkingArea;
        int frameW = Width - ClientSize.Width, frameH = Height - ClientSize.Height;
        float zoom = Math.Min(scale, Math.Min((area.Width - frameW - 8) / SavesView.W, (area.Height - frameH - 8) / SavesView.H));
        saves.Zoom = zoom;
        main.Visible = false;
        ClientSize = new Size((int)(SavesView.W * zoom), (int)(SavesView.H * zoom));
        saves.Bounds = new Rectangle(0, 0, ClientSize.Width, ClientSize.Height);
        if (!automated) Location = new Point(Math.Max(area.Left, Math.Min(Left, area.Right - Width)), Math.Max(area.Top, Math.Min(Top, area.Bottom - Height)));
        acts.Clear();
        AcceptButton = null;
        page = "saves";
        saves.Visible = true;
        saves.Open();
        Shot(page);
    }

    void LeaveSaves()
    {
        saves.Visible = false;
        ClientSize = new Size(S(W), S(details ? H + LogH : H));
        main.Visible = true;
        Route();
    }

    void ToggleDetails()
    {
        details = !details;
        log.Visible = details;
        ClientSize = new Size(S(W), S(details ? H + LogH : H));
        if (details) { log.SelectionStart = log.TextLength; log.ScrollToCaret(); }
    }

    // ------------------------------------------------------------------------------------------------ running things
    // one gui.py command. tree: it starts other programs (the build, adb), which end with it when it is stopped
    void Run(string args, bool tree, Action<IDictionary> onEvent, Action<int, IDictionary> done)
    {
        if (!File.Exists(python) || !File.Exists(script))
        {
            Message(LauncherText.Incomplete, string.Format(LauncherText.Missing, File.Exists(python) ? script : python));
            return;
        }
        var psi = new ProcessStartInfo(python, "-E -s " + Retubed.Quote(script) + " " + args + " --data " + Retubed.Quote(data))
        {
            UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = here,
            RedirectStandardOutput = true, RedirectStandardError = true, RedirectStandardInput = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
        };
        psi.EnvironmentVariables.Remove("RECOMPLAUNCHER");
        psi.EnvironmentVariables.Remove("RECOMPLAUNCHER_DATA");
        psi.EnvironmentVariables["RETUBED_LANG"] = Lang.Current;        // gui.py shows the window's language (lang.py)
        Process p;
        try { p = Process.Start(psi); }
        catch (Exception e) { Message(LauncherText.NoStatusTitle, string.Format(LauncherText.NoPython, e.Message)); return; }
        try { p.StandardInput.Close(); } catch (Exception) { }      // it can never wait for an answer from here
        if (tree) Hold(p);
        task = p;
        stopping = false;
        Log("> " + args);
        new Thread(() =>
        {
            IDictionary res = null;
            var err = new StringBuilder();
            // a mods list can be long (the default limit is 2,097,152 characters; gui.py keeps it far below this one)
            var json = new JavaScriptSerializer { MaxJsonLength = 64 << 20 };
            int code = 13;
            try
            {
                p.ErrorDataReceived += (s, e) => { if (e.Data != null) lock (err) err.AppendLine(e.Data); };
                p.BeginErrorReadLine();
                string ln;
                while ((ln = p.StandardOutput.ReadLine()) != null)
                {
                    IDictionary d = null;
                    try { d = json.DeserializeObject(ln) as IDictionary; } catch (Exception) { }
                    if (d == null) { string raw = ln.Length > 2000 ? ln.Substring(0, 2000) + "..." : ln; Post(() => Log(raw)); continue; }
                    string kind = Get(d, "e", "");
                    if (kind == "result") { res = d; continue; }
                    Post(() =>
                    {
                        if (kind == "line" || kind == "note") Log(Get(d, "text", ""));
                        if (onEvent != null) onEvent(d);
                    });
                }
                p.WaitForExit();
                code = p.ExitCode;
            }
            catch (Exception) { }
            Post(() =>
            {
                string e = err.ToString().Trim();
                if (e.Length > 0) Log(e);
                if (res == null && e.Length > 0 && !stopping)
                {
                    string[] parts = e.Split('\n');
                    res = new Dictionary<string, object> { { "ok", false }, { "lines", new object[] { parts[parts.Length - 1].Trim() } } };
                }
                task = null;
                Release(false);
                try { p.Dispose(); } catch (Exception) { }
                done(code, res);
            });
        }) { IsBackground = true }.Start();
    }

    void Hold(Process p)
    {
        try
        {
            job = CreateJobObject(IntPtr.Zero, null);
            if (job == IntPtr.Zero) return;
            var info = new ExtendedLimits();
            info.Basic.LimitFlags = 0x2000;                 // JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            int size = Marshal.SizeOf(typeof(ExtendedLimits));
            IntPtr mem = Marshal.AllocHGlobal(size);
            try
            {
                Marshal.StructureToPtr(info, mem, false);
                SetInformationJobObject(job, 9, mem, (uint)size);       // JobObjectExtendedLimitInformation
            }
            finally { Marshal.FreeHGlobal(mem); }
            AssignProcessToJobObject(job, p.Handle);
        }
        catch (Exception) { }
    }

    void Release(bool kill)
    {
        if (job == IntPtr.Zero) return;
        if (kill) TerminateJobObject(job, 15);
        CloseHandle(job);
        job = IntPtr.Zero;
    }

    void StopTask()
    {
        if (task == null) return;
        stopping = true;
        Log("Stopped.");
        if (job != IntPtr.Zero) Release(true);
        else try { task.Kill(); } catch (Exception) { }
    }

    // ------------------------------------------------------------------------------------------------ the game
    void Play()
    {
        string exe = Path.Combine(app, "python", "pythonw.exe");
        string play = Path.Combine(app, "converter", "recomp", "release", "rl_play.py");
        if (!File.Exists(exe) || !File.Exists(play))
        {
            Message(LauncherText.Incomplete, string.Format(LauncherText.Missing, File.Exists(exe) ? play : exe));
            return;
        }
        var psi = new ProcessStartInfo(exe, Retubed.PlayArgs(play, Path.Combine(data, "game"), debugPlay))
        {
            UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = here,
            RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
        };
        psi.EnvironmentVariables.Remove("RECOMPLAUNCHER");
        psi.EnvironmentVariables.Remove("RECOMPLAUNCHER_DATA");
        // The game reads this only from its RETUBED online-services adapter.
        // Do not change Unity's platform identity or the normal game environment.
        psi.EnvironmentVariables["RETUBED_DATA"] = data;
        Process p;
        try { p = Process.Start(psi); }
        catch (Exception e) { Message(LauncherText.NotStarted, e.Message, new Act("ok", LauncherText.Ok, Route, true)); return; }
        playing = true;
        PlayingPage();
        Entered();
        var began = DateTime.UtcNow;
        var err = new StringBuilder();
        new Thread(() =>
        {
            int code = 1;
            try
            {
                // rl_play.py starts the game again when the PC VR app refused it as it began: one line under the text,
                // and the minute of "did not start" counts from that try
                p.OutputDataReceived += (s, e) =>
                {
                    int[] t = Retubed.PlayRetry(e.Data);
                    if (t != null) Post(() =>
                    {
                        began = DateTime.UtcNow;
                        if (playing && page == "playing")
                            body.Text = (debugPlay ? LauncherText.DebugText : LauncherText.RunningText) + "\n"
                                        + string.Format(LauncherText.StartingAgain, t[0], t[1]);
                    });
                };
                p.ErrorDataReceived += (s, e) => { if (e.Data != null) lock (err) { if (err.Length < 4000) err.AppendLine(e.Data); } };
                p.BeginOutputReadLine();
                p.BeginErrorReadLine();
                p.WaitForExit();
                code = p.ExitCode;
            }
            catch (Exception) { }
            Post(() =>
            {
                playing = false;
                ExitCode = code;
                if (!Visible) { Close(); return; }             // the window was closed while the game ran
                if (WindowState == FormWindowState.Minimized) ShowWindow(Handle, 4);      // back, without taking the keyboard
                string e = err.ToString().Trim();
                if (debugPlay) { DebugFinished(code, e); return; }
                if (code != 0 && e.Length > 0)
                    Message((DateTime.UtcNow - began).TotalSeconds < 60 ? LauncherText.DidNotStart : LauncherText.Stopped, e, new Act("ok", LauncherText.Ok, Reload, true));
                else Reload();
            });
        }) { IsBackground = true }.Start();
        if (!automated) WindowState = FormWindowState.Minimized;
    }

    // ------------------------------------------------------------------------------------------------ Play (Debug)
    bool ShiftHeld() { return TestShift || (GetAsyncKeyState(0x10) & 0x8000) != 0; }

    // the Play button (and "Play as it is"): a debug start when Shift is held as it is pressed (click or Enter)
    void PlayChosen()
    {
        debugPlay = ShiftHeld();
        RequireMeta(() =>
        {
            // Quest mods that changed are prepared first, with the progress page (the start itself would do it unseen)
            if (Get(Sub(st, "mods"), "pending", false)) { PrepareMods(Play); return; }
            Play();
        });
    }

    // "Play" (and "Play as it is") reads "Play (Debug)" while Shift is held (the timer, and Shift's own key events);
    // the buttons are laid out again for the new text as Page() lays them out
    void ShiftLabel()
    {
        if (page != "ready" && page != "stale") return;
        int i = acts.FindIndex(a => a.Key == "play" || a.Key == "play-as-is");
        if (i < 0 || i >= buttons.Length) return;
        string want = ShiftHeld() ? LauncherText.PlayDebug : acts[i].Text;
        if (buttons[i].Text == want) return;
        buttons[i].Text = want;
        buttons[i].AutoSize = false;
        buttons[i].Height = S(38);
        buttons[i].TextAlign = ContentAlignment.MiddleCenter;
        buttons[i].BringToFront();
        int x = S(Left_);
        for (int j = 0; j < acts.Count && j < buttons.Length; j++)
        {
            Button b = buttons[j];
            int pad = acts.Count > 3 ? 20 : 34;
            b.Width = Math.Max(S(acts.Count > 3 ? 84 : 112), TextRenderer.MeasureText(b.Text, b.Font).Width + S(pad));
            b.Left = x;
            x += b.Width + S(acts.Count > 3 ? 8 : 10);
        }
    }

    void PlayingPage()
    {
        if (debugPlay)
            Page("playing", LauncherText.DebugTitle, LauncherText.DebugText);
        else Page("playing", LauncherText.RunningTitle, LauncherText.RunningText);
    }

    // after a debug start: where its logs are, and the zip straight away
    void DebugFinished(int code, string err)
    {
        debugPlay = false;
        string dir = Path.Combine(data, "logs", "debug"), newest = null;
        try
        {
            DateTime best = DateTime.MinValue;
            foreach (string f in Directory.GetFiles(dir, "debug_*.log"))
                if (File.GetLastWriteTime(f) > best) { best = File.GetLastWriteTime(f); newest = f; }
        }
        catch (Exception) { }
        string text = (code == 0 ? LauncherText.Ended : string.Format(LauncherText.EndedCode, code)) + " "
                      + string.Format(LauncherText.DebugWhere, newest != null ? newest : dir) + "\n"
                      + LauncherText.DebugSend + " " + LauncherText.DebugPrivacy;
        string first = err.Length > 0 ? err.Split('\n')[0].Trim() : "";
        if (first.Length > 0) text += "\n" + (first.Length > 110 ? first.Substring(0, 107) + "..." : first);
        Page("debugdone", LauncherText.DebugDoneTitle, text, new Act("logs", LauncherText.ZipLogs, SaveLogs, true),
             new Act("open", LauncherText.OpenLogFolder, () => { try { Directory.CreateDirectory(dir); } catch (Exception) { } Open(dir); }),
             new Act("ok", LauncherText.Ok, Reload));
        Entered();
    }

    // tests (playcmd=FILE): the program and arguments Play() would start now, written to FILE; nothing is started
    void WritePlayCommand(string file)
    {
        string exe = Path.Combine(app, "python", "pythonw.exe");
        string play = Path.Combine(app, "converter", "recomp", "release", "rl_play.py");
        try { File.WriteAllText(file, exe + "\n" + Retubed.PlayArgs(play, Path.Combine(data, "game"), ShiftHeld()) + "\n"); }
        catch (Exception) { }
    }

    void Closing_(object sender, FormClosingEventArgs e)
    {
        if (playing && e.CloseReason == CloseReason.UserClosing)
        {
            e.Cancel = true;            // the game goes on; this program ends with it
            Hide();
            return;
        }
        if (task != null && job != IntPtr.Zero && !automated && !Restart && e.CloseReason == CloseReason.UserClosing)
        {
            string what = page == "build" ? LauncherText.StopBuild : page == "copy" ? LauncherText.StopCopy : LauncherText.StopUpdate;
            if (MessageBox.Show(this, what, LauncherText.Title, MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) { e.Cancel = true; return; }
        }
        if (task != null) { stopping = true; if (job != IntPtr.Zero) Release(true); else try { task.Kill(); } catch (Exception) { } }
    }
}

internal static class Retubed
{
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int MessageBoxW(IntPtr hWnd, string text, string caption, uint type);
    [DllImport("user32.dll")] private static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] private static extern bool SetForegroundWindow(IntPtr hwnd);
    [DllImport("user32.dll")] private static extern bool ShowWindow(IntPtr hwnd, int cmd);
    [DllImport("user32.dll")] private static extern bool IsIconic(IntPtr hwnd);

    private static readonly object Gate = new object();
    private static StreamWriter output;

    internal static string Quote(string a)
    {
        if (a.Length > 0 && a.IndexOfAny(new[] { ' ', '\t', '"' }) < 0) return a;
        var sb = new StringBuilder("\"");
        int slashes = 0;
        foreach (char c in a)
        {
            if (c == '\\') { slashes++; continue; }
            if (c == '"') sb.Append('\\', slashes * 2 + 1);
            else sb.Append('\\', slashes);
            slashes = 0;
            sb.Append(c);
        }
        sb.Append('\\', slashes * 2).Append('"');
        return sb.ToString();
    }

    // rl_play.py's arguments for Play; a debug start (Shift held) adds --debug, nothing else changes
    internal static string PlayArgs(string script, string game, bool debug)
    {
        return "-E -s " + Quote(script) + " --game " + Quote(game) + (debug ? " --debug" : "");
    }

    // rl_play.py's line on stdout when it starts the game again (RETRY_LINE "retry <try> <most>"): {try, most}, else null
    internal static int[] PlayRetry(string line)
    {
        if (line == null) return null;
        string[] w = line.Trim().Split(' ');
        int n, most;
        if (w.Length == 3 && w[0] == "retry" && int.TryParse(w[1], out n) && int.TryParse(w[2], out most) && n > 1 && n <= most && most < 100)
            return new[] { n, most };
        return null;
    }

    private static void Write(string line)
    {
        if (line == null) return;
        lock (Gate)
        {
            try { output.WriteLine(line); output.Flush(); } catch (IOException) { } catch (ObjectDisposedException) { }
        }
    }

    // the same test as rl_play.py's (its exit code 20): the build's stamp and the player's settings are there
    private static bool Built(string data)
    {
        string game = Path.Combine(data, "game");
        return File.Exists(Path.Combine(game, "rl_build_stamp.json")) && File.Exists(Path.Combine(game, "recomp_player.json"));
    }

    private static void TryDelete(string path)
    {
        try
        {
            if (Directory.Exists(path)) Directory.Delete(path, true);
            else if (File.Exists(path)) File.Delete(path);
        }
        catch (Exception) { }
    }

    // gui.py (update.py) left a whole new release in <data>\update\staged (ready.json says so): put it in place.
    // Returns null when done, else why not (nothing is left half-moved: the app folder is put back).
    internal static string ApplyUpdate(string here, string app, string data)
    {
        string up = Path.Combine(data, "update"), staged = Path.Combine(up, "staged"), ready = Path.Combine(up, "ready.json");
        string newApp = Path.Combine(staged, "app"), oldApp = app + ".old";
        if (app == here) return LauncherText.OldLayout;
        if (!File.Exists(Path.Combine(newApp, "release.json")) || !File.Exists(Path.Combine(staged, "RETUBED.exe")))
            return LauncherText.StagedIncomplete;
        string self = Process.GetCurrentProcess().MainModule.FileName;
        FileStream held;
        if (!TakeSetupLock(data, out held)) return LauncherText.Busy;     // a build runs from this app folder now
        try
        {
            TryDelete(oldApp);
            if (Directory.Exists(oldApp)) return string.Format(LauncherText.AppInUse, oldApp);
            Directory.Move(app, oldApp);
            try { Directory.Move(newApp, app); }
            catch (Exception) { Directory.Move(oldApp, app); throw; }
            foreach (string src in Directory.GetFiles(staged))
            {
                string dst = Path.Combine(here, Path.GetFileName(src));
                if (string.Equals(Path.GetFullPath(dst), Path.GetFullPath(self), StringComparison.OrdinalIgnoreCase))
                {
                    TryDelete(self + ".old");
                    File.Move(self, self + ".old");          // a running program can be renamed, not overwritten
                }
                else if (File.Exists(dst)) File.Delete(dst);
                File.Move(src, dst);
            }
            TryDelete(ready);
            TryDelete(staged);
            return null;
        }
        catch (Exception e)
        {
            return string.Format(LauncherText.NotPlaced, e.Message);
        }
        finally
        {
            if (held != null) held.Dispose();       // the lock goes with the handle
        }
    }

    // <data>\setup.lock, the lock rl_build.py and gui.py hold while they build or update (rl_build.py SetupLock): its
    // first byte locked, the same LockFile lock as Python's msvcrt.locking. Windows lets go of it when the process ends,
    // however it ends. False: another RETUBED holds it (waited for up to 3 seconds, as rl_build.py LOCK_WAIT). True with
    // held null: the file cannot be opened at all (a read-only folder), and the work goes on unlocked, as rl_build.py does.
    internal static bool TakeSetupLock(string data, out FileStream held)
    {
        held = null;
        FileStream fs;
        try
        {
            Directory.CreateDirectory(data);
            fs = new FileStream(Path.Combine(data, "setup.lock"), FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.ReadWrite);
        }
        catch (Exception) { return true; }
        for (int i = 0; ; i++)
        {
            try
            {
                fs.Lock(0, 1);
                held = fs;
                return true;
            }
            catch (IOException)
            {
                if (i >= 30) { fs.Dispose(); return false; }
                Thread.Sleep(100);
            }
            catch (Exception) { fs.Dispose(); return true; }
        }
    }

    static string JoinQuoted(string[] args)
    {
        var sb = new StringBuilder();
        foreach (string a in args) sb.Append(sb.Length > 0 ? " " : "").Append(Quote(a));
        return sb.ToString();
    }

    // RETUBED.exe --play: what gui.py playcheck says ("stale", "offer"), or null to start the game (also when the
    // check cannot run, says nothing, or takes over 20 seconds)
    private static string PlayCheck(string app, string here, string data)
    {
        try
        {
            string py = Path.Combine(app, "python", "python.exe"), script = Path.Combine(app, "converter", "recomp", "release", "gui.py");
            if (!File.Exists(py) || !File.Exists(script)) return null;
            var psi = new ProcessStartInfo(py, "-E -s " + Quote(script) + " playcheck --data " + Quote(data))
            {
                UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = here,
                RedirectStandardOutput = true, RedirectStandardError = true, RedirectStandardInput = true,
                StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
            };
            using (var p = Process.Start(psi))
            {
                try { p.StandardInput.Close(); } catch (Exception) { }
                p.ErrorDataReceived += (s, e) => { };
                p.BeginErrorReadLine();
                var read = p.StandardOutput.ReadToEndAsync();
                if (!read.Wait(20000)) { try { p.Kill(); } catch (Exception) { } return null; }
                var json = new JavaScriptSerializer();
                foreach (string ln in read.Result.Split('\n'))
                {
                    IDictionary d = null;
                    try { d = json.DeserializeObject(ln.Trim()) as IDictionary; } catch (Exception) { }
                    if (d == null || !"result".Equals(d["e"] as string)) continue;
                    string open = d.Contains("open") ? d["open"] as string : null;
                    return open == "stale" || open == "offer" ? open : null;
                }
            }
        }
        catch (Exception) { }
        return null;
    }

    private static int Relaunch(string here, string options)
    {
        try { Process.Start(new ProcessStartInfo(Path.Combine(here, "RETUBED.exe"), options) { UseShellExecute = true, WorkingDirectory = here }); }
        catch (Exception e) { MessageBoxW(IntPtr.Zero, string.Format(LauncherText.Relaunch, e.Message), LauncherText.Title, 0x40); }
        return 0;
    }

    // the headset tool, or the set-up as questions: the release's console Python in a console window of its own (this
    // program has none), so the person can read and answer; waits for the window to close.
    private static int ConsoleWindow(string app, string here, string data, string[] args, string mode)
    {
        string exe = Path.Combine(app, "python", "python.exe");
        string script = Path.Combine(app, "converter", "recomp", "release", "first_run.py");
        if (!File.Exists(exe) || !File.Exists(script))
        {
            MessageBoxW(IntPtr.Zero, string.Format(LauncherText.IncompleteBox, File.Exists(exe) ? script : exe), LauncherText.Title, 0x10);
            return 13;
        }
        var cmd = new StringBuilder("-E -s ").Append(Quote(script)).Append(" --data ").Append(Quote(data));
        if (mode == "headset")
        {
            cmd.Append(" --headset");
            for (int i = 1; i < args.Length; i++) cmd.Append(' ').Append(Quote(args[i]));
        }
        else if (mode == "again") cmd.Append(" --again");
        // UseShellExecute: a console program started by a program without a console gets a new console window
        var psi = new ProcessStartInfo(exe, cmd.ToString()) { UseShellExecute = true, WorkingDirectory = here };
        try
        {
            using (var p = Process.Start(psi))
            {
                p.WaitForExit();
                return p.ExitCode;
            }
        }
        catch (Exception e)
        {
            MessageBoxW(IntPtr.Zero, string.Format(LauncherText.NoWindow, e.Message), LauncherText.Title, 0x10);
            return 13;
        }
    }

    // the setup step for RecompLauncher (its lines passed through), or the game without a window of this program
    private static int Pass(string app, string here, string data, string[] args, bool prepare, bool showErrors)
    {
        try { output = new StreamWriter(System.Console.OpenStandardOutput(), new UTF8Encoding(false)); }
        catch (Exception) { output = StreamWriter.Null; }
        var cmd = new StringBuilder();
        string exe;
        if (prepare)
        {
            exe = Path.Combine(app, "python", "python.exe");
            cmd.Append("-E -s ").Append(Quote(Path.Combine(app, "converter", "recomp", "release", "rl_build.py")));
            cmd.Append(" --install ").Append(Quote(app));
            bool hasData = false;
            for (int i = 1; i < args.Length; i++) if (args[i] == "--datadir" || args[i].StartsWith("--datadir=")) hasData = true;
            if (!hasData) cmd.Append(" --datadir ").Append(Quote(data));
            for (int i = 1; i < args.Length; i++) cmd.Append(' ').Append(Quote(args[i]));
        }
        else
        {
            exe = Path.Combine(app, "python", "pythonw.exe");
            cmd.Append("-E -s ").Append(Quote(Path.Combine(app, "converter", "recomp", "release", "rl_play.py")));
            cmd.Append(" --game ").Append(Quote(Path.Combine(data, "game")));
            foreach (string a in args) cmd.Append(' ').Append(Quote(a));
        }
        if (!File.Exists(exe))
        {
            string msg = string.Format(LauncherText.IncompleteBox, exe);
            Write(msg);
            if (showErrors) MessageBoxW(IntPtr.Zero, msg, LauncherText.Title, 0x10);
            return 13;
        }
        var psi = new ProcessStartInfo(exe, cmd.ToString())
        {
            UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = here,
            RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
        };
        var errors = new StringBuilder();
        using (var p = new Process { StartInfo = psi })
        {
            p.OutputDataReceived += (s, e) => Write(e.Data);
            p.ErrorDataReceived += (s, e) =>
            {
                if (e.Data == null) return;
                Write(e.Data);
                lock (Gate) { if (errors.Length < 4000) errors.AppendLine(e.Data); }
            };
            p.Start();
            p.BeginOutputReadLine();
            p.BeginErrorReadLine();
            p.WaitForExit();
            int code = p.ExitCode;
            if (showErrors && code != 0 && errors.Length > 0) MessageBoxW(IntPtr.Zero, errors.ToString().Trim(), LauncherText.Title, 0x30);
            return code;
        }
    }

    // --name VALUE out of the options (tests)
    private static string Take(List<string> args, string name)
    {
        int i = args.IndexOf(name);
        if (i < 0 || i + 1 >= args.Count) return null;
        string v = args[i + 1];
        args.RemoveRange(i, 2);
        return v;
    }

    static void RegisterMetaProtocol(string here)
    {
        try
        {
            string exe = Application.ExecutablePath;
            foreach (string scheme in new[] { "oculus", "oculus-client" })
            {
                using (RegistryKey key = Registry.CurrentUser.CreateSubKey("Software\\Classes\\" + scheme))
                {
                    key.SetValue("", "URL:RETUBED Meta callback");
                    key.SetValue("URL Protocol", "");
                    using (RegistryKey command = key.CreateSubKey("shell\\open\\command"))
                        command.SetValue("", "\"" + exe + "\" --meta-callback \"%1\"");
                }
            }
        }
        catch (Exception) { }
    }

    static int RelayMetaCallback(string data, string callback)
    {
        try
        {
            string root = Path.Combine(data, "meta");
            Directory.CreateDirectory(root);
            string path = Path.Combine(root, "callback-incoming.tmp");
            File.WriteAllText(path + ".part", callback ?? "", Encoding.UTF8);
            if (File.Exists(path)) File.Replace(path + ".part", path, null);
            else File.Move(path + ".part", path);
        }
        catch (Exception) { return 1; }
        IntPtr w = IntPtr.Zero;
        try
        {
            using (Process me = Process.GetCurrentProcess())
                foreach (Process p in Process.GetProcessesByName(me.ProcessName))
                    if (p.Id != me.Id && p.MainWindowHandle != IntPtr.Zero) w = p.MainWindowHandle;
        }
        catch (Exception) { }
        if (w != IntPtr.Zero) { if (IsIconic(w)) ShowWindow(w, 9); SetForegroundWindow(w); }
        return 0;
    }

    [STAThread]
    private static int Main(string[] argv)
    {
        string here = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\', '/');
        string app = Path.Combine(here, "app");
        if (!Directory.Exists(app)) app = here;      // the earlier layout: everything next to this program
        string data = Environment.GetEnvironmentVariable("RECOMPLAUNCHER_DATA");
        if (string.IsNullOrEmpty(data)) data = Path.Combine(here, "recompdata");
        RegisterMetaProtocol(here);
        if (argv.Length >= 2 && argv[0] == "--meta-callback") return RelayMetaCallback(data, argv[1]);
        bool prepare = argv.Length > 0 && argv[0] == "--prepare";
        if (prepare || Environment.GetEnvironmentVariable("RECOMPLAUNCHER") == "1") return Pass(app, here, data, argv, prepare, false);

        // started by a person
        var list = new List<string>(argv);
        string autoSteps = Take(list, "--auto"), shots = Take(list, "--shots"), other = Take(list, "--data");
        string savesDest = Take(list, "--saves-dest"), savesAdb = Take(list, "--saves-adb");
        Launcher.TestShift = list.Remove("--test-shift");      // tests: Shift counts as held (Play (Debug))
        if (other != null) data = Path.GetFullPath(other);
        Lang.Init(app, data);            // the window's language, and gui.py's (same files, same setting: launcher/Lang.cs)
        string[] args = list.ToArray();
        string keep = (other != null ? "--data " + Quote(data) + " " : "") + (shots != null ? "--shots " + Quote(shots) + " " : "");
        string passOn = keep + (autoSteps != null ? "--auto " + Quote(autoSteps) : "");

        TryDelete(Path.Combine(here, "RETUBED.exe.old"));        // the program an update replaced
        TryDelete(Path.Combine(here, "RETUBED Saves.exe"));      // earlier releases: the save manager is a page of the window now
        // options for the game (--play and the rest): the game at once, unless the --play check below opens the window
        bool forGame = args.Length > 0 && args[0] != "--headset" && args[0] != "--console" && args[0] != "--setup" && args[0] != "--update"
                       && !(args.Length == 1 && (Launcher.IsAddonFile(args[0]) || Launcher.IsDroppable(args[0])));
        if (File.Exists(Path.Combine(data, "update", "ready.json")))
        {
            // an update that was fetched but not put in place (the window was closed just then). A start for the game
            // stays one: the new RETUBED.exe gets the same options (and then shows its rebuild page)
            string why = ApplyUpdate(here, app, data);
            if (why != null) { MessageBoxW(IntPtr.Zero, why, LauncherText.Title, 0x30); return 13; }
            return Relaunch(here, (passOn + " " + (forGame ? JoinQuoted(args) : "")).Trim());
        }
        TryDelete(app + ".old");
        if (args.Length > 0 && args[0] == "--headset") return ConsoleWindow(app, here, data, args, "headset");
        if (args.Length > 0 && args[0] == "--console") return ConsoleWindow(app, here, data, args, Built(data) ? "again" : "setup");

        string mode = "", zip = null;
        if (args.Length > 0 && args[0] == "--setup") mode = "setup";
        else if (args.Length > 0 && args[0] == "--update") { mode = "update"; zip = args.Length > 1 ? args[1] : null; }
        else if (args.Length == 1 && Launcher.IsAddonFile(args[0])) { mode = "addon"; zip = args[0]; }
        else if (args.Length == 1 && Launcher.IsDroppable(args[0])) { mode = "dropfile"; zip = args[0]; }   // a zip or a mod: looked at first
        else if (forGame)
        {
            // options for the game: start it at once. Not when the game was built by another release (the rebuild
            // page, with Play as is) or a newer release is offered that Play was not pressed for yet (the update page,
            // with Play): gui.py playcheck, which reads only what is on disk. --play-anyway and the tests skip it, and
            // a check that fails or takes too long starts the game.
            bool anyway = Array.IndexOf(args, "--play-anyway") >= 0;
            args = Array.FindAll(args, a => a != "--play" && a != "--play-anyway");
            if (!Built(data))
            {
                MessageBoxW(IntPtr.Zero, LauncherText.NotSetUp, LauncherText.Title, 0x40);
                return 20;
            }
            if (anyway || autoSteps != null || PlayCheck(app, here, data) == null) return Pass(app, here, data, args, false, true);
            mode = "play";
        }

        bool created;
        using (var one = new Mutex(true, "Local\\RETUBED-window-" + data.ToLowerInvariant().GetHashCode().ToString("x"), out created))
        {
            if (!created)
            {
                // the window that is open already: bring it forward
                IntPtr w = IntPtr.Zero;
                try
                {
                    using (Process me = Process.GetCurrentProcess())
                        foreach (Process p in Process.GetProcessesByName(me.ProcessName))
                            if (p.Id != me.Id && p.MainWindowHandle != IntPtr.Zero) w = p.MainWindowHandle;
                }
                catch (Exception) { }
                if (w != IntPtr.Zero) { if (IsIconic(w)) ShowWindow(w, 9); SetForegroundWindow(w); }
                else MessageBoxW(IntPtr.Zero, LauncherText.AlreadyOpen, LauncherText.Title, 0x40);
                return 0;
            }
            try { SetProcessDPIAware(); } catch (Exception) { }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Launcher f;
            using (f = new Launcher(here, app, data, mode, zip, autoSteps, shots, savesDest, savesAdb)) Application.Run(f);
            one.ReleaseMutex();
            if (f.PlayAfter) return Pass(app, here, data, args, false, true);     // --play: Play on its page, with its options
            return f.Restart ? Relaunch(here, keep + (f.StepsLeft.Length > 0 ? "--auto " + Quote(f.StepsLeft) : "")) : f.ExitCode;
        }
    }
}
