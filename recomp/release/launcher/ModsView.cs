// The Mods page of RETUBED.exe's window (Retubed.cs shows it in place of its other pages, at the window's own size),
// and the Settings view of a BepInEx plugin (SettingsView, at the end: shown in place of the Mods page).
// One list of every mod, BepInEx plugins and Quest mods, as recomp/release/gui.py `mods list` gives it ("items"):
//   a row      [x] Name  v1.2.3                     short state      [BepInEx]
//              the box turns the mod on or off; the state says what stands in its way ("made for another game
//              version", "missing dependency X", ...), in amber when it is a problem
//   below      the selected mod: what it is, who made it, its size and install date, its problems or description
//   buttons    Mod browser (the mod list: BrowseView, at the end, in place of the Mods page), Install from PC
//              (several files at once), Open the mods folder, Back. Uninstall (asked first) is a small button
//              beside the selected mod, with its Settings, Update, and order buttons
//   at the top the master switch, "Mods on": off starts the game without any mod and keeps them all installed; while
//              mods are on, the "Console window" box left of it (BepInEx's console, BepInEx.cfg; on by default)
//              beside the title a search box: the list shows the mods whose name, author, or description holds
//              every word typed
//   Settings   a small button beside the selected BepInEx plugin: its settings file in a view of its own
// It changes nothing itself: it says what was asked (the Action fields) and Retubed.cs runs gui.py, then calls Fill
// with the result. While a command runs, Busy(true) greys it out; anything long happens on the window's progress page.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Windows.Forms;

// Every text of the mod manager that the window itself shows: the Mods page (ModsView.cs) and the mod pages and messages
// of Retubed.cs. One place, so it can be reworded without touching the code. {0}, {1}: filled in where it is shown (the
// comment says with what). The sentences gui.py sends (the result lines, the row states, the refusals) are in
// recomp/release/modman.py, TEXT.
internal static class ModsText
{
    // ---- the main page and Options
    public static string MainLink { get { return Lang.T("ModsText.MainLink", "Mods"); } }                                   // main page, bottom row, between Options and Details
    public static string ReadyModsOn { get { return Lang.T("ModsText.ReadyModsOn", "Mods are on."); } }                        // "Ready to play" page, after its text, while mods are on
    public static string OptionsLink { get { return Lang.T("ModsText.OptionsLink", "Mods..."); } }                             // Options, right column: opens the Mods page

    // ---- the Mods page
    public static string Title { get { return Lang.T("ModsText.Title", "Mods"); } }                                      // the page's title, top left
    public static string Switch { get { return Lang.T("ModsText.Switch", "Mods on"); } }                                  // the master switch, top right
    public static string ConsoleBox { get { return Lang.T("ModsText.ConsoleBox", "Console window"); } }                        // the box left of it, while mods are on
    public static string ConsoleTip { get { return Lang.T("ModsText.ConsoleTip", "Shows the BepInEx log in its own window while the game runs."); } }  // its tooltip
    public static string Settings { get { return Lang.T("ModsText.Settings", "Settings"); } }                               // small button beside the selected BepInEx plugin
    public static string SettingsTip { get { return Lang.T("ModsText.SettingsTip", "Change this mod's settings."); } }         // its tooltip
    public static string Empty { get { return Lang.T("ModsText.Empty", "No mods installed. Press Install from PC or drop BepInEx plugins and Quest mods here.\n\nMods are unsupported. Turn mods off and check again before you report a problem."); } }  // the empty list
    public static string TagBepInEx { get { return Lang.T("ModsText.TagBepInEx", "BepInEx"); } }                              // the small label at the right of a BepInEx row
    public static string TagQuest { get { return Lang.T("ModsText.TagQuest", "Quest"); } }                                  // the small label at the right of a Quest row
    public static string Version { get { return Lang.T("ModsText.Version", "v{0}"); } }                                    // a row's version; {0}: the version
    public static string NoVersion { get { return Lang.T("ModsText.NoVersion", "-"); } }                                     // a row's version when the mod has none
    public static string By { get { return Lang.T("ModsText.By", "by {0}"); } }                                       // below the list, the selected mod's author; {0}: the author
    public static string KindPatcher { get { return Lang.T("ModsText.KindPatcher", "BepInEx patcher"); } }                     // below the list, first line, for a patcher
    public static string KindLibrary { get { return Lang.T("ModsText.KindLibrary", "Library for other plugins"); } }           // the same, for a DLL without a plugin
    public static string KindModule { get { return Lang.T("ModsText.KindModule", "Prebuilt Quest module"); } }                // the same, for a .hdog
    public static string NoDescription { get { return Lang.T("ModsText.NoDescription", "No description."); } }                   // below the list, when there is nothing else to say
    public static string SharesFile { get { return Lang.T("ModsText.SharesFile", "Shares a file with {0}. They are turned on, off, and uninstalled together."); } }  // below the list; {0}: the other plugins
    public static string And { get { return Lang.T("ModsText.And", " and "); } }                                       // between names, here and in UninstallShares*
    public static string AndMore { get { return Lang.T("ModsText.AndMore", " and {0} more"); } }                           // after those names when there are more than are listed; {0}: how many
    public static string OrderRule { get { return Lang.T("ModsText.OrderRule", "When two Quest mods change the same thing, the lower one in the list wins. When both add something new with the same name, the upper one keeps it."); } }  // under the list, a Quest mod selected (two or more Quest mods); two lines fit
    public static string MoveUp { get { return Lang.T("ModsText.MoveUp", "Up"); } }                                       // small button beside the selected Quest mod
    public static string MoveDown { get { return Lang.T("ModsText.MoveDown", "Down"); } }                                   // small button beside it
    public static string MoveTip { get { return Lang.T("ModsText.MoveTip", "Change the load order. Ctrl+Up and Ctrl+Down work too."); } }  // their tooltip
    public static string Install { get { return Lang.T("ModsText.Install", "Install from PC"); } }                         // button, bottom row: mod files chosen on this PC
    public static string Uninstall { get { return Lang.T("ModsText.Uninstall", "Uninstall"); } }                             // button
    public static string OpenFolder { get { return Lang.T("ModsText.OpenFolder", "Open mods folder"); } }                     // button
    public static string Back { get { return Lang.T("ModsText.Back", "Back"); } }                                       // button
    public static string Loading { get { return Lang.T("ModsText.Loading", "Loading..."); } }                              // the line under the buttons while the list is read
    public static string Failed { get { return Lang.T("ModsText.Failed", "Something went wrong. Details has more."); } }  // the same, when a command failed without saying why
    public static string StatusMore { get { return Lang.T("ModsText.StatusMore", "{0} Point here for {1} more."); } }         // the same, a result of several lines; {0}: the first, {1}: how many more
    public static string SummaryNames { get { return Lang.T("ModsText.SummaryNames", "Installed {0}."); } }                     // the same, after an install of several files; {0}: up to three names
    public static string SummaryCount { get { return Lang.T("ModsText.SummaryCount", "Installed {0} mods."); } }                // the same, more than three; {0}: how many
    public static string SummaryNone { get { return Lang.T("ModsText.SummaryNone", "Nothing was installed."); } }              // the same, none installed
    public static string SummaryRefusedOne { get { return Lang.T("ModsText.SummaryRefusedOne", " 1 file was not installed. Point here for why."); } }      // added to the three above
    public static string SummaryRefused { get { return Lang.T("ModsText.SummaryRefused", " {0} files were not installed. Point here for why."); } }     // the same; {0}: how many
    public static string NoSuchMod { get { return Lang.T("ModsText.NoSuchMod", "No mod with the ID {0}."); } }               // scripted tests only; {0}: the ID

    // ---- updates from a mod's GitHub repository (the row's state and the sentences: modman.py TEXT)
    public static string Update { get { return Lang.T("ModsText.Update", "Update"); } }                                   // small button beside the selected mod that has a newer version
    public static string UpdateTip { get { return Lang.T("ModsText.UpdateTip", "Install version {0}. Undo update puts this version back."); } }  // its tooltip; {0}: the new version
    public static string UpdateAll { get { return Lang.T("ModsText.UpdateAll", "Update all"); } }                            // small button at the top, when two or more mods have one
    public static string UpdateAllTip { get { return Lang.T("ModsText.UpdateAllTip", "Install every mod update."); } }          // its tooltip
    public static string UndoUpdate { get { return Lang.T("ModsText.UndoUpdate", "Undo update"); } }                          // small button beside the selected mod after an update
    public static string UndoTip { get { return Lang.T("ModsText.UndoTip", "Put version {0} back."); } }                   // its tooltip; {0}: the version before the update
    public static string Notes { get { return Lang.T("ModsText.Notes", "Notes"); } }                                     // small button: the new version's release notes below the list, and back
    public static string NotesTip { get { return Lang.T("ModsText.NotesTip", "What is new in version {0}."); } }            // its tooltip; {0}: the new version
    public static string NotesHead { get { return Lang.T("ModsText.NotesHead", "What is new in {0}"); } }                    // below the list, the first line of the notes; {0}: the version
    public static string NotesNone { get { return Lang.T("ModsText.NotesNone", "Its release has no notes."); } }             // below the list, when the release has none
    public static string UpdatingOne { get { return Lang.T("ModsText.UpdatingOne", "Updating a mod"); } }                      // progress page headline, one mod
    public static string UpdatingMany { get { return Lang.T("ModsText.UpdatingMany", "Updating mods"); } }                      // the same, Update all and the automatic updates
    public static string AutoUpdate { get { return Lang.T("ModsText.AutoUpdate", "Update mods automatically"); } }            // Options, a box under Mods...
    public static string AutoUpdateTip { get { return Lang.T("ModsText.AutoUpdateTip", "Installs mod updates when RETUBED starts."); } }  // its tooltip
    public static string AutoUpdated { get { return Lang.T("ModsText.AutoUpdated", "Updated {0}."); } }                        // "Ready to play" page, first line after the automatic updates; {0}: "F45-Redux v4.3.1" or "A v1 and B v2"

    // ---- the mod list (BrowseView, below; its sentences, like "The mod list could not be reached...", are in modman.py
    // TEXT, browse_*). Its rows use Version, By, TagBepInEx, TagQuest above, and its Update button is Update above
    public static string BrowseMods { get { return Lang.T("ModsText.BrowseMods", "Mod browser"); } }                          // the first button on the Mods page: opens the mod list
    public static string ListTitle { get { return Lang.T("ModsText.ListTitle", "Mod browser"); } }                           // title of the view, the same as the button that opens it
    public static string Search { get { return Lang.T("ModsText.Search", "Search"); } }                                   // the grey hint in a search box while it is empty (the Mods page and the mod list)
    public static string ListEmpty { get { return Lang.T("ModsText.ListEmpty", "No mods are listed yet."); } }               // in the list, when the mod list has none
    public static string ListNoMatch { get { return Lang.T("ModsText.ListNoMatch", "No mod matches your search."); } }         // in the list, when the search leaves none (both pages)
    public static string InstallMod { get { return Lang.T("ModsText.InstallMod", "Install"); } }                              // button: the selected mod, and the mods it needs first
    public static string Refresh { get { return Lang.T("ModsText.Refresh", "Refresh"); } }                                 // button: the list is read again
    public static string HomePage { get { return Lang.T("ModsText.HomePage", "Home page"); } }                              // small button beside the selected mod: its page on GitHub, in the browser
    public static string InstalledVersion { get { return Lang.T("ModsText.InstalledVersion", "Version {0} is installed."); } }      // below the list, a mod that is installed; {0}: its version
    public static string Needs { get { return Lang.T("ModsText.Needs", "Needs {0}."); } }                                // below the list; {0}: the mods it needs, "A" or "A and B" (And, ListComma, ListLast)
    public static string License { get { return Lang.T("ModsText.License", "License: {0}"); } }                            // below the list; {0}: the mod's license, as its author gives it
    public static string Tags { get { return Lang.T("ModsText.Tags", "Tags: {0}"); } }                                  // below the list; {0}: its tags, "weapons, tools"

    // ---- a plugin's settings (the Settings view; its sentences, like "Start the game once...", are in modman.py TEXT)
    public static string SettingsTitle { get { return Lang.T("ModsText.SettingsTitle", "Settings"); } }                          // the view's title, top left
    public static string Save { get { return Lang.T("ModsText.Save", "Save"); } }                                       // its buttons
    public static string Defaults { get { return Lang.T("ModsText.Defaults", "Defaults"); } }
    public static string DefaultsTip { get { return Lang.T("ModsText.DefaultsTip", "Set every value to its default. Nothing is saved until you press Save."); } }  // tooltip of Defaults
    public static string DefaultValue { get { return Lang.T("ModsText.DefaultValue", "Default: {0}"); } }                       // tooltip of a setting's name; {0}: its default value
    public static string DefaultEmpty { get { return Lang.T("ModsText.DefaultEmpty", "Default: empty"); } }                     // the same, when the default is empty
    public static string Browse { get { return Lang.T("ModsText.Browse", "Browse..."); } }                                // button beside a folder setting
    public static string BrowseTitle { get { return Lang.T("ModsText.BrowseTitle", "Choose the folder for {0}."); } }          // the folder window's text; {0}: the setting

    // ---- turning mods on (the progress page, and its message when it did not work)
    public static string OnTitle { get { return Lang.T("ModsText.OnTitle", "Turning mods on"); } }                         // progress page headline
    public static string OnText { get { return Lang.T("ModsText.OnText", "BepInEx is downloaded once. It is under 1 MB."); } }  // its text
    public static string OnFailedTitle { get { return Lang.T("ModsText.OnFailedTitle", "Mods were not turned on"); } }           // message headline (its text: modman.py, bepinex_*)
    public static string Ok { get { return Lang.T("ModsText.Ok", "OK"); } }                                           // the message's button

    // ---- installing (the file window, the progress page, the message when some files were refused)
    public static string DialogTitle { get { return Lang.T("ModsText.DialogTitle", "Install mods"); } }                        // the file window's title
    public static string DialogFilter { get { return Lang.T("ModsText.DialogFilter", "Mods (*.dll, *.zip, *.h3mod, *.hdog)|*.dll;*.zip;*.h3mod;*.hdog|All files (*.*)|*.*"); } } // its file types: "label|patterns|label|patterns"
    public static string InstallingOne { get { return Lang.T("ModsText.InstallingOne", "Installing a mod"); } }                  // progress page headline, one file
    public static string InstallingMany { get { return Lang.T("ModsText.InstallingMany", "Installing {0} mods"); } }              // the same, several; {0}: how many
    public static string NotEverything { get { return Lang.T("ModsText.NotEverything", "Not everything was installed"); } }      // message headline when some files were refused (its text: their lines)
    public static string NothingInstalled { get { return Lang.T("ModsText.NothingInstalled", "Nothing was installed"); } }          // the same, when none was installed

    // ---- uninstalling (asked first)
    public static string UninstallTitle { get { return Lang.T("ModsText.UninstallTitle", "Uninstall {0}?"); } }                   // the question's headline; {0}: the mod
    public static string UninstallSharesOne { get { return Lang.T("ModsText.UninstallSharesOne", "{0} shares its file and is uninstalled too."); } }        // its text; {0}: the other plugin
    public static string UninstallSharesMany { get { return Lang.T("ModsText.UninstallSharesMany", "{0} share its file and are uninstalled too."); } }       // the same; {0}: "A and B"
    public static string NeededByOne { get { return Lang.T("ModsText.NeededByOne", "{0} needs it and does not load without it."); } }   // its text, and Turn off's, when another mod that is on needs it; {0}: that mod
    public static string NeededByMany { get { return Lang.T("ModsText.NeededByMany", "{0} need it and do not load without it."); } }     // the same, several; {0}: "A and B", "A, B, and C", "A, B, C and 12 more"
    public static string ListComma { get { return Lang.T("ModsText.ListComma", ", "); } }                                    // between names in NeededByMany
    public static string ListLast { get { return Lang.T("ModsText.ListLast", ", and "); } }                                 // before the last of three or more names there
    public static string TurnOffTitle { get { return Lang.T("ModsText.TurnOffTitle", "Turn off {0}?"); } }                      // the question's headline when its box is unchecked and another mod that is on needs it; {0}: the mod
    public static string TurnOffYes { get { return Lang.T("ModsText.TurnOffYes", "Turn off"); } }                             // its button (and Cancel)
    public static string KeepSettings { get { return Lang.T("ModsText.KeepSettings", "Keep settings"); } }                      // the box under its text, checked by default, for a BepInEx mod with a settings file
    public static string UninstallYes { get { return Lang.T("ModsText.UninstallYes", "Uninstall"); } }                          // button
    public static string Cancel { get { return Lang.T("ModsText.Cancel", "Cancel"); } }                                   // button
    public static string Uninstalling { get { return Lang.T("ModsText.Uninstalling", "Uninstalling {0}"); } }                   // the page while it is removed; {0}: the mod

    // ---- before Play: the Quest mods are set up
    public static string PrepareTitle { get { return Lang.T("ModsText.PrepareTitle", "Setting up Quest mods"); } }              // progress page headline
    public static string PrepareText { get { return Lang.T("ModsText.PrepareText", "This takes a few seconds."); } }           // its text
    public static string PrepareFailedTitle { get { return Lang.T("ModsText.PrepareFailedTitle", "Some Quest mods will not load"); } }  // message headline (its text: modman.py, prepare_*)
    public static string PlayAnyway { get { return Lang.T("ModsText.PlayAnyway", "Play anyway"); } }                          // its buttons
    public static string ModsButton { get { return Lang.T("ModsText.ModsButton", "Mods"); } }
    public static string BackButton { get { return Lang.T("ModsText.BackButton", "Back"); } }

    // ---- files dropped on the main page (or on RETUBED.exe)
    public static string LookingFiles { get { return Lang.T("ModsText.LookingFiles", "Looking at the files"); } }               // the page while they are looked at
    public static string IsModTitle { get { return Lang.T("ModsText.IsModTitle", "This is a mod, not a RETUBED update"); } }  // message headline, one mod file (its text: modman.py, what_*)
    public static string AreModsTitle { get { return Lang.T("ModsText.AreModsTitle", "These are mods"); } }                     // the same, several
    public static string InstallOnPage { get { return Lang.T("ModsText.InstallOnPage", "Install on the Mods page"); } }          // its buttons
    public static string NotUpdateTitle { get { return Lang.T("ModsText.NotUpdateTitle", "That is not a RETUBED update"); } }     // message headline, other files
    public static string NotUpdateText { get { return Lang.T("ModsText.NotUpdateText", "Drop a RETUBED release zip here to update. Mods go on the Mods page."); } }  // after the lines that say what each file is
}

internal sealed class ModItem
{
    public string Haystack = "";                 // what the search looks in: name, author, description, lower case
    public string Group = "";                                // the unit it is turned on, off, and updated with (gui.py "group")
    public string Id = "", Kind = "", Type = "", Name = "", Version = "", Author = "", Description = "", State = "", Note = "", Installed = "";
    public bool Enabled, Problem;
    public long Size;
    public List<string> Problems = new List<string>(), Needs = new List<string>(), Shares = new List<string>();
    public List<string> Warnings = new List<string>(), Conflicts = new List<string>();
    public List<ModOption> Options = new List<ModOption>();
    public bool CanUp, CanDown;
    public bool HasSettings;                                  // a plugin of its file has a settings file (Uninstall asks to keep it)
    public int ShareCount;                                    // all the others in its file (Shares lists the first few)
    public string UsedByText = "";                            // below the list: "Used by A and B." (gui.py says it)
    public List<string> NeededBy = new List<string>();        // mods that are on and need a plugin of its file: asked before Uninstall and Turn off
    public int NeededByCount;                                 // all of them (NeededBy lists the first few)
    // an update from its GitHub repository (gui.py "update"): the version offered, the row's short state, the sentence
    // below the list, the release's notes (plain text), whether Update can be pressed, the version Undo update puts back
    public string UpdateVersion = "", UpdateState = "", UpdateNote = "", UpdateNotes = "", UndoVersion = "";
    public bool CanUpdate, UpdateProblem;

    // the others in its file, as a phrase: "A and B", "A, B and 12 more"
    public string SharesText()
    {
        string s = string.Join(ModsText.And, Shares.ToArray());
        return ShareCount > Shares.Count ? s + string.Format(ModsText.AndMore, ShareCount - Shares.Count) : s;
    }

    // the sentence of the question before Uninstall or Turn off: who needs it, or "" when no mod that is on does
    public string NeededText()
    {
        if (NeededBy.Count == 0) return "";
        string names;
        if (NeededByCount > NeededBy.Count)
            names = string.Join(ModsText.ListComma, NeededBy.ToArray()) + string.Format(ModsText.AndMore, NeededByCount - NeededBy.Count);
        else if (NeededBy.Count <= 2)
            names = string.Join(ModsText.And, NeededBy.ToArray());
        else
            names = string.Join(ModsText.ListComma, NeededBy.GetRange(0, NeededBy.Count - 1).ToArray()) + ModsText.ListLast + NeededBy[NeededBy.Count - 1];
        return string.Format(Math.Max(NeededByCount, NeededBy.Count) == 1 ? ModsText.NeededByOne : ModsText.NeededByMany, names);
    }
}

// one option of a Quest mod (on/off), as gui.py lists it
internal sealed class ModOption
{
    public string Id = "", Name = "", Description = "", Why = "";
    public bool On, Available;
}

internal sealed class ModsView : Panel
{
    static readonly Color Bg = Color.FromArgb(43, 43, 43), Panel_ = Color.FromArgb(60, 60, 60), Edge = Color.FromArgb(98, 98, 98);
    static readonly Color Ink = Color.FromArgb(236, 236, 236), Soft = Color.FromArgb(206, 206, 206), Dim = Color.FromArgb(150, 150, 150);
    static readonly Color ListBg = Color.FromArgb(34, 34, 34), RowOn = Color.FromArgb(62, 62, 62), Amber = Color.FromArgb(240, 180, 70);
    static readonly Color Accent = Color.FromArgb(228, 228, 228), AccentOver = Color.White, OnAccent = Color.FromArgb(30, 30, 30);
    const int Left_ = 32, Wide = 560 - 2 * Left_, RowH = 26;
    public const int H = 428;                   // the page's height (the window grows to it, as for the Saves page)

    readonly float scale;
    readonly Label title, empty, detailHead, status;
    readonly RichTextBox details;               // below the list: every line about the selected mod, scrolling when long
    readonly CheckBox master, consoleBox;
    readonly Panel frame;
    readonly ListBox list;
    readonly Button install, browse, uninstall, open, back, up, down, settingsButton, updateButton, undoButton, notesButton, updateAll;
    bool showNotes;                              // the box below the list shows the selected mod's release notes
    readonly Label orderLine;
    readonly FlowLayoutPanel optionsPanel;
    readonly Font nameFont, smallFont, tagFont;
    readonly List<ModItem> items = new List<ModItem>();      // every installed mod
    readonly List<ModItem> shown = new List<ModItem>();      // the rows of the list: those the search leaves
    readonly TextBox search;                                 // beside the title: a mod whose name, author, or description holds every word typed
    readonly ToolTip tip = new ToolTip { InitialDelay = 300, AutoPopDelay = 30000 };
    bool settling, busy, on, questAvailable = true, consoleKnown, consoleOn;

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, string lParam);
    const int EM_SETCUEBANNER = 0x1501;

    public Action<string, bool> Toggle;          // a row's box: the mod's id, on or off
    public Action<bool> Switch;                  // the master switch
    public Action<bool> ConsoleWindow;           // the Console window box (BepInEx.cfg, [Logging.Console] Enabled)
    public Action<string> Settings;              // a BepInEx plugin's id: its Settings view
    public Action InstallFiles, OpenFolder, Back;
    public Action BrowseList;                    // Mod browser: the mod list (BrowseView)
    public Action<string> Uninstall;             // the selected mod's id (Retubed.cs asks first)
    public Action Selected;                      // tests: a picture of what selecting shows
    public Action<string, string> MoveMod;          // a Quest mod's id, "up" or "down"
    public Action<string, string, bool> Option;  // a Quest mod's id, an option's id, on or off
    public Action<string> UpdateMod;             // a mod's id: its offered version installed
    public Action UpdateEvery;                   // Update all
    public Action<string> UndoUpdate;            // a mod's id: the version its last update replaced, back
    public Action<bool> NotesShown;              // tests: a picture of the notes (true) and of the page after them (false)

    public ModsView(float scale)
    {
        this.scale = scale;
        BackColor = Bg;
        ForeColor = Ink;
        nameFont = new Font("Segoe UI", 9.5f);
        smallFont = new Font("Segoe UI", 8.5f);
        tagFont = new Font("Segoe UI", 7.5f);

        title = Text_(ModsText.Title, new Font("Segoe UI Semibold", 20f), Ink, Left_, 14, 92, 42);
        search = new TextBox
        {
            Font = new Font("Segoe UI", 9.5f), BorderStyle = BorderStyle.FixedSingle, BackColor = Panel_, ForeColor = Ink,
            MaxLength = 100, Left = S(Left_ + 98), Width = S(170), Top = S(28),
        };
        search.HandleCreated += (s, e) => { try { SendMessage(search.Handle, EM_SETCUEBANNER, (IntPtr)1, ModsText.Search); } catch (Exception) { } };
        search.TextChanged += (s, e) => { if (!settling) Show_(Current != null ? Current.Id : null); };
        search.KeyDown += (s, e) =>
        {
            if (e.KeyCode != Keys.Down || shown.Count == 0) return;
            e.SuppressKeyPress = e.Handled = true;              // down into the list
            list.Focus();
            if (list.SelectedIndex < 0) list.SelectedIndex = 0;
        };
        Controls.Add(search);
        master = new CheckBox
        {
            Text = ModsText.Switch, Font = new Font("Segoe UI", 10f), ForeColor = Soft, BackColor = Bg, AutoSize = true,
            Cursor = Cursors.Hand, FlatStyle = FlatStyle.Flat, Top = S(26),
        };
        master.FlatAppearance.BorderColor = Edge;
        master.FlatAppearance.CheckedBackColor = Panel_;
        master.FlatAppearance.MouseOverBackColor = Panel_;
        master.CheckedChanged += (s, e) => { if (!settling && Switch != null) Switch(master.Checked); };
        Controls.Add(master);
        // BepInEx's console window, left of the switch while mods are on (on by default, as BepInEx games ship it)
        consoleBox = new CheckBox
        {
            Text = ModsText.ConsoleBox, Font = new Font("Segoe UI", 9f), ForeColor = Soft, BackColor = Bg, AutoSize = true,
            Cursor = Cursors.Hand, FlatStyle = FlatStyle.Flat, Visible = false,
        };
        consoleBox.FlatAppearance.BorderColor = Edge;
        consoleBox.FlatAppearance.CheckedBackColor = Panel_;
        consoleBox.FlatAppearance.MouseOverBackColor = Panel_;
        consoleBox.CheckedChanged += (s, e) => { if (!settling && !busy && ConsoleWindow != null) ConsoleWindow(consoleBox.Checked); };
        tip.SetToolTip(consoleBox, ModsText.ConsoleTip);
        Controls.Add(consoleBox);

        // the list: a thin frame around an owner-drawn list box (rows with a box, the name, version, state and kind)
        frame = new Panel { BackColor = Edge, Bounds = new Rectangle(S(Left_), S(62), S(Wide), S(RowH * 6 + 2)), Padding = new Padding(1) };
        list = new ListBox
        {
            Font = nameFont, DrawMode = DrawMode.OwnerDrawFixed, BorderStyle = BorderStyle.None, BackColor = ListBg,
            ForeColor = Ink, Dock = DockStyle.Fill, IntegralHeight = false,
        };
        list.ItemHeight = S(RowH);                       // after the font, which would set it again
        list.DrawItem += DrawRow;
        list.MouseDown += (s, e) =>
        {
            int i = list.IndexFromPoint(e.Location);
            if (i >= 0 && i < shown.Count && e.Button == MouseButtons.Left && e.X < S(30)) Flip(shown[i]);
        };
        list.SelectedIndexChanged += (s, e) => { ShowDetails(); if (Selected != null && !settling) Selected(); };
        list.KeyDown += (s, e) =>
        {
            ModItem it = Current;
            if (it == null || busy) return;
            if (e.KeyCode == Keys.Space) { e.SuppressKeyPress = true; Flip(it); }
            else if ((e.Control || e.Alt) && (e.KeyCode == Keys.Up || e.KeyCode == Keys.Down))
            {
                e.SuppressKeyPress = e.Handled = true;              // the selection stays where it is
                bool upward = e.KeyCode == Keys.Up;
                if (MoveMod != null && (upward ? it.CanUp : it.CanDown)) MoveMod(it.Id, upward ? "up" : "down");
            }
            else if (e.KeyCode == Keys.Delete && Uninstall != null) { e.SuppressKeyPress = true; Uninstall(it.Id); }
        };
        frame.Controls.Add(list);
        Controls.Add(frame);
        empty = new Label
        {
            Text = ModsText.Empty,
            Font = new Font("Segoe UI", 9.5f), ForeColor = Dim, BackColor = ListBg, TextAlign = ContentAlignment.MiddleCenter,
            Dock = DockStyle.Fill, UseMnemonic = false, Visible = false, Padding = new Padding(S(24), 0, S(24), 0),
        };
        frame.Controls.Add(empty);
        empty.BringToFront();

        // below the list: what the selected mod is (with Up and Down at the right for a Quest mod), the order rule (two
        // lines), everything said about it (problems, who wins, warnings, its description: a line each, scrolling), its
        // options, then the buttons
        detailHead = Text_("", smallFont, Dim, Left_ + 1, 226, Wide, 18);
        detailHead.AutoEllipsis = true;
        up = SmallButton(ModsText.MoveUp, Left_ + Wide - 114, ModsText.MoveTip, () => { ModItem it = Current; if (it != null && MoveMod != null) MoveMod(it.Id, "up"); });
        down = SmallButton(ModsText.MoveDown, Left_ + Wide - 56, ModsText.MoveTip, () => { ModItem it = Current; if (it != null && MoveMod != null) MoveMod(it.Id, "down"); });
        // a BepInEx plugin's settings: in the same place, as wide as its word needs
        settingsButton = SmallButton(ModsText.Settings, Left_ + Wide - 56, ModsText.SettingsTip, () => { ModItem it = Current; if (it != null && Settings != null) Settings(it.Id); });
        settingsButton.Width = Math.Max(S(54), TextRenderer.MeasureText(ModsText.Settings, smallFont).Width + S(18));
        settingsButton.Left = S(Left_ + Wide) - settingsButton.Width;
        // "Settings" has a letter that hangs below the line, which the arrows' height cuts off
        settingsButton.Top = S(222); settingsButton.Height = S(24);
        // an update: Update or Undo update, and Notes, left of Settings (placed in ShowDetails)
        updateButton = SmallButton(ModsText.Update, Left_ + Wide - 56, "", () => { ModItem it = Current; if (it != null && UpdateMod != null) UpdateMod(it.Id); });
        undoButton = SmallButton(ModsText.UndoUpdate, Left_ + Wide - 56, "", () => { ModItem it = Current; if (it != null && UndoUpdate != null) UndoUpdate(it.Id); });
        notesButton = SmallButton(ModsText.Notes, Left_ + Wide - 56, "", ToggleNotes);
        // Uninstall: at the right end of that row, for any selected mod
        uninstall = SmallButton(ModsText.Uninstall, Left_ + Wide - 56, "", () => { ModItem it = Current; if (it != null && Uninstall != null) Uninstall(it.Id); });
        foreach (Button b in new[] { updateButton, undoButton, notesButton, uninstall, up, down })
        {
            b.Width = Math.Max(S(54), TextRenderer.MeasureText(b.Text, smallFont).Width + S(18));
            b.Top = S(222); b.Height = S(24);
        }
        // Update all: at the top, beside the title, when two or more mods have an update
        updateAll = SmallButton(ModsText.UpdateAll, Left_ + 96, ModsText.UpdateAllTip, () => { if (UpdateEvery != null) UpdateEvery(); });
        updateAll.Width = Math.Max(S(70), TextRenderer.MeasureText(ModsText.UpdateAll, smallFont).Width + S(18));
        updateAll.Top = S(27); updateAll.Height = S(25); updateAll.Padding = new Padding(0, 0, 0, S(2));
        orderLine = Text_(ModsText.OrderRule, smallFont, Dim, Left_ + 1, 248, Wide, 32);
        details = new RichTextBox
        {
            ReadOnly = true, BorderStyle = BorderStyle.None, BackColor = Bg, ForeColor = Soft, Font = new Font("Segoe UI", 9f),
            ScrollBars = RichTextBoxScrollBars.Vertical, DetectUrls = false, TabStop = false, WordWrap = true,
            Bounds = new Rectangle(S(Left_ + 1), S(248), S(Wide - 1), S(102)), Cursor = Cursors.Default,
        };
        Controls.Add(details);
        // a Quest mod's options: a box each, under its text (it scrolls when there are more than fit)
        optionsPanel = new FlowLayoutPanel
        {
            BackColor = Bg, AutoScroll = true, WrapContents = true, FlowDirection = FlowDirection.LeftToRight, Visible = false,
            Bounds = new Rectangle(S(Left_), S(324), S(Wide), S(26)), Margin = new Padding(0), Padding = new Padding(0),
        };
        Controls.Add(optionsPanel);

        int x = S(Left_);
        // the bottom row is for the page: where mods come from, the folder, back. What acts on the selected mod is
        // beside it (Uninstall, Settings, Update, the order buttons)
        browse = MakeButton(ModsText.BrowseMods, true, ref x, () => { if (BrowseList != null) BrowseList(); });
        install = MakeButton(ModsText.Install, false, ref x, () => { if (InstallFiles != null) InstallFiles(); });
        open = MakeButton(ModsText.OpenFolder, false, ref x, () => { if (OpenFolder != null) OpenFolder(); });
        back = MakeButton(ModsText.Back, false, ref x, () => { if (Back != null) Back(); });
        FitButtons(new[] { browse, install, open, back });
        status = Text_("", new Font("Segoe UI", 9f), Dim, Left_ + 1, 402, Wide, 20);
        status.AutoEllipsis = true;
        Show_();
    }

    int S(float v) { return (int)Math.Round(v * scale); }

    Label Text_(string text, Font font, Color color, int x, int y, int w, int h)
    {
        var l = new Label
        {
            Text = text, Font = font, ForeColor = color, BackColor = Bg, AutoSize = false, UseMnemonic = false,
            Bounds = new Rectangle(S(x), S(y), S(w), S(h)),
        };
        Controls.Add(l);
        return l;
    }

    Button SmallButton(string text, int x, string tipText, Action act)
    {
        var b = new Button
        {
            Text = text, FlatStyle = FlatStyle.Flat, Font = smallFont, Bounds = new Rectangle(S(x), S(223), S(54), S(22)),
            Cursor = Cursors.Hand, UseVisualStyleBackColor = false, BackColor = Panel_, ForeColor = Ink, Visible = false,
        };
        b.FlatAppearance.BorderColor = Edge;
        b.FlatAppearance.MouseOverBackColor = Color.FromArgb(76, 76, 76);
        b.FlatAppearance.MouseDownBackColor = Color.FromArgb(50, 50, 50);
        b.Click += (s, e) => { if (!busy) act(); };
        tip.SetToolTip(b, tipText);
        Controls.Add(b);
        return b;
    }

    Button MakeButton(string text, bool primary, ref int x, Action act)
    {
        var b = new Button
        {
            Text = text, FlatStyle = FlatStyle.Flat, Font = new Font("Segoe UI Semibold", 10f), Height = S(38), Top = S(356),
            Cursor = Cursors.Hand, UseVisualStyleBackColor = false, BackColor = primary ? Accent : Panel_, ForeColor = primary ? OnAccent : Ink,
        };
        b.Width = Math.Max(S(84), TextRenderer.MeasureText(text, b.Font).Width + S(22));
        b.Left = x;
        x += b.Width + S(8);
        b.FlatAppearance.BorderSize = primary ? 0 : 1;
        b.FlatAppearance.BorderColor = Edge;
        b.FlatAppearance.MouseOverBackColor = primary ? AccentOver : Color.FromArgb(76, 76, 76);
        b.FlatAppearance.MouseDownBackColor = primary ? Accent : Color.FromArgb(50, 50, 50);
        b.Click += (s, e) => { if (!busy) act(); };
        Controls.Add(b);
        return b;
    }

    // the row of buttons in the page's width: as they are when they fit, else closer together and narrower (a large
    // font, a longer word)
    void FitButtons(Button[] row)
    {
        int gap = S(8);
        foreach (int[] step in new[] { new[] { 76, 18, 8 }, new[] { 64, 14, 5 } })        // least width, padding, gap
        {
            int total = -gap;
            foreach (Button b in row) total += b.Width + gap;
            if (total <= S(Wide)) break;
            gap = S(step[2]);
            foreach (Button b in row) b.Width = Math.Max(S(step[0]), TextRenderer.MeasureText(b.Text, b.Font).Width + S(step[1]));
        }
        int x = S(Left_);
        foreach (Button b in row) { b.Left = x; x += b.Width + gap; }
    }

    // ------------------------------------------------------------------------------------------------ what it shows
    static T Get<T>(IDictionary d, string key, T fallback)
    {
        if (d == null || !d.Contains(key) || d[key] == null) return fallback;
        try { return (T)Convert.ChangeType(d[key], typeof(T)); } catch (Exception) { return fallback; }
    }

    static List<string> Strings(IDictionary d, string key)
    {
        var list = new List<string>();
        var e = d != null && d.Contains(key) ? d[key] as IEnumerable : null;
        if (e != null && !(d[key] is string)) foreach (object o in e) if (o != null) list.Add(o.ToString());
        return list;
    }

    public ModItem Current { get { int i = list.SelectedIndex; return i >= 0 && i < shown.Count ? shown[i] : null; } }
    public bool IsBusy { get { return busy; } }
    public int Count { get { return items.Count; } }

    // the result of any gui.py mods command: "mods" (the switch, ...) and "items" (the list). The selection stays on
    // the same mod; select: another mod's id to select instead
    public void Fill(IDictionary res, string select = null)
    {
        if (res == null) return;
        IDictionary m = res.Contains("mods") ? res["mods"] as IDictionary : null;
        if (m != null)
        {
            on = Get(m, "on", false);
            questAvailable = Get(m, "quest_available", true);
            consoleKnown = m.Contains("console") && m["console"] is bool;
            consoleOn = consoleKnown && (bool)m["console"];
        }
        var list_ = res.Contains("items") ? res["items"] as IEnumerable : null;
        if (list_ == null) { Show_(); return; }
        string keep = select ?? (Current != null ? Current.Id : null);
        items.Clear();
        foreach (object o in list_)
        {
            var d = o as IDictionary;
            if (d == null) continue;
            var it = new ModItem
            {
                Id = Get(d, "id", ""), Kind = Get(d, "kind", ""), Type = Get(d, "type", ""), Name = Get(d, "name", ""),
                Version = Get(d, "version", ""), Author = Get(d, "author", ""), Description = Get(d, "description", ""),
                State = Get(d, "state", ""), Note = Get(d, "note", ""), Installed = Get(d, "installed", ""), Enabled = Get(d, "enabled", false),
                Size = Get(d, "size", 0L), Problems = Strings(d, "problems"), Needs = Strings(d, "needs"), Shares = Strings(d, "shares"),
            };
            it.Problem = it.Problems.Count > 0;
            it.Warnings = Strings(d, "warnings");
            it.Conflicts = Strings(d, "conflicts");
            it.Group = Get(d, "group", it.Id);
            it.CanUp = Get(d, "can_up", false);
            it.CanDown = Get(d, "can_down", false);
            it.HasSettings = Get(d, "has_settings", false);
            it.ShareCount = Get(d, "share_count", it.Shares.Count);
            it.UsedByText = Get(d, "used_by_text", "");
            it.NeededBy = Strings(d, "needed_by");
            it.NeededByCount = Get(d, "needed_by_count", it.NeededBy.Count);
            var u = d.Contains("update") ? d["update"] as IDictionary : null;
            if (u != null)
            {
                it.UpdateVersion = Get(u, "version", ""); it.UpdateState = Get(u, "state", ""); it.UpdateNote = Get(u, "note", "");
                it.UpdateNotes = Get(u, "notes", ""); it.UndoVersion = Get(u, "undo", ""); it.CanUpdate = Get(u, "can_update", false);
                it.UpdateProblem = Get(u, "problem", "").Length > 0;
            }
            var opts = d.Contains("options") ? d["options"] as IEnumerable : null;
            if (opts != null)
                foreach (object x in opts)
                {
                    var od = x as IDictionary;
                    if (od == null) continue;
                    it.Options.Add(new ModOption
                    {
                        Id = Get(od, "id", ""), Name = Get(od, "name", ""), Description = Get(od, "description", ""),
                        Why = Get(od, "why", ""), On = Get(od, "on", false), Available = Get(od, "available", true),
                    });
                }
            it.Haystack = (it.Name + " " + it.Author + " " + it.Description).ToLowerInvariant();
            items.Add(it);
        }
        if (select != null && search.Text.Length > 0)
        {
            ModItem want = items.Find(i => i.Id == select);
            if (want != null && !Matches(want)) { settling = true; search.Text = ""; settling = false; }   // the search would hide what was just installed
        }
        Show_(keep);
    }

    bool Matches(ModItem it)
    {
        string[] words = search.Text.ToLowerInvariant().Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
        return Array.TrueForAll(words, w => it.Haystack.Contains(w));
    }

    void Show_(string keep = null)
    {
        settling = true;
        master.Checked = on;
        master.Left = S(Left_ + Wide) - master.PreferredSize.Width;
        consoleBox.Checked = consoleOn;
        consoleBox.Visible = on && consoleKnown;
        consoleBox.Left = master.Left - S(18) - consoleBox.PreferredSize.Width;
        consoleBox.Top = master.Top + (master.PreferredSize.Height - consoleBox.PreferredSize.Height) / 2;
        // the search box takes the room between the title and the boxes at the right
        int limit = (on && consoleKnown ? consoleBox.Left : master.Left) - S(14);
        search.Width = Math.Max(S(80), Math.Min(S(170), limit - search.Left));
        shown.Clear();
        foreach (ModItem it in items) if (Matches(it)) shown.Add(it);
        list.BeginUpdate();
        list.Items.Clear();
        foreach (ModItem it in shown) list.Items.Add(it.Name);
        list.EndUpdate();
        int at = keep == null ? -1 : shown.FindIndex(i => i.Id == keep);
        list.SelectedIndex = at;
        empty.Text = items.Count == 0 ? ModsText.Empty : ModsText.ListNoMatch;
        empty.Visible = shown.Count == 0;
        settling = false;
        ShowDetails();
        Enable();
    }

    public bool Select(string id)
    {
        ModItem it = Find(id);
        if (it == null) return false;
        if (!shown.Contains(it)) search.Text = "";            // the search hid it
        int at = shown.IndexOf(it);
        if (at < 0) return false;
        list.SelectedIndex = at;
        return true;
    }

    // tests: text typed into the search box
    public void SearchFor(string text) { search.Text = text ?? ""; }

    public ModItem Find(string id)
    {
        ModItem it = items.Find(i => i.Id == id);
        return it ?? items.Find(i => i.Id.EndsWith(":" + id, StringComparison.OrdinalIgnoreCase));
    }

    public void Busy(bool now, string text = null)
    {
        busy = now;
        if (text != null) Say(text);
        Enable();
        list.Invalidate();
    }

    // the line under the buttons: always one line. Several lines (an install of many files) are said in short, unless
    // summary is given; every line is in the tooltip (and in Details, where the window logs what gui.py said)
    public void Say(string text, string summary = null)
    {
        var lines = new List<string>();
        foreach (string l in (text ?? "").Split('\n')) if (l.Trim().Length > 0) lines.Add(l.Trim());
        status.Text = summary ?? (lines.Count == 0 ? "" : lines.Count == 1 ? lines[0] : string.Format(ModsText.StatusMore, lines[0], lines.Count - 1));
        tip.SetToolTip(status, lines.Count > 1 || summary != null ? string.Join("\n", lines.ToArray()) : "");
    }

    void Enable()
    {
        list.Enabled = search.Enabled = master.Enabled = consoleBox.Enabled = install.Enabled = browse.Enabled = open.Enabled = back.Enabled = !busy;
        uninstall.Enabled = !busy && Current != null;
        ModItem it = Current;
        up.Enabled = !busy && it != null && it.CanUp;
        down.Enabled = !busy && it != null && it.CanDown;
        settingsButton.Enabled = !busy && it != null;
        updateButton.Enabled = undoButton.Enabled = notesButton.Enabled = !busy && it != null;
        optionsPanel.Enabled = !busy;
        // Update all: two or more mods (a unit with several plugins counts once) have an update that can be installed
        var groups = new HashSet<string>();
        foreach (ModItem m in items) if (m.CanUpdate && !m.UpdateProblem) groups.Add(m.Group);
        updateAll.Visible = groups.Count > 1;
        updateAll.Enabled = !busy;
    }

    public int UpdatesReady
    {
        get { var g = new HashSet<string>(); foreach (ModItem m in items) if (m.CanUpdate && !m.UpdateProblem) g.Add(m.Group); return g.Count; }
    }

    void ToggleNotes()
    {
        showNotes = !showNotes;
        ShowDetails();
        if (NotesShown != null) NotesShown(showNotes);
    }

    // tests: the Notes button
    public void Notes() { if (!busy) ToggleNotes(); }

    static string KindText(ModItem it)
    {
        // only what the row's small label does not say already
        if (it.Kind == "quest") return it.Type == "hdog" ? ModsText.KindModule : "";
        return it.Type == "patcher" ? ModsText.KindPatcher : it.Type == "library" ? ModsText.KindLibrary : "";
    }

    string notesOf;
    void ShowDetails()
    {
        ModItem it = Current;
        if ((it == null ? "" : it.Id) != notesOf) { showNotes = false; notesOf = it == null ? "" : it.Id; }
        bool quest = it != null && it.Kind == "quest" && items.FindAll(i => i.Kind == "quest").Count > 1;
        bool opts = it != null && it.Options.Count > 0;
        bool plugin = it != null && it.Kind == "bepinex" && it.Type == "plugin";
        orderLine.Visible = up.Visible = down.Visible = quest;
        settingsButton.Visible = plugin;
        uninstall.Visible = it != null;
        // from the right: Uninstall, the order buttons or Settings, then Update or Undo update, then Notes
        bool canUpdate = it != null && it.CanUpdate && it.UpdateVersion.Length > 0;
        bool canUndo = it != null && !canUpdate && it.UndoVersion.Length > 0;
        bool hasNotes = it != null && it.UpdateVersion.Length > 0;
        updateButton.Visible = canUpdate;
        undoButton.Visible = canUndo;
        notesButton.Visible = hasNotes;
        int right = S(Left_ + Wide);
        if (it != null) { uninstall.Left = right - uninstall.Width; right = uninstall.Left - S(6); }
        if (quest) { down.Left = right - down.Width; up.Left = down.Left - S(4) - up.Width; right = up.Left - S(6); }
        if (plugin) { settingsButton.Left = right - settingsButton.Width; right = settingsButton.Left - S(6); }
        foreach (Button b in new[] { canUpdate ? updateButton : canUndo ? undoButton : null, hasNotes ? notesButton : null })
        {
            if (b == null) continue;
            b.Left = right - b.Width;
            right = b.Left - S(6);
        }
        if (it != null)
        {
            tip.SetToolTip(updateButton, string.Format(ModsText.UpdateTip, it.UpdateVersion));
            tip.SetToolTip(undoButton, string.Format(ModsText.UndoTip, it.UndoVersion));
            tip.SetToolTip(notesButton, string.Format(ModsText.NotesTip, it.UpdateVersion));
        }
        if (!hasNotes) showNotes = false;
        detailHead.Width = Math.Max(S(40), right - S(Left_ + 1) - S(4));
        int top = quest ? 282 : 248, bottom = opts ? 320 : 350;
        details.Bounds = new Rectangle(S(Left_ + 1), S(top), S(Wide - 1), S(bottom - top));
        optionsPanel.Visible = opts;
        FillOptions(it);
        Enable();
        details.Clear();
        if (it == null)
        {
            detailHead.Text = "";
            return;
        }
        detailHead.Text = it.Author.Length > 0 ? string.Format(ModsText.By, it.Author) : "";
        if (showNotes)
        {
            // the release's notes, as the text they are (never read as a page or a link)
            Write(string.Format(ModsText.NotesHead, it.UpdateVersion), Ink);
            Write(it.UpdateNotes.Length > 0 ? it.UpdateNotes : ModsText.NotesNone, it.UpdateNotes.Length > 0 ? Soft : Dim);
            details.SelectionStart = 0;
            details.ScrollToCaret();
            return;
        }
        if (KindText(it).Length > 0) Write(KindText(it), Dim);
        // a line each: its problems (amber), what the list's short state stands for, who wins where it meets another mod,
        // the compile's warnings, then what it is; nothing is cut off (the box scrolls)
        foreach (string p in it.Problems) Write(p, Amber);
        if (it.Note.Length > 0) Write(it.Note, Ink);
        if (it.UpdateNote.Length > 0) Write(it.UpdateNote, it.UpdateProblem ? Amber : Ink);
        foreach (string c in it.Conflicts) Write(c, Ink);
        foreach (string w in it.Warnings) Write(w, Ink);
        if (it.Description.Length > 0) Write(it.Description, Soft);
        else if (details.TextLength == 0) Write(ModsText.NoDescription, Dim);
        if (it.UsedByText.Length > 0) Write(it.UsedByText, Soft);     // a library: the installed mods that need it
        if (it.Shares.Count > 0) Write(string.Format(ModsText.SharesFile, it.SharesText()).Trim(), Soft);
        details.SelectionStart = 0;
        details.ScrollToCaret();
    }

    // one line of the box below the list, in its color
    void Write(string text, Color color)
    {
        if (details.TextLength > 0) details.AppendText("\n");
        details.SelectionStart = details.TextLength;
        details.SelectionLength = 0;
        details.SelectionColor = color;
        details.AppendText(text);
        details.SelectionColor = details.ForeColor;
    }

    // the selected Quest mod's options as boxes: the mod's own names; its descriptions, and why one cannot be used or does
    // not fit this game build, in their tooltips (one that does not fit is amber)
    string optionsOf;
    void FillOptions(ModItem it)
    {
        string key = it == null ? "" : it.Id + "|" + string.Join(",", it.Options.ConvertAll(o => o.Id + (o.On ? "1" : "0") + o.Why).ToArray());
        if (key == optionsOf) return;
        optionsOf = key;
        optionsPanel.SuspendLayout();
        foreach (Control c in optionsPanel.Controls) c.Dispose();
        optionsPanel.Controls.Clear();
        if (it != null)
            foreach (ModOption o in it.Options)
            {
                var box = new CheckBox
                {
                    Text = o.Name, Checked = o.On, Enabled = o.Available, AutoSize = true, Font = new Font("Segoe UI", 9f),
                    ForeColor = o.Why.Length > 0 ? Amber : Soft, BackColor = Bg, FlatStyle = FlatStyle.Flat, Cursor = Cursors.Hand,
                    Margin = new Padding(0, 0, S(14), 0), UseMnemonic = false,
                };
                box.FlatAppearance.BorderColor = Edge;
                box.FlatAppearance.CheckedBackColor = Panel_;
                box.FlatAppearance.MouseOverBackColor = Panel_;
                string tipText = (o.Description + (o.Why.Length > 0 ? (o.Description.Length > 0 ? " " : "") + o.Why : "")).Trim();
                tip.SetToolTip(box, tipText);
                string id = it.Id, opt = o.Id;
                box.CheckedChanged += (s, e) => { if (!busy && Option != null) Option(id, opt, ((CheckBox)s).Checked); };
                optionsPanel.Controls.Add(box);
            }
        optionsPanel.ResumeLayout();
    }

    void Flip(ModItem it)
    {
        if (busy || Toggle == null) return;
        Toggle(it.Id, !it.Enabled);
    }

    // ------------------------------------------------------------------------------------------------ one row
    void DrawRow(object sender, DrawItemEventArgs e)
    {
        if (e.Index < 0 || e.Index >= shown.Count) return;
        ModItem it = shown[e.Index];
        Graphics g = e.Graphics;
        Rectangle r = e.Bounds;
        bool sel = (e.State & DrawItemState.Selected) != 0;
        using (var b = new SolidBrush(sel ? RowOn : ListBg)) g.FillRectangle(b, r);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        // the box
        int box = S(14), bx = r.X + S(9), by = r.Y + (r.Height - box) / 2;
        var br = new Rectangle(bx, by, box, box);
        using (var b = new SolidBrush(it.Enabled ? Panel_ : ListBg)) g.FillRectangle(b, br);
        using (var p = new Pen(it.Enabled ? Soft : Edge, 1f)) g.DrawRectangle(p, br);
        if (it.Enabled)
            using (var p = new Pen(Ink, Math.Max(1.6f, scale * 1.8f)))
                g.DrawLines(p, new[] { new PointF(bx + box * 0.22f, by + box * 0.52f), new PointF(bx + box * 0.42f, by + box * 0.74f), new PointF(bx + box * 0.80f, by + box * 0.28f) });
        g.SmoothingMode = SmoothingMode.None;
        var flags = TextFormatFlags.VerticalCenter | TextFormatFlags.SingleLine | TextFormatFlags.NoPrefix | TextFormatFlags.EndEllipsis;
        // the kind, a small label at the right
        string kind = it.Kind == "quest" ? ModsText.TagQuest : ModsText.TagBepInEx;
        Size ks = TextRenderer.MeasureText(kind, tagFont);
        var tag = new Rectangle(r.Right - S(8) - ks.Width - S(6), r.Y + (r.Height - S(16)) / 2, ks.Width + S(6), S(16));
        using (var p = new Pen(Edge, 1f)) g.DrawRectangle(p, tag);
        TextRenderer.DrawText(g, kind, tagFont, tag, Dim, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine);
        // the state, before it
        int stateRight = tag.Left - S(10), stateW = 0;
        // the row's own state comes first; without one, what its update says ("4.3.1 available")
        string state = it.State.Length > 0 ? it.State : it.UpdateState;
        if (state.Length > 0)
        {
            stateW = Math.Min(S(190), TextRenderer.MeasureText(state, smallFont).Width + S(2));
            Color c = it.State.Length > 0 ? (it.Problem ? Amber : Dim) : it.UpdateProblem ? Dim : Soft;
            TextRenderer.DrawText(g, state, smallFont, new Rectangle(stateRight - stateW, r.Y, stateW, r.Height), c, flags | TextFormatFlags.Right);
        }
        // the name and its version
        int x = r.X + S(32), right = stateRight - stateW - S(10);
        string ver = it.Version.Length > 0 ? string.Format(ModsText.Version, it.Version) : ModsText.NoVersion;
        int vw = TextRenderer.MeasureText(ver, smallFont).Width;
        int nw = Math.Min(TextRenderer.MeasureText(it.Name, nameFont).Width, Math.Max(S(40), right - x - vw - S(6)));
        TextRenderer.DrawText(g, it.Name, nameFont, new Rectangle(x, r.Y, nw, r.Height), it.Enabled ? Ink : Dim, flags);
        TextRenderer.DrawText(g, ver, smallFont, new Rectangle(x + nw + S(4), r.Y, Math.Max(0, right - x - nw - S(4)), r.Height), Dim, flags);
    }
}

// one setting of a plugin, as gui.py `mods settings ID` gives it, with the editor the view made for it
internal sealed class PluginSetting
{
    public string Ref = "", Section = "", Key = "", Kind = "", Value = "", Default, Description = "", Low = "", High = "";
    public bool ReadOnly;
    public List<string> Choices = new List<string>();
    public Control Editor;                       // CheckBox, ComboBox, or TextBox
    public string Initial = "";                  // the editor's value as shown: only what differs from it is saved
}

// a label that wraps like a text box (a long word breaks too), so nothing of a mod's text is cut off
internal sealed class WrapLabel : Control
{
    public const TextFormatFlags Flags = TextFormatFlags.WordBreak | TextFormatFlags.TextBoxControl | TextFormatFlags.NoPrefix;

    public WrapLabel()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.ResizeRedraw, true);
        TabStop = false;
    }

    public static int Measure(string text, Font font, int width)
    {
        return TextRenderer.MeasureText(text.Length > 0 ? text : " ", font, new Size(Math.Max(1, width), int.MaxValue), Flags).Height;
    }

    public bool Center;                          // each line centered

    protected override void OnPaint(PaintEventArgs e)
    {
        e.Graphics.Clear(BackColor);
        TextRenderer.DrawText(e.Graphics, Text, Font, ClientRectangle, ForeColor, BackColor, Center ? Flags | TextFormatFlags.HorizontalCenter : Flags);
    }
}

// The Settings view of a BepInEx plugin (its BepInEx\config\<GUID>.cfg; gui.py reads and writes it, see modman.py
// settings): every setting with its name, its description below, and an editor at the right (a box for true or false,
// a list for a set of values, a text box otherwise, with Browse... for a folder). Save sends what changed; Cancel goes
// back without a change; Defaults puts each default in its editor (saved only with Save). Retubed.cs shows it in place
// of the Mods page, at the same size; the settings scroll when there are more than fit.
internal sealed class SettingsView : Panel
{
    static readonly Color Bg = Color.FromArgb(43, 43, 43), Panel_ = Color.FromArgb(60, 60, 60), Edge = Color.FromArgb(98, 98, 98);
    static readonly Color Ink = Color.FromArgb(236, 236, 236), Soft = Color.FromArgb(206, 206, 206), Dim = Color.FromArgb(150, 150, 150);
    static readonly Color ListBg = Color.FromArgb(34, 34, 34), Amber = Color.FromArgb(240, 180, 70);
    static readonly Color Accent = Color.FromArgb(228, 228, 228), AccentOver = Color.White, OnAccent = Color.FromArgb(30, 30, 30);
    const int Left_ = 32, Wide = 560 - 2 * Left_, NameW = 180;

    readonly float scale;
    readonly Label title, sub, status;
    readonly WrapLabel message;
    readonly Panel frame, body;
    readonly Button save, cancel, defaults;
    readonly Font nameFont, textFont, smallFont, sectionFont;
    readonly ToolTip tip = new ToolTip { InitialDelay = 300, AutoPopDelay = 30000 };
    readonly List<PluginSetting> entries = new List<PluginSetting>();
    bool busy, canSave;
    string note = "", more = "";

    public string Id = "", ModName = "";
    public Action<string, List<string[]>> SaveChanges;     // the plugin's id, [ref, value] of each value that changed
    public Action Cancel;

    public SettingsView(float scale)
    {
        this.scale = scale;
        BackColor = Bg;
        ForeColor = Ink;
        nameFont = new Font("Segoe UI", 9.5f);
        textFont = new Font("Segoe UI", 9f);
        smallFont = new Font("Segoe UI", 8.5f);
        sectionFont = new Font("Segoe UI Semibold", 9f);

        title = Text_(ModsText.SettingsTitle, new Font("Segoe UI Semibold", 20f), Ink, Left_, 14, Wide, 42);
        sub = Text_("", new Font("Segoe UI", 9f), Dim, Left_ + 1, 54, Wide, 18);
        sub.AutoEllipsis = true;
        frame = new Panel { BackColor = Edge, Bounds = new Rectangle(S(Left_), S(76), S(Wide), S(270)), Padding = new Padding(1) };
        body = new Panel { BackColor = ListBg, Dock = DockStyle.Fill, AutoScroll = true };
        frame.Controls.Add(body);
        message = new WrapLabel { Font = new Font("Segoe UI", 9.5f), ForeColor = Dim, BackColor = ListBg, Visible = false, Center = true };
        Controls.Add(frame);

        int x = S(Left_);
        save = MakeButton(ModsText.Save, true, ref x, DoSave);
        cancel = MakeButton(ModsText.Cancel, false, ref x, DoCancel);
        defaults = MakeButton(ModsText.Defaults, false, ref x, DoDefaults);
        tip.SetToolTip(defaults, ModsText.DefaultsTip);
        status = Text_("", new Font("Segoe UI", 9f), Dim, Left_ + 1, 402, Wide, 20);
        status.AutoEllipsis = true;
    }

    int S(float v) { return (int)Math.Round(v * scale); }

    Label Text_(string text, Font font, Color color, int x, int y, int w, int h)
    {
        var l = new Label
        {
            Text = text, Font = font, ForeColor = color, BackColor = Bg, AutoSize = false, UseMnemonic = false,
            Bounds = new Rectangle(S(x), S(y), S(w), S(h)),
        };
        Controls.Add(l);
        return l;
    }

    Button MakeButton(string text, bool primary, ref int x, Action act)
    {
        var b = new Button
        {
            Text = text, FlatStyle = FlatStyle.Flat, Font = new Font("Segoe UI Semibold", 10f), Height = S(38), Top = S(356),
            Cursor = Cursors.Hand, UseVisualStyleBackColor = false, BackColor = primary ? Accent : Panel_, ForeColor = primary ? OnAccent : Ink,
        };
        b.Width = Math.Max(S(84), TextRenderer.MeasureText(text, b.Font).Width + S(22));
        b.Left = x;
        x += b.Width + S(8);
        b.FlatAppearance.BorderSize = primary ? 0 : 1;
        b.FlatAppearance.BorderColor = Edge;
        b.FlatAppearance.MouseOverBackColor = primary ? AccentOver : Color.FromArgb(76, 76, 76);
        b.FlatAppearance.MouseDownBackColor = primary ? Accent : Color.FromArgb(50, 50, 50);
        b.Click += (s, e) => { if (!busy) act(); };
        Controls.Add(b);
        return b;
    }

    static T Get<T>(IDictionary d, string key, T fallback)
    {
        if (d == null || !d.Contains(key) || d[key] == null) return fallback;
        try { return (T)Convert.ChangeType(d[key], typeof(T)); } catch (Exception) { return fallback; }
    }

    public bool IsBusy { get { return busy; } }

    // gui.py mods settings ID: its "settings" block
    public void Fill(IDictionary s)
    {
        entries.Clear();
        Id = Get(s, "id", "");
        ModName = Get(s, "name", "");
        string version = Get(s, "version", "");
        sub.Text = ModName + (version.Length > 0 ? "  " + string.Format(ModsText.Version, version) : "");
        tip.SetToolTip(sub, Get(s, "file", ""));
        canSave = Get(s, "can_save", false);
        note = Get(s, "note", "");
        more = Get(s, "more", "");
        var list = s != null && s.Contains("entries") ? s["entries"] as IEnumerable : null;
        if (list != null)
            foreach (object o in list)
            {
                var d = o as IDictionary;
                if (d == null) continue;
                var p = new PluginSetting
                {
                    Ref = Get(d, "ref", ""), Section = Get(d, "section", ""), Key = Get(d, "key", ""), Kind = Get(d, "kind", "text"),
                    Value = Get(d, "value", ""), Default = d.Contains("default") && d["default"] != null ? d["default"].ToString() : null,
                    Description = Get(d, "description", ""), Low = Get(d, "low", ""), High = Get(d, "high", ""),
                    ReadOnly = Get(d, "readonly", false),
                };
                var ch = d.Contains("choices") ? d["choices"] as IEnumerable : null;
                if (ch != null && !(d["choices"] is string)) foreach (object c in ch) if (c != null) p.Choices.Add(c.ToString());
                entries.Add(p);
            }
        string msg = Get(s, "message", "");
        message.Text = msg;
        message.Visible = entries.Count == 0;
        // nothing to change: one button, Back (Save and Defaults would do nothing)
        save.Visible = defaults.Visible = entries.Count > 0;
        cancel.Text = entries.Count > 0 ? ModsText.Cancel : ModsText.Back;
        cancel.Width = Math.Max(S(84), TextRenderer.MeasureText(cancel.Text, cancel.Font).Width + S(22));
        cancel.Left = entries.Count > 0 ? save.Right + S(8) : save.Left;
        defaults.Left = cancel.Right + S(8);
        Build();
        Say(note, false);
        busy = false;
        Enable();
    }

    void Enable()
    {
        save.Enabled = !busy && canSave;
        save.BackColor = save.Enabled ? Accent : Panel_;           // a Save that cannot be pressed does not look like one
        defaults.Enabled = !busy && canSave && entries.Exists(p => p.Default != null && !p.ReadOnly);
        cancel.Enabled = !busy;
        body.Enabled = !busy;
    }

    public void Busy(bool now)
    {
        busy = now;
        Enable();
    }

    // the line under the buttons: a note, or why Save did not work (amber)
    public void Say(string text, bool problem)
    {
        status.Text = text ?? "";
        status.ForeColor = problem ? Amber : Dim;
        tip.SetToolTip(status, text ?? "");
    }

    // ------------------------------------------------------------------------------------------------ the rows
    void Build()
    {
        body.SuspendLayout();
        body.AutoScrollPosition = new Point(0, 0);
        var old = new List<Control>();
        foreach (Control c in body.Controls) if (c != message) old.Add(c);
        body.Controls.Clear();
        foreach (Control c in old) c.Dispose();
        // the message, when there is no list: in the middle of the frame, wrapped
        body.Controls.Add(message);
        int mw = frame.Width - S(48), mh = WrapLabel.Measure(message.Text, message.Font, mw);
        message.Bounds = new Rectangle(S(24), Math.Max(S(8), (frame.Height - mh) / 2), mw, mh);
        int inner = frame.Width - 2 - SystemInformation.VerticalScrollBarWidth;
        int pad = S(12), nameW = S(NameW), edX = pad + nameW + S(12), edW = inner - edX - pad, y = S(10);
        string section = null;
        foreach (PluginSetting p in entries)
        {
            if (p.Section != section)
            {
                section = p.Section;
                if (section.Length > 0)
                {
                    if (y > S(10)) y += S(4);
                    y += Wrap(section, sectionFont, Dim, pad, y, inner - 2 * pad).Height + S(8);
                }
            }
            var name = Wrap(p.Key, nameFont, ReadOnlyColor(p, Ink), pad, y + S(3), nameW);
            tip.SetToolTip(name, p.Default == null ? "" : p.Default.Length == 0 ? ModsText.DefaultEmpty : string.Format(ModsText.DefaultValue, p.Default));
            Control ed = Editor(p, edX, y, edW);
            y = Math.Max(name.Bottom, ed.Bottom) + S(4);
            if (p.Description.Length > 0) y = Wrap(p.Description, smallFont, Dim, pad, y, inner - 2 * pad).Bottom;
            y += S(14);
        }
        if (more.Length > 0) y = Wrap(more, smallFont, Dim, pad, y, inner - 2 * pad).Bottom + S(10);
        if (entries.Count > 0) body.Controls.Add(new Panel { Bounds = new Rectangle(0, y, 1, 1), BackColor = ListBg });   // room below the last
        body.ResumeLayout();
    }

    static Color ReadOnlyColor(PluginSetting p, Color c) { return p.ReadOnly ? Dim : c; }

    WrapLabel Wrap(string text, Font font, Color color, int x, int y, int w)
    {
        var l = new WrapLabel { Text = text, Font = font, ForeColor = color, BackColor = ListBg };
        l.Bounds = new Rectangle(x, y, w, WrapLabel.Measure(text, font, w));
        body.Controls.Add(l);
        return l;
    }

    Control Editor(PluginSetting p, int x, int y, int w)
    {
        Control ed;
        if (p.Kind == "bool")
        {
            var box = new CheckBox
            {
                Checked = p.Value == "true", AutoSize = true, BackColor = ListBg, FlatStyle = FlatStyle.Flat, Cursor = Cursors.Hand,
                Location = new Point(x, y + S(4)), Enabled = !p.ReadOnly,
            };
            box.FlatAppearance.BorderColor = Edge;
            box.FlatAppearance.CheckedBackColor = Panel_;
            box.FlatAppearance.MouseOverBackColor = Panel_;
            ed = box;
        }
        else if (p.Kind == "choice" && p.Choices.Count > 0)
        {
            var combo = new ComboBox
            {
                DropDownStyle = ComboBoxStyle.DropDownList, FlatStyle = FlatStyle.Flat, BackColor = Panel_, ForeColor = Ink,
                Font = textFont, Location = new Point(x, y), Width = w, Enabled = !p.ReadOnly, MaxDropDownItems = 12,
            };
            foreach (string c in p.Choices) combo.Items.Add(c);
            combo.SelectedIndex = Math.Max(0, p.Choices.FindIndex(c => string.Equals(c, p.Value, StringComparison.OrdinalIgnoreCase)));
            // the wheel scrolls the settings, not the value, unless the list is open
            combo.MouseWheel += (s, e) =>
            {
                if (combo.DroppedDown) return;
                var he = e as HandledMouseEventArgs;
                if (he != null) he.Handled = true;
                body.AutoScrollPosition = new Point(0, Math.Max(0, -body.AutoScrollPosition.Y - e.Delta));
            };
            ed = combo;
        }
        else
        {
            int browseW = 0;
            if (p.Kind == "folder" && !p.ReadOnly)
            {
                var b = new Button
                {
                    Text = ModsText.Browse, FlatStyle = FlatStyle.Flat, Font = smallFont, Cursor = Cursors.Hand, UseVisualStyleBackColor = false,
                    BackColor = Panel_, ForeColor = Ink, Height = S(24),
                };
                b.Width = TextRenderer.MeasureText(ModsText.Browse, smallFont).Width + S(18);
                b.FlatAppearance.BorderColor = Edge;
                b.FlatAppearance.MouseOverBackColor = Color.FromArgb(76, 76, 76);
                b.FlatAppearance.MouseDownBackColor = Color.FromArgb(50, 50, 50);
                b.Location = new Point(x + w - b.Width, y);
                b.Click += (s, e) => { if (!busy) Browse(p); };
                body.Controls.Add(b);
                browseW = b.Width + S(6);
            }
            var text = new TextBox
            {
                Text = p.Value, BorderStyle = BorderStyle.FixedSingle, BackColor = Panel_, ForeColor = ReadOnlyColor(p, Ink), Font = textFont,
                Location = new Point(x, y), Width = w - browseW, ReadOnly = p.ReadOnly, MaxLength = 100000,
            };
            if ((p.Kind == "int" || p.Kind == "number") && !p.ReadOnly)
            {
                // a number that BepInEx would not take is amber (Save says why)
                text.ForeColor = NumberOk(p, text.Text) ? Ink : Amber;
                text.TextChanged += (s, e) => text.ForeColor = NumberOk(p, text.Text) ? Ink : Amber;
            }
            ed = text;
        }
        body.Controls.Add(ed);
        p.Editor = ed;
        p.Initial = ValueOf(p);
        return ed;
    }

    static bool NumberOk(PluginSetting p, string s)
    {
        s = s.Trim();
        double v;
        if (p.Kind == "int" ? !Regex.IsMatch(s, @"^[+-]?\d+$") : false) return false;
        if (!double.TryParse(s, NumberStyles.Float, CultureInfo.InvariantCulture, out v) || double.IsNaN(v) || double.IsInfinity(v)) return false;
        double lo, hi;
        if (double.TryParse(p.Low, NumberStyles.Float, CultureInfo.InvariantCulture, out lo) && v < lo) return false;
        if (double.TryParse(p.High, NumberStyles.Float, CultureInfo.InvariantCulture, out hi) && v > hi) return false;
        return true;
    }

    static string ValueOf(PluginSetting p)
    {
        var box = p.Editor as CheckBox;
        if (box != null) return box.Checked ? "true" : "false";
        var combo = p.Editor as ComboBox;
        if (combo != null) return combo.SelectedItem == null ? "" : combo.SelectedItem.ToString();
        return p.Editor == null ? p.Value : p.Editor.Text;
    }

    static void Put(PluginSetting p, string value)
    {
        var box = p.Editor as CheckBox;
        var combo = p.Editor as ComboBox;
        if (box != null) box.Checked = string.Equals(value.Trim(), "true", StringComparison.OrdinalIgnoreCase);
        else if (combo != null)
        {
            int i = p.Choices.FindIndex(c => string.Equals(c, value.Trim(), StringComparison.OrdinalIgnoreCase));
            if (i >= 0) combo.SelectedIndex = i;
        }
        else if (p.Editor != null) p.Editor.Text = value;
    }

    void Browse(PluginSetting p)
    {
        using (var d = new FolderBrowserDialog { Description = string.Format(ModsText.BrowseTitle, p.Key), ShowNewFolderButton = false })
        {
            string now = ValueOf(p).Trim();
            try { if (now.Length > 0 && Directory.Exists(now)) d.SelectedPath = now; } catch (Exception) { }
            if (d.ShowDialog(FindForm()) == DialogResult.OK) Put(p, d.SelectedPath);
        }
    }

    // ------------------------------------------------------------------------------------------------ the buttons
    void DoSave()
    {
        if (busy || !canSave || SaveChanges == null) return;
        var changed = new List<string[]>();
        foreach (PluginSetting p in entries)
        {
            if (p.ReadOnly || p.Editor == null) continue;
            string v = ValueOf(p);
            if (v != p.Initial) changed.Add(new[] { p.Ref, v });
        }
        SaveChanges(Id, changed);
    }

    void DoCancel()
    {
        if (!busy && Cancel != null) Cancel();
    }

    void DoDefaults()
    {
        if (busy || !canSave) return;
        foreach (PluginSetting p in entries)
            if (p.Default != null && !p.ReadOnly) Put(p, p.Default);
    }

    // tests (Retubed.cs --auto): set=KEY=VALUE (or SECTION/KEY=VALUE), defaults, save, cancel -> true when taken; the
    // setting that was set is scrolled into view
    public bool Auto(string t)
    {
        if (t == "save") { DoSave(); return true; }
        if (t == "cancel") { DoCancel(); return true; }
        if (t == "defaults") { DoDefaults(); return true; }
        if (!t.StartsWith("set=")) return false;
        string rest = t.Substring(4);
        int eq = rest.IndexOf('=');
        if (eq < 0) return false;
        string key = rest.Substring(0, eq), value = rest.Substring(eq + 1);
        PluginSetting p = entries.Find(e => string.Equals(e.Key, key, StringComparison.OrdinalIgnoreCase))
                          ?? entries.Find(e => string.Equals(e.Section + "/" + e.Key, key, StringComparison.OrdinalIgnoreCase));
        if (p == null || p.Editor == null) return false;
        Put(p, value);
        p.Editor.Focus();
        body.ScrollControlIntoView(p.Editor);
        return true;
    }
}

// one mod of the mod list, as gui.py `mods browse` gives it ("browse", "items"; recomp/release/modbrowse.py item)
internal sealed class BrowseItem
{
    public string Id = "", Kind = "", Name = "", Author = "", Description = "", License = "", Home = "", Version = "";
    public string Installed = "";                // the installed version ("" when it is not installed, or has none)
    public string Action = "";                   // "install", "update", or "" (installed and current, or it cannot be)
    public string State = "", Why = "", Tested = "";
    public bool IsInstalled, Problem, Untested;
    public List<string> Tags = new List<string>(), Needs = new List<string>();
    public string Haystack = "";                 // what the search looks in: name, author, description, tags, lower case
}

// The mod list (Mod browser on the Mods page; gui.py mods browse, modbrowse.py): every mod of the project's list
//   a row      Name  v1.1.0  by author                      state   [BepInEx]
//              its one-line description
//   top right  a search box: a mod whose name, author, description, or tags hold every word typed
//   below      the selected mod: why it cannot be installed (amber), its description, the version installed, what it
//              needs, the game build it was tested on, its license and tags; Home page opens its GitHub page
//   buttons    Install (Update for a newer version of an installed mod; Enter too), Refresh, Back (Esc too)
// Everything it shows is plain text from the list, never read as a page or a link. It changes nothing itself:
// Retubed.cs runs gui.py (the Action fields) and calls Fill with the result, in place of the Mods page, at its size.
internal sealed class BrowseView : Panel
{
    static readonly Color Bg = Color.FromArgb(43, 43, 43), Panel_ = Color.FromArgb(60, 60, 60), Edge = Color.FromArgb(98, 98, 98);
    static readonly Color Ink = Color.FromArgb(236, 236, 236), Soft = Color.FromArgb(206, 206, 206), Dim = Color.FromArgb(150, 150, 150);
    static readonly Color ListBg = Color.FromArgb(34, 34, 34), RowOn = Color.FromArgb(62, 62, 62), Amber = Color.FromArgb(240, 180, 70);
    static readonly Color Accent = Color.FromArgb(228, 228, 228), AccentOver = Color.White, OnAccent = Color.FromArgb(30, 30, 30);
    const int Left_ = 32, Wide = 560 - 2 * Left_, RowH = 40, Rows = 4;

    readonly float scale;
    readonly Label title, message, detailHead, status;
    readonly TextBox search;
    readonly Panel frame;
    readonly ListBox list;
    readonly RichTextBox details;
    readonly Button install, refresh, back, home;
    readonly Font nameFont, smallFont, tagFont;
    readonly List<BrowseItem> all = new List<BrowseItem>(), shown = new List<BrowseItem>();
    readonly ToolTip tip = new ToolTip { InitialDelay = 300, AutoPopDelay = 30000 };
    bool busy, running, settling;
    string state = "", line = "";

    public Action<string> InstallMod;            // a mod's id: it, and what it needs first, installed
    public Action<string> OpenHome;              // the selected mod's home page (an https address on github.com)
    public Action RefreshList, Back;
    public Action Selected;                      // tests: a picture of what selecting shows

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, string lParam);
    const int EM_SETCUEBANNER = 0x1501;

    public BrowseView(float scale)
    {
        this.scale = scale;
        BackColor = Bg;
        ForeColor = Ink;
        nameFont = new Font("Segoe UI", 9.5f);
        smallFont = new Font("Segoe UI", 8.5f);
        tagFont = new Font("Segoe UI", 7.5f);

        title = Text_(ModsText.ListTitle, new Font("Segoe UI Semibold", 20f), Ink, Left_, 14, 240, 42);
        search = new TextBox
        {
            Font = new Font("Segoe UI", 9.5f), BorderStyle = BorderStyle.FixedSingle, BackColor = Panel_, ForeColor = Ink,
            MaxLength = 100, Width = S(200), Top = S(28),
        };
        search.Left = S(Left_ + Wide) - search.Width;
        search.HandleCreated += (s, e) => { try { SendMessage(search.Handle, EM_SETCUEBANNER, (IntPtr)1, ModsText.Search); } catch (Exception) { } };
        search.TextChanged += (s, e) => { if (!settling) Show_(CurrentId); };
        search.KeyDown += (s, e) =>
        {
            if (e.KeyCode != Keys.Down || shown.Count == 0) return;
            e.SuppressKeyPress = e.Handled = true;              // down into the list
            list.Focus();
            if (list.SelectedIndex < 0) list.SelectedIndex = 0;
        };
        Controls.Add(search);

        // the list: rows of two lines in a thin frame; a message in its place when there is nothing to list
        frame = new Panel { BackColor = Edge, Bounds = new Rectangle(S(Left_), S(62), S(Wide), S(RowH * Rows + 2)), Padding = new Padding(1) };
        list = new ListBox
        {
            Font = nameFont, DrawMode = DrawMode.OwnerDrawFixed, BorderStyle = BorderStyle.None, BackColor = ListBg,
            ForeColor = Ink, Dock = DockStyle.Fill, IntegralHeight = false,
        };
        list.ItemHeight = Math.Min(255, S(RowH));
        list.DrawItem += DrawRow;
        list.SelectedIndexChanged += (s, e) => { ShowDetails(); if (!settling && Selected != null) Selected(); };
        frame.Controls.Add(list);
        message = new Label
        {
            Font = new Font("Segoe UI", 9.5f), ForeColor = Dim, BackColor = ListBg, TextAlign = ContentAlignment.MiddleCenter,
            Dock = DockStyle.Fill, UseMnemonic = false, Visible = false, Padding = new Padding(S(24), 0, S(24), 0),
        };
        frame.Controls.Add(message);
        message.BringToFront();
        Controls.Add(frame);

        // below the list: who made the selected mod (Home page at the right), then everything about it, scrolling
        detailHead = Text_("", smallFont, Dim, Left_ + 1, 232, Wide, 18);
        detailHead.AutoEllipsis = true;
        home = new Button
        {
            Text = ModsText.HomePage, FlatStyle = FlatStyle.Flat, Font = smallFont, Cursor = Cursors.Hand, UseVisualStyleBackColor = false,
            BackColor = Panel_, ForeColor = Ink, Visible = false, Top = S(228), Height = S(24),
        };
        home.Width = Math.Max(S(54), TextRenderer.MeasureText(ModsText.HomePage, smallFont).Width + S(18));
        home.Left = S(Left_ + Wide) - home.Width;
        home.FlatAppearance.BorderColor = Edge;
        home.FlatAppearance.MouseOverBackColor = Color.FromArgb(76, 76, 76);
        home.FlatAppearance.MouseDownBackColor = Color.FromArgb(50, 50, 50);
        home.Click += (s, e) => { BrowseItem it = Current; if (!busy && it != null && SafeHome(it.Home) && OpenHome != null) OpenHome(it.Home); };
        Controls.Add(home);
        details = new RichTextBox
        {
            ReadOnly = true, BorderStyle = BorderStyle.None, BackColor = Bg, ForeColor = Soft, Font = new Font("Segoe UI", 9f),
            ScrollBars = RichTextBoxScrollBars.Vertical, DetectUrls = false, TabStop = false, WordWrap = true,
            Bounds = new Rectangle(S(Left_ + 1), S(256), S(Wide - 1), S(94)), Cursor = Cursors.Default,
        };
        Controls.Add(details);

        int x = S(Left_);
        install = MakeButton(ModsText.InstallMod, true, ref x, DoInstall);
        int w = Math.Max(install.Width, TextRenderer.MeasureText(ModsText.Update, install.Font).Width + S(22));   // Install or Update
        x += w - install.Width;
        install.Width = w;
        refresh = MakeButton(ModsText.Refresh, false, ref x, () => { if (RefreshList != null) RefreshList(); });
        back = MakeButton(ModsText.Back, false, ref x, () => { if (Back != null) Back(); });
        status = Text_("", new Font("Segoe UI", 9f), Dim, Left_ + 1, 402, Wide, 20);
        status.AutoEllipsis = true;
        Show_(null);
    }

    int S(float v) { return (int)Math.Round(v * scale); }

    Label Text_(string text, Font font, Color color, int x, int y, int w, int h)
    {
        var l = new Label
        {
            Text = text, Font = font, ForeColor = color, BackColor = Bg, AutoSize = false, UseMnemonic = false,
            Bounds = new Rectangle(S(x), S(y), S(w), S(h)),
        };
        Controls.Add(l);
        return l;
    }

    Button MakeButton(string text, bool primary, ref int x, Action act)
    {
        var b = new Button
        {
            Text = text, FlatStyle = FlatStyle.Flat, Font = new Font("Segoe UI Semibold", 10f), Height = S(38), Top = S(356),
            Cursor = Cursors.Hand, UseVisualStyleBackColor = false, BackColor = primary ? Accent : Panel_, ForeColor = primary ? OnAccent : Ink,
        };
        b.Width = Math.Max(S(84), TextRenderer.MeasureText(text, b.Font).Width + S(22));
        b.Left = x;
        x += b.Width + S(8);
        b.FlatAppearance.BorderSize = primary ? 0 : 1;
        b.FlatAppearance.BorderColor = Edge;
        b.FlatAppearance.MouseOverBackColor = primary ? AccentOver : Color.FromArgb(76, 76, 76);
        b.FlatAppearance.MouseDownBackColor = primary ? Accent : Color.FromArgb(50, 50, 50);
        b.Click += (s, e) => { if (!busy) act(); };
        Controls.Add(b);
        return b;
    }

    static T Get<T>(IDictionary d, string key, T fallback)
    {
        if (d == null || !d.Contains(key) || d[key] == null) return fallback;
        try { return (T)Convert.ChangeType(d[key], typeof(T)); } catch (Exception) { return fallback; }
    }

    static List<string> Strings(IDictionary d, string key)
    {
        var list = new List<string>();
        var e = d != null && d.Contains(key) ? d[key] as IEnumerable : null;
        if (e != null && !(d[key] is string)) foreach (object o in e) if (o != null) list.Add(o.ToString());
        return list;
    }

    // a home page opened only when it is an https address on github.com (gui.py sends no other; checked again here)
    public static bool SafeHome(string url)
    {
        Uri u;
        return !string.IsNullOrEmpty(url) && Uri.TryCreate(url, UriKind.Absolute, out u) && u.Scheme == Uri.UriSchemeHttps
               && string.Equals(u.Host, "github.com", StringComparison.OrdinalIgnoreCase) && u.UserInfo.Length == 0 && u.IsDefaultPort;
    }

    public BrowseItem Current { get { int i = list.SelectedIndex; return i >= 0 && i < shown.Count ? shown[i] : null; } }
    string CurrentId { get { BrowseItem it = Current; return it != null ? it.Id : null; } }
    public bool IsBusy { get { return busy; } }
    public int Count { get { return all.Count; } }

    // what the line under the buttons says about the list itself: the game is running (Install is refused then)
    public string Note { get { return running && (state == "ok" || state == "empty") ? line : ""; } }

    public BrowseItem Find(string id)
    {
        return all.Find(i => string.Equals(i.Id, id, StringComparison.OrdinalIgnoreCase));
    }

    // the result of gui.py mods browse (or mods browse install): its "browse" block. The selection stays on the same
    // mod; select: another mod's id to select instead. Without a "browse" block the list stays as it was.
    public void Fill(IDictionary res, string select = null)
    {
        string keep = select ?? CurrentId;
        IDictionary b = res != null && res.Contains("browse") ? res["browse"] as IDictionary : null;
        if (b == null) { Show_(keep); return; }
        state = Get(b, "state", "");
        line = Get(b, "line", "");
        running = Get(b, "running", false);
        all.Clear();
        var items = b.Contains("items") ? b["items"] as IEnumerable : null;
        if (items != null)
            foreach (object o in items)
            {
                var d = o as IDictionary;
                if (d == null) continue;
                var it = new BrowseItem
                {
                    Id = Get(d, "id", ""), Kind = Get(d, "kind", ""), Name = Get(d, "name", ""), Author = Get(d, "author", ""),
                    Description = Get(d, "description", ""), License = Get(d, "license", ""), Home = Get(d, "home", ""),
                    Version = Get(d, "version", ""), Installed = Get(d, "installed", ""), Action = Get(d, "action", ""),
                    State = Get(d, "state", ""), Why = Get(d, "why", ""), Tested = Get(d, "tested", ""),
                    Problem = Get(d, "problem", false), Untested = Get(d, "untested", false),
                    IsInstalled = d.Contains("row") && d["row"] != null, Tags = Strings(d, "tags"), Needs = Strings(d, "needs"),
                };
                it.Haystack = (it.Name + "\n" + it.Author + "\n" + it.Description + "\n" + string.Join(" ", it.Tags.ToArray())).ToLowerInvariant();
                all.Add(it);
            }
        Show_(keep);
    }

    void Show_(string keep)
    {
        settling = true;
        shown.Clear();
        string[] words = search.Text.ToLowerInvariant().Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
        foreach (BrowseItem it in all)
            if (Array.TrueForAll(words, w => it.Haystack.Contains(w))) shown.Add(it);
        list.BeginUpdate();
        list.Items.Clear();
        foreach (BrowseItem it in shown) list.Items.Add(it.Name);
        list.EndUpdate();
        list.SelectedIndex = keep == null ? -1 : shown.FindIndex(i => i.Id == keep);
        // in the list's place: why there is no list, or that the search left none
        string msg = state.Length > 0 && state != "ok" && state != "empty" ? (line.Length > 0 ? line : ModsText.Failed)
                   : state.Length > 0 && all.Count == 0 ? ModsText.ListEmpty
                   : all.Count > 0 && shown.Count == 0 ? ModsText.ListNoMatch : "";
        message.Text = msg;
        message.Visible = msg.Length > 0;
        settling = false;
        ShowDetails();
    }

    public bool Select(string id)
    {
        int at = shown.FindIndex(i => string.Equals(i.Id, id, StringComparison.OrdinalIgnoreCase));
        if (at < 0 && Find(id) != null && search.Text.Length > 0)
        {
            search.Text = "";                    // the search hid it
            at = shown.FindIndex(i => string.Equals(i.Id, id, StringComparison.OrdinalIgnoreCase));
        }
        if (at < 0) return false;
        list.SelectedIndex = at;
        return true;
    }

    // tests: text typed into the search box
    public void SearchFor(string text) { search.Text = text ?? ""; }

    public void Busy(bool now, string text = null)
    {
        busy = now;
        if (text != null) Say(text);
        Enable();
        list.Invalidate();
    }

    // the line under the buttons: always one line (several: the first, and how many more, all of them in its tooltip)
    public void Say(string text, string summary = null)
    {
        var lines = new List<string>();
        foreach (string l in (text ?? "").Split('\n')) if (l.Trim().Length > 0) lines.Add(l.Trim());
        status.Text = summary ?? (lines.Count == 0 ? "" : lines.Count == 1 ? lines[0] : string.Format(ModsText.StatusMore, lines[0], lines.Count - 1));
        tip.SetToolTip(status, lines.Count > 1 || summary != null ? string.Join("\n", lines.ToArray()) : "");
    }

    void Enable()
    {
        BrowseItem it = Current;
        bool can = !busy && !running && it != null && it.Action.Length > 0;
        install.Text = it != null && it.Action == "update" ? ModsText.Update : ModsText.InstallMod;
        install.Enabled = can;
        install.BackColor = can ? Accent : Panel_;           // an Install that cannot be pressed does not look like one
        list.Enabled = search.Enabled = refresh.Enabled = back.Enabled = home.Enabled = !busy;
    }

    void DoInstall()
    {
        BrowseItem it = Current;
        if (busy || running || it == null || it.Action.Length == 0 || InstallMod == null) return;
        InstallMod(it.Id);
    }

    // Enter installs the selected mod (from the list or the search box), Esc goes back
    protected override bool ProcessCmdKey(ref Message msg, Keys keyData)
    {
        if (Visible && keyData == Keys.Escape)
        {
            if (!busy && Back != null) Back();
            return true;
        }
        if (Visible && keyData == Keys.Enter && (list.Focused || search.Focused))
        {
            DoInstall();
            return true;
        }
        return base.ProcessCmdKey(ref msg, keyData);
    }

    static string Names(List<string> names)
    {
        if (names.Count <= 2) return string.Join(ModsText.And, names.ToArray());
        return string.Join(ModsText.ListComma, names.GetRange(0, names.Count - 1).ToArray()) + ModsText.ListLast + names[names.Count - 1];
    }

    void ShowDetails()
    {
        BrowseItem it = Current;
        home.Visible = it != null && SafeHome(it.Home);
        tip.SetToolTip(home, it != null ? it.Home : "");
        detailHead.Width = (home.Visible ? home.Left - S(6) : S(Left_ + Wide)) - S(Left_ + 1);
        details.Clear();
        Enable();
        if (it == null)
        {
            detailHead.Text = "";
            return;
        }
        detailHead.Text = it.Author.Length > 0 ? string.Format(ModsText.By, it.Author) : "";
        // a line each, nothing cut off (the box scrolls): why it cannot be installed, what it is, the version here,
        // what it needs, the game build it was tested on, its license and tags
        if (it.Why.Length > 0) Write(it.Why, Amber);
        if (it.Description.Length > 0) Write(it.Description, Soft);
        if (it.IsInstalled && it.Installed.Length > 0) Write(string.Format(ModsText.InstalledVersion, it.Installed), Ink);
        if (it.Needs.Count > 0) Write(string.Format(ModsText.Needs, Names(it.Needs)), Soft);
        if (it.Tested.Length > 0) Write(it.Tested, it.Untested ? Amber : Dim);
        if (it.License.Length > 0) Write(string.Format(ModsText.License, it.License), Dim);
        if (it.Tags.Count > 0) Write(string.Format(ModsText.Tags, string.Join(ModsText.ListComma, it.Tags.ToArray())), Dim);
        details.SelectionStart = 0;
        details.ScrollToCaret();
    }

    void Write(string text, Color color)
    {
        if (details.TextLength > 0) details.AppendText("\n");
        details.SelectionStart = details.TextLength;
        details.SelectionLength = 0;
        details.SelectionColor = color;
        details.AppendText(text);
        details.SelectionColor = details.ForeColor;
    }

    // ------------------------------------------------------------------------------------------------ one row
    void DrawRow(object sender, DrawItemEventArgs e)
    {
        if (e.Index < 0 || e.Index >= shown.Count) return;
        BrowseItem it = shown[e.Index];
        Graphics g = e.Graphics;
        Rectangle r = e.Bounds;
        bool sel = (e.State & DrawItemState.Selected) != 0;
        using (var b = new SolidBrush(sel ? RowOn : ListBg)) g.FillRectangle(b, r);
        var flags = TextFormatFlags.VerticalCenter | TextFormatFlags.SingleLine | TextFormatFlags.NoPrefix | TextFormatFlags.EndEllipsis;
        int half = r.Height / 2;
        var top = new Rectangle(r.X, r.Y + S(2), r.Width, half - S(1));
        var low = new Rectangle(r.X, r.Y + half - S(1), r.Width, half - S(2));
        // the kind, a small label at the right of the first line
        string kind = it.Kind == "h3mod" ? ModsText.TagQuest : ModsText.TagBepInEx;
        Size ks = TextRenderer.MeasureText(kind, tagFont);
        var tag = new Rectangle(r.Right - S(8) - ks.Width - S(6), top.Y + (top.Height - S(16)) / 2, ks.Width + S(6), S(16));
        using (var p = new Pen(Edge, 1f)) g.DrawRectangle(p, tag);
        TextRenderer.DrawText(g, kind, tagFont, tag, Dim, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine);
        // the state before it: installed, an update, or why it cannot be installed (amber)
        int stateRight = tag.Left - S(10), stateW = 0;
        if (it.State.Length > 0)
        {
            stateW = Math.Min(S(190), TextRenderer.MeasureText(it.State, smallFont).Width + S(2));
            Color c = it.Problem ? Amber : it.Action == "update" ? Soft : Dim;
            TextRenderer.DrawText(g, it.State, smallFont, new Rectangle(stateRight - stateW, top.Y, stateW, top.Height), c, flags | TextFormatFlags.Right);
        }
        // the name, its version and author; the description below, the row's whole width
        int x = r.X + S(12), right = stateRight - stateW - S(10);
        string ver = string.Format(ModsText.Version, it.Version) + (it.Author.Length > 0 ? "  " + string.Format(ModsText.By, it.Author) : "");
        int nw = Math.Min(TextRenderer.MeasureText(it.Name, nameFont).Width, Math.Max(S(40), right - x));   // the name first: version and author take what is left
        TextRenderer.DrawText(g, it.Name, nameFont, new Rectangle(x, top.Y, nw, top.Height), Ink, flags);
        TextRenderer.DrawText(g, ver, smallFont, new Rectangle(x + nw + S(4), top.Y, Math.Max(0, right - x - nw - S(4)), top.Height), Dim, flags);
        TextRenderer.DrawText(g, it.Description, smallFont, new Rectangle(x, low.Y, Math.Max(0, r.Right - S(8) - x), low.Height), Dim, flags);
    }
}
