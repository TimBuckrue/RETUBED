// The Saves page of RETUBED.exe's window (Retubed.cs shows it in place of its other pages). It shows the three save
// slots of this PC and of the connected Quest as cards, laid out as the game's own slot screen lays them out (two
// rows of tall rounded cards, the slot's numbers at the top and "Slot N" at the bottom), in the window's plain gray.
//   drag a save onto a slot of the other device   it is copied there (what it replaces is backed up first)
//   drag a save onto a slot of the same device    the two change places (onto an empty slot: the save moves)
//   or click a save, then a slot of the other device: the same copy
//   a clicked save also shows Export (a .zip of the slot, the Vault in it when "Vault copied" is on) and Delete over
//   its card. Delete happens only after the button is held down for HoldFill.Seconds: it fills with red meanwhile,
//   and letting go (or moving off it) empties it again. Space or Enter held on the focused button (Tab) is the same.
// Every change is asked about first, in a panel over the cards; replacing a NEWER save is a separate, plainer question.
//
// It changes nothing itself. recomp/headset.py does, exactly as from its menu and command line:
//   saves-json                                   what is on every side (read only)
//   import-saves / export-saves --from-slot A --to-slot B --yes [--replace-newer] [--vault | --no-vault] --no-global
//   import-venture / export-venture --from-slot A --to-slot B --yes [--replace-newer] [--vault | --no-vault]
//                                                "From Venture" (top right) changes the lower row from the Quest's
//                                                slots to the slots the Venture emulator on this PC has of the game
//                                                ("VENTURE", with its game build); the button then reads "From Quest"
//                                                and changes it back. Saves copy both ways between this PC and Venture
//   swap-saves --side pc|headset|venture --a A --b B --yes
//   delete-slot --side pc|headset|venture --slot N --yes         Delete
//   export-slot --side pc|headset|venture --slot N --zip FILE [--vault]        Export
//   found-json --path PATH / place-found --path PATH --from-slot A --to pc|headset|venture --to-slot B --yes ...
//                                                "From a folder or file..." reads the saves in a folder or a backup
//                                                file the player picks; they show in the lower row ("FROM FILE"), and
//                                                the upper row becomes the place they go to (This PC, Quest, Venture).
//                                                Found saves have no Export or Delete: the picked file is only read.
//                                                A folder of backup files stands for the newest one that holds saves;
//                                                for a backup file the row shows its name and when it was made
//   import-saves / export-saves / export-venture --restore --yes        the two undo buttons
// so the backups, the checks and the refusals (game running, Venture running, newer save) are the tool's own.
// Everything it draws is drawn here: no picture, font or text file of the game is used or shipped.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

// Every text of the Saves page. One place, so it can be reworded without touching the code. {0}, {1}: filled in where
// it is shown (the comment says with what). Lines the save tool (recomp/headset.py) prints are shown as it prints them.
internal static class SavesText
{
    public static string Title { get { return Lang.T("SavesText.Title", "Saves"); } }                                     // the page's title
    public static string RowPc { get { return Lang.T("SavesText.RowPc", "THIS PC"); } }                                   // the upper row's title
    public static string RowQuest { get { return Lang.T("SavesText.RowQuest", "QUEST"); } }                                  // the lower row's title
    public static string RowVenture { get { return Lang.T("SavesText.RowVenture", "VENTURE"); } }                              // the same while it shows Venture
    public static string RowFile { get { return Lang.T("SavesText.RowFile", "FROM FILE"); } }                               // the same while it shows saves found in a file
    public static string RowFolder { get { return Lang.T("SavesText.RowFolder", "FROM FOLDER"); } }                           // the same, found in a folder
    public static string ThisPc { get { return Lang.T("SavesText.ThisPc", "this PC"); } }                                  // in sentences: the PC
    public static string TheHeadset { get { return Lang.T("SavesText.TheHeadset", "the headset"); } }                          // in sentences: the Quest
    public static string Venture { get { return Lang.T("SavesText.Venture", "Venture"); } }                                 // in sentences: Venture
    public static string Quest { get { return Lang.T("SavesText.Quest", "Quest"); } }                                     // the small tag of a dragged Quest card
    public static string Found { get { return Lang.T("SavesText.Found", "found"); } }                                     // the same, a found card
    public static string Looking { get { return Lang.T("SavesText.Looking", "Looking for saves..."); } }                    // the panel while it first reads the slots
    public static string Refreshing { get { return Lang.T("SavesText.Refreshing", "Refreshing..."); } }                        // the same, later
    public static string Searching { get { return Lang.T("SavesText.Searching", "Looking for saves in {0}..."); } }           // {0}: the picked folder or file
    public static string Incomplete { get { return Lang.T("SavesText.Incomplete", "This RETUBED folder is incomplete. {0} is missing. Unpack the RETUBED zip again."); } }  // {0}: the file
    public static string NoTool { get { return Lang.T("SavesText.NoTool", "The save tool could not start. {0}"); } }       // {0}: Windows' reason
    public static string NotRead { get { return Lang.T("SavesText.NotRead", "The slots could not be read."); } }            // a row that could not be read
    public static string Failed { get { return Lang.T("SavesText.Failed", "Something went wrong"); } }                     // panel headline
    public static string Close { get { return Lang.T("SavesText.Close", "Close"); } }                                     // button
    public static string NotConnected { get { return Lang.T("SavesText.NotConnected", "not connected"); } }                      // the Quest row's info, top right
    public static string NotInstalled { get { return Lang.T("SavesText.NotInstalled", "The game is not installed on this headset."); } }  // the Quest row's problem
    public static string QuestInfo { get { return Lang.T("SavesText.QuestInfo", "{0}, game build {1}"); } }                   // the Quest row's info; {0}: the model, {1}: the build
    public static string Unsupported { get { return Lang.T("SavesText.Unsupported", ", unsupported"); } }                       // added to it when the build is not the one RETUBED converts
    public static string NoVentureSaves { get { return Lang.T("SavesText.NoVentureSaves", "Venture has no saves of the game."); } }  // the Venture row's problem
    public static string VentureInfo { get { return Lang.T("SavesText.VentureInfo", "Venture on this PC"); } }                  // the Venture row's info
    public static string VentureBuild { get { return Lang.T("SavesText.VentureBuild", "Venture on this PC, game build {0}"); } } // the same with its build; {0}: the build
    public static string Done { get { return Lang.T("SavesText.Done", "Done"); } }                                       // panel headline
    public static string Ok { get { return Lang.T("SavesText.Ok", "OK"); } }                                           // button
    public static string Cancel { get { return Lang.T("SavesText.Cancel", "Cancel"); } }                                   // button
    public static string Move { get { return Lang.T("SavesText.Move", "Move"); } }                                       // button
    public static string Swap { get { return Lang.T("SavesText.Swap", "Swap"); } }                                       // button
    public static string Copy { get { return Lang.T("SavesText.Copy", "Copy"); } }                                       // button
    public static string Overwrite { get { return Lang.T("SavesText.Overwrite", "Overwrite"); } }                             // button
    public static string SlotOn { get { return Lang.T("SavesText.SlotOn", "Slot {0} on {1}"); } }                          // {0}: the slot, {1}: ThisPc, TheHeadset, or Venture
    public static string SlotFrom { get { return Lang.T("SavesText.SlotFrom", "Slot {0} from {1}"); } }                      // a found save; {0}: the slot, {1}: the file or folder
    public static string Arrow { get { return Lang.T("SavesText.Arrow", "   >   "); } }                                   // between the two in a copy or a move
    public static string SwapArrow { get { return Lang.T("SavesText.SwapArrow", "   <>   "); } }                              // between the two in a swap
    public static string Newer { get { return Lang.T("SavesText.Newer", "The save you would replace is NEWER"); } }       // panel headline
    public static string NewerThere { get { return Lang.T("SavesText.NewerThere", "{0} has a save from {1}."); } }             // its lines; {0}: ThisPc..., {1}: when it was saved
    public static string NewerYours { get { return Lang.T("SavesText.NewerYours", "You are copying a save from {0}."); } }     // {0}: when it was saved
    public static string NewerLoses { get { return Lang.T("SavesText.NewerLoses", "This replaces newer progress with older progress."); } }
    public static string NewerBackup { get { return Lang.T("SavesText.NewerBackup", "The newer save is backed up first."); } }
    public static string KeepNewer { get { return Lang.T("SavesText.KeepNewer", "Keep the newer save"); } }                   // button
    public static string ReplaceOlder { get { return Lang.T("SavesText.ReplaceOlder", "Replace it with the older one"); } }      // button
    public static string CopyTitle { get { return Lang.T("SavesText.CopyTitle", "Copy this save?"); } }                       // panel headline, the slot is empty
    public static string OverwriteTitle { get { return Lang.T("SavesText.OverwriteTitle", "Overwrite this save?"); } }             // panel headline, the slot holds a save
    public static string Saved { get { return Lang.T("SavesText.Saved", "Saved {0}"); } }                                 // {0}: when
    public static string TargetEmpty { get { return Lang.T("SavesText.TargetEmpty", "The target slot is empty."); } }
    public static string Replaces { get { return Lang.T("SavesText.Replaces", "It replaces the save from {0}. That save is backed up first."); } }  // {0}: when it was saved
    public static string VaultToo { get { return Lang.T("SavesText.VaultToo", "The Vault is copied too."); } }
    public static string Copying { get { return Lang.T("SavesText.Copying", "Copying slot {0} to {1}..."); } }              // {0}: the slot, {1}: ThisPc...
    public static string CopiedTo { get { return Lang.T("SavesText.CopiedTo", "Slot {0} from {1} is now in slot {2} on {3}."); } }  // {0} slot, {1} from, {2} slot, {3} to
    public static string OldBackedUp { get { return Lang.T("SavesText.OldBackedUp", "The old save is backed up on this PC."); } }
    public static string ChooseOnHeadset { get { return Lang.T("SavesText.ChooseOnHeadset", "Put the headset on, start the game, and choose Slot {0}."); } }  // {0}: the slot
    public static string ChooseOnPc { get { return Lang.T("SavesText.ChooseOnPc", "Start the game and choose Slot {0}."); } }  // {0}: the slot
    public static string ChooseInVenture { get { return Lang.T("SavesText.ChooseInVenture", "Start the game in Venture and choose Slot {0}."); } }  // {0}: the slot
    public static string NewerSomething { get { return Lang.T("SavesText.NewerSomething", "Something you would replace is NEWER"); } }  // panel headline (the save tool's lines follow)
    public static string KeepNewerShort { get { return Lang.T("SavesText.KeepNewerShort", "Keep the newer"); } }                   // button
    public static string ReplaceOlderShort { get { return Lang.T("SavesText.ReplaceOlderShort", "Replace with the older"); } }        // button
    public static string NothingCopied { get { return Lang.T("SavesText.NothingCopied", "Nothing was copied"); } }                 // panel headline (the save tool's lines follow)
    public static string NothingChanged { get { return Lang.T("SavesText.NothingChanged", "Nothing was changed"); } }              // panel headline
    public static string MoveTitle { get { return Lang.T("SavesText.MoveTitle", "Move this save?"); } }                       // panel headline
    public static string MovesTo { get { return Lang.T("SavesText.MovesTo", "The save moves to the empty slot {0}."); } }   // {0}: the slot
    public static string SwapTitle { get { return Lang.T("SavesText.SwapTitle", "Swap these two saves?"); } }                 // panel headline
    public static string SlotSaved { get { return Lang.T("SavesText.SlotSaved", "Slot {0}, saved {1}"); } }                   // {0}: the slot, {1}: when
    public static string SwapText { get { return Lang.T("SavesText.SwapText", "They trade places. Both are backed up first."); } }
    public static string Moving { get { return Lang.T("SavesText.Moving", "Moving slot {0} to slot {1} on {2}..."); } }    // {0}, {1}: slots, {2}: ThisPc...
    public static string Swapping { get { return Lang.T("SavesText.Swapping", "Swapping slot {0} and slot {1} on {2}..."); } }
    public static string Moved { get { return Lang.T("SavesText.Moved", "The save from slot {0} is now in slot {1} on {2}."); } }
    public static string Swapped { get { return Lang.T("SavesText.Swapped", "Slot {0} and slot {1} on {2} have traded places."); } }
    public static string OldStateBackedUp { get { return Lang.T("SavesText.OldStateBackedUp", "The old state is backed up on this PC."); } }
    public static string NoVentureTitle { get { return Lang.T("SavesText.NoVentureTitle", "No Venture saves found"); } }           // panel headline
    public static string VentureIs { get { return Lang.T("SavesText.VentureIs", "Venture is the Quest emulator for PC."); } }
    public static string NoSavesIn { get { return Lang.T("SavesText.NoSavesIn", "No saves found in {0}."); } }                // {0}: the folder
    public static string PlayVentureOnce { get { return Lang.T("SavesText.PlayVentureOnce", "Play the game in Venture once, then press Refresh."); } }
    public static string UndoTitle { get { return Lang.T("SavesText.UndoTitle", "Put back the saves from before?"); } }       // panel headline
    public static string UndoText { get { return Lang.T("SavesText.UndoText", "This undoes the last change on {0}."); } }    // {0}: ThisPc...
    public static string UndoBackup { get { return Lang.T("SavesText.UndoBackup", "The current saves are backed up first."); } }
    public static string PutBack { get { return Lang.T("SavesText.PutBack", "Put back"); } }                                // button
    public static string PuttingBack { get { return Lang.T("SavesText.PuttingBack", "Putting the saves back on {0}..."); } }    // {0}: ThisPc...
    public static string DropMove { get { return Lang.T("SavesText.DropMove", "move here"); } }                              // on a card while a card is dragged over it
    public static string DropSwap { get { return Lang.T("SavesText.DropSwap", "swap"); } }
    public static string DropCopy { get { return Lang.T("SavesText.DropCopy", "copy here"); } }
    public static string DropOverwrite { get { return Lang.T("SavesText.DropOverwrite", "overwrite"); } }
    public static string NewGame { get { return Lang.T("SavesText.NewGame", "New game"); } }                                // an empty slot's card
    public static string Stats { get { return Lang.T("SavesText.Stats", "XP: {0}\nLevel: {1}\nCertifications: {2}\nWork Orders: {3}\nPlaytime: {4}"); } }  // a card, as the game shows it
    public static string RunInProgress { get { return Lang.T("SavesText.RunInProgress", "Facility Run in Progress"); } }          // a card, as the game shows it
    public static string CardSaved { get { return Lang.T("SavesText.CardSaved", "saved {0}"); } }                             // a card's foot; {0}: when
    public static string Slot { get { return Lang.T("SavesText.Slot", "Slot {0}"); } }                                   // a card's name; {0}: 1, 2, 3
    public static string HintFound { get { return Lang.T("SavesText.HintFound", "Drag a found save onto a slot above to put it there."); } }      // found saves shown, nothing selected
    public static string HintFoundDrag { get { return Lang.T("SavesText.HintFoundDrag", "Drop it on a slot above to put it there."); } }              // the same, dragging
    public static string HintDragging { get { return Lang.T("SavesText.HintDragging", "Drop it on the other device to copy it, or on the same device to swap."); } }  // dragging
    public static string Hint { get { return Lang.T("SavesText.Hint", "Drag a save to the other device to copy it, or within a device to swap."); } }       // nothing selected
    public static string HintSelected { get { return Lang.T("SavesText.HintSelected", "Click a slot on {0} to copy slot {1} there."); } }             // a save selected; {0}: the other device, {1}: the slot
    public static string ConnectQuest { get { return Lang.T("SavesText.ConnectQuest", "{0} Connect the Quest by USB, allow USB debugging, and press Refresh."); } }  // amber, the Quest row not read; {0}: its problem
    public static string VentureMissing { get { return Lang.T("SavesText.VentureMissing", "The game was not found in Venture. Start it there once, then press Refresh."); } }  // amber
    public static string RunningPc { get { return Lang.T("SavesText.RunningPc", "The game is running on this PC. Quit it before changing saves."); } }  // amber
    public static string RunningQuest { get { return Lang.T("SavesText.RunningQuest", "The game is open on the headset. Quit it before changing its saves."); } }  // amber
    public static string RunningVenture { get { return Lang.T("SavesText.RunningVenture", "Venture is running the game. Quit it before changing its saves."); } }   // amber
    public static string Back { get { return Lang.T("SavesText.Back", "Back"); } }                                       // button
    public static string Refresh { get { return Lang.T("SavesText.Refresh", "Refresh"); } }                                 // button
    public static string VaultOn { get { return Lang.T("SavesText.VaultOn", "Vault copied"); } }                            // button: the Vault goes along with a copy or an export
    public static string VaultOff { get { return Lang.T("SavesText.VaultOff", "Vault not copied"); } }                       // the same button, off
    public static string FromQuest { get { return Lang.T("SavesText.FromQuest", "From Quest"); } }                            // button: the lower row shows the Quest again
    public static string FromVenture { get { return Lang.T("SavesText.FromVenture", "From Venture"); } }                        // button: the lower row shows Venture
    public static string FromFile { get { return Lang.T("SavesText.FromFile", "From a folder or file..."); } }               // button: saves from a folder or a backup file
    public static string DestPc { get { return Lang.T("SavesText.DestPc", "This PC"); } }                                  // the three buttons that choose where found saves go
    public static string DestQuest { get { return Lang.T("SavesText.DestQuest", "Quest"); } }
    public static string DestVenture { get { return Lang.T("SavesText.DestVenture", "Venture"); } }
    public static string UndoPc { get { return Lang.T("SavesText.UndoPc", "Undo last on PC"); } }                          // button
    public static string UndoQuest { get { return Lang.T("SavesText.UndoQuest", "Undo last on Quest"); } }                    // button
    public static string UndoVenture { get { return Lang.T("SavesText.UndoVenture", "Undo last on Venture"); } }                // button
    public static string Footer { get { return Lang.T("SavesText.Footer", "Replaced, moved, or deleted saves are backed up on this PC first."); } }  // under the buttons
    public static string PickTitle { get { return Lang.T("SavesText.PickTitle", "Import saves"); } }                          // panel headline, before the file browser
    public static string PickText { get { return Lang.T("SavesText.PickText", "Pick a folder with saves, or a backup file."); } }
    public static string PickFolder { get { return Lang.T("SavesText.PickFolder", "Folder..."); } }                            // button
    public static string PickFile { get { return Lang.T("SavesText.PickFile", "File..."); } }                                // button
    public static string PickFolderHelp { get { return Lang.T("SavesText.PickFolderHelp", "Pick the folder that holds the saves."); } }  // the folder browser's line
    public static string PickFileTitle { get { return Lang.T("SavesText.PickFileTitle", "Pick a backup file"); } }                // the file browser's title
    public static string PickFilter { get { return Lang.T("SavesText.PickFilter", "Backups (*.zip, *.tar, *.tar.gz, *.tgz)|*.zip;*.tar;*.tar.gz;*.tgz;*.gz|All files (*.*)|*.*"); } }
    public static string NothingFoundTitle { get { return Lang.T("SavesText.NothingFoundTitle", "Nothing to import"); } }             // panel headline (one of the Why lines follows)
    public static string WhyNone { get { return Lang.T("SavesText.WhyNone", "No saves of the game were found there."); } }
    public static string WhyMissing { get { return Lang.T("SavesText.WhyMissing", "That folder or file is not there anymore."); } }
    public static string WhyUnreadable { get { return Lang.T("SavesText.WhyUnreadable", "That file could not be read. Pick a folder, a .zip file, or a .tar file."); } }
    public static string WhyTooMany { get { return Lang.T("SavesText.WhyTooMany", "That holds too many files to search. Pick the backup itself or a folder closer to the saves."); } }
    public static string WhyTooBig { get { return Lang.T("SavesText.WhyTooBig", "That holds files far larger than any save. Nothing was taken from it."); } }
    public static string WhyDamaged { get { return Lang.T("SavesText.WhyDamaged", "The saves there are damaged and cannot be used. Pick another backup."); } }
    public static string WhyOtherGame { get { return Lang.T("SavesText.WhyOtherGame", "The backups there are of another game. Pick a backup of this game."); } }
    public static string WhyBackupsNone { get { return Lang.T("SavesText.WhyBackupsNone", "The backup files there hold no saves of the game. Pick another folder or backup."); } }
    public static string WhyBackupsUnreadable { get { return Lang.T("SavesText.WhyBackupsUnreadable", "The backup files there could not be read. Make a new backup, or pick another one."); } }
    public static string WhyBackupsUntried { get { return Lang.T("SavesText.WhyBackupsUntried", "The newest backups there could not be used. To use an older one, pick its file."); } }
    public static string FileMade { get { return Lang.T("SavesText.FileMade", "{0}, made {1}"); } }                          // the found row's info for a backup file; {0}: its name, {1}: when it was made
    public static string NotAllTitle { get { return Lang.T("SavesText.NotAllTitle", "Not every save is shown"); } }             // panel headline
    public static string BackupNewest { get { return Lang.T("SavesText.BackupNewest", "The newest of the {0} backups there is shown. To use another, pick its file."); } }  // {0}: how many
    public static string BackupOlder { get { return Lang.T("SavesText.BackupOlder", "Newer backups there could not be used, so an older one is shown."); } }
    public static string MoreInside { get { return Lang.T("SavesText.MoreInside", "There are more saves inside. The newest are shown."); } }
    public static string Damaged { get { return Lang.T("SavesText.Damaged", "Some saves in it are damaged and are left out."); } }
    public static string Export { get { return Lang.T("SavesText.Export", "Export"); } }                                   // button over a selected card
    public static string Delete { get { return Lang.T("SavesText.Delete", "Delete"); } }                                   // button over a selected card
    public static string ExportName { get { return Lang.T("SavesText.ExportName", "{0} slot {1} {2}.zip"); } }                 // the file name offered; {0}: ExportPc..., {1}: the slot, {2}: its date
    public static string ExportPc { get { return Lang.T("SavesText.ExportPc", "RETUBED"); } }
    public static string ExportQuest { get { return Lang.T("SavesText.ExportQuest", "Quest"); } }
    public static string ExportVenture { get { return Lang.T("SavesText.ExportVenture", "Venture"); } }
    public static string ExportFilter { get { return Lang.T("SavesText.ExportFilter", "Zip files (*.zip)|*.zip"); } }
    public static string Exporting { get { return Lang.T("SavesText.Exporting", "Saving slot {0}..."); } }                    // {0}: the slot
    public static string Exported { get { return Lang.T("SavesText.Exported", "Slot {0} from {1} is saved in {2}."); } }     // {0}: the slot, {1}: ThisPc..., {2}: the file name
    public static string NothingSaved { get { return Lang.T("SavesText.NothingSaved", "Nothing was saved"); } }                  // panel headline (the save tool's lines follow)
    public static string Deleting { get { return Lang.T("SavesText.Deleting", "Deleting slot {0} on {1}..."); } }            // {0}: the slot, {1}: ThisPc...
}

// How full the Delete button is, from how long it has been held. Pure, so it can be tested on its own
// (recomp/tests/test_saves_found.py compiles this file): a fill of 1 deletes.
internal static class HoldFill
{
    public const double Seconds = 5.0;          // held this long from empty, the save is deleted
    public const double DrainSeconds = 0.45;    // let go, a full button empties in this long

    public static double Step(double fill, bool held, double elapsed)
    {
        if (elapsed < 0 || double.IsNaN(elapsed)) elapsed = 0;
        double f = held ? fill + elapsed / Seconds : fill - elapsed / DrainSeconds;
        return f < 0 ? 0 : f > 1 ? 1 : f;
    }

    public static bool Complete(double fill) { return fill >= 1; }
}

internal sealed class Slot
{
    public int Number;
    public bool Empty = true;
    public string Saved = "";
    public long SavedTime;
    public bool HasStats;
    public int Xp, Level, Certifications, WorkOrders;
    public string Playtime = "";
    public bool RunInProgress;
}

internal sealed class Side
{
    public string Kind;             // pc, headset, venture, found: as the save tool calls the side
    public bool Ready;              // the slots could be read
    public string Problem = "";     // why not
    public string Info = "";
    public bool GameRunning;
    public int VaultFiles;
    public Slot[] Slots = { new Slot { Number = 1 }, new Slot { Number = 2 }, new Slot { Number = 3 } };
}

internal sealed class Btn
{
    public RectangleF R;
    public string Text;
    public Action Act;
    public bool Enabled = true, Primary, Danger, On;
}

internal sealed class SavesView : Control
{
    public const float W = 860, H = 770;
    const float CardW = 200, CardH = 250, Gap = 26, RowX = (W - 3 * CardW - 2 * Gap) / 2, RowW = 3 * CardW + 2 * Gap;
    const float PcY = 100, HsY = 420;
    const int PC = 0, HS = 1;               // the upper row and the lower row

    static readonly Color Bg = Color.FromArgb(43, 43, 43), CardFill = Color.FromArgb(54, 54, 54), Raised = Color.FromArgb(62, 62, 62);
    static readonly Color Line = Color.FromArgb(98, 98, 98), LineOver = Color.FromArgb(160, 160, 160), Bright = Color.FromArgb(236, 236, 236);
    static readonly Color Ink = Color.FromArgb(236, 236, 236), Dim = Color.FromArgb(150, 150, 150), Faint = Color.FromArgb(105, 105, 105);
    static readonly Color Amber = Color.FromArgb(240, 180, 70), Red = Color.FromArgb(235, 100, 100), Black = Color.FromArgb(20, 20, 20);
    const string Family = "Segoe UI";

    readonly string python, script, dest, adb, work;
    // the upper row: this PC (with found saves: the place they go to); the lower row: the Quest, Venture, or found saves
    readonly Side[] sides = new Side[2];
    readonly Side pcSide = new Side { Kind = "pc" }, questSide = new Side { Kind = "headset" };
    readonly Side ventureSide = new Side { Kind = "venture" }, foundSide = new Side { Kind = "found", Ready = true };
    bool ventureMode, foundMode;
    string foundDest = "pc";                // pc, headset, venture
    string foundPath = "", foundName = "";
    bool foundIsFolder;
    bool backupPc, backupHs, backupVenture, vault, busy, loaded, venture;
    string ventureLooked = "";
    string busyText = SavesText.Looking;
    int selSide = -1, selSlot = -1;
    int pressSide = -1, pressSlot = -1;     // the card the mouse button went down on
    int pressBtn;                           // 1: Export, 2: Delete went down
    int focusBtn;                           // 1: Export, 2: Delete has the keyboard (Tab)
    bool focusByKey;                        // the outline shows only after Tab, not after a mouse press
    PointF pressAt, mouse = new PointF(-1, -1);
    bool dragging;
    readonly List<Btn> buttons = new List<Btn>();
    // the panel over the cards (a question, a warning, a result)
    string overTitle;
    string[] overLines;
    bool overWarn;
    readonly List<Btn> overButtons = new List<Btn>();
    // the Delete button held down
    double holdFill;
    bool holdHeld, holdByKey;
    int holdSide = -1, holdSlot = -1;
    readonly Stopwatch holdClock = new Stopwatch();
    readonly System.Windows.Forms.Timer holdTick = new System.Windows.Forms.Timer { Interval = 16 };   // about 60 a second
    double autoHold = -1, autoHeldFor;      // tests: holddelete=SECONDS
    bool autoHoldShot;

    public float Zoom = 1f;         // window pixels per unit of this layout
    public Action Back;             // the Back button
    public Action Changed;          // something was read, asked or done (tests look and go on)
    public Action MidDrag;          // tests: a picture while a card is being dragged
    public Action MidHold;          // tests: a picture while Delete is held
    public bool Failed;             // the last thing asked of the tool did not happen

    public SavesView(string python, string script, string dest, string adb, string work)
    {
        this.python = python; this.script = script; this.dest = dest; this.adb = adb; this.work = work;
        sides[PC] = pcSide;
        sides[HS] = questSide;
        BackColor = Bg;
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer
                 | ControlStyles.Selectable, true);
        holdTick.Tick += (s, e) => HoldTick();
    }

    public bool Busy { get { return busy; } }

    public void Open()
    {
        overTitle = null;
        dragging = false;
        pressSide = -1;
        Focus();
        Refresh_();
    }

    // Tab, Space and Enter come here (the selected card's two buttons), not to the window's own focus moves
    protected override bool IsInputKey(Keys k)
    {
        Keys key = k & Keys.KeyCode;
        return key == Keys.Tab || key == Keys.Space || key == Keys.Enter || base.IsInputKey(k);
    }

    // Escape: let go of a dragged card, close a question; F5: read again; Tab: Export or Delete; Space / Enter: press it
    public void Key(Keys k)
    {
        if (busy) return;
        if (k == Keys.Escape)
        {
            if (holdHeld) { holdHeld = false; Invalidate(); }
            else if (dragging || pressSide >= 0) { dragging = false; pressSide = -1; Capture = false; Invalidate(); }
            else if (overTitle != null) CloseOver();
            else if (selSide >= 0) { Unselect(); Invalidate(); }
        }
        else if (k == Keys.F5 && overTitle == null) Refresh_();
        else if (k == Keys.Tab && overTitle == null && CardButtons()) { focusBtn = focusBtn == 1 ? 2 : 1; focusByKey = true; Invalidate(); }
        else if ((k == Keys.Space || k == Keys.Enter) && overTitle == null && CardButtons())
        {
            if (focusBtn == 1) AskExport();
            else if (focusBtn == 2 && !holdHeld) StartHold(true);
        }
    }

    public void KeyUp_(Keys k)
    {
        if ((k == Keys.Space || k == Keys.Enter) && holdHeld && holdByKey) { holdHeld = false; Invalidate(); }
    }

    void Tell()
    {
        if (Changed == null) return;
        try { BeginInvoke(Changed); } catch (InvalidOperationException) { }
    }

    // ------------------------------------------------------------------------------------------------ the tool
    static string Quote(string a)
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

    void Run(string what, string args, Action<int, string> done)
    {
        if (!File.Exists(python) || !File.Exists(script))
        {
            done(13, string.Format(SavesText.Incomplete, File.Exists(python) ? script : python));
            return;
        }
        busy = true;
        busyText = what;
        Invalidate();
        var cmd = new StringBuilder("-E -s ").Append(Quote(script)).Append(' ').Append(args);
        if (dest != null) cmd.Append(" --dest ").Append(Quote(dest));
        if (adb != null) cmd.Append(" --adb ").Append(Quote(adb));
        if (work != null) cmd.Append(" --work-dir ").Append(Quote(work));
        var psi = new ProcessStartInfo(python, cmd.ToString())
        {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true,
            RedirectStandardInput = true, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
            WorkingDirectory = AppDomain.CurrentDomain.BaseDirectory,
        };
        psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
        psi.EnvironmentVariables["PYTHONUTF8"] = "1";
        new Thread(() =>
        {
            int code;
            string text;
            try
            {
                using (var p = Process.Start(psi))
                {
                    p.StandardInput.Close();   // it can never wait for an answer from here
                    var err = new StringBuilder();
                    p.ErrorDataReceived += (s, e) => { if (e.Data != null) lock (err) err.AppendLine(e.Data); };
                    p.BeginErrorReadLine();
                    text = p.StandardOutput.ReadToEnd();
                    p.WaitForExit();
                    code = p.ExitCode;
                    if (code != 0 && text.Trim().Length == 0) text = err.ToString();
                }
            }
            catch (Exception e)
            {
                code = 13;
                text = string.Format(SavesText.NoTool, e.Message);
            }
            try { BeginInvoke((Action)(() => { busy = false; done(code, text); Invalidate(); Tell(); })); }
            catch (InvalidOperationException) { }   // the window was closed meanwhile
        }) { IsBackground = true }.Start();
    }

    static T Get<T>(IDictionary d, string key, T fallback)
    {
        if (d == null || !d.Contains(key) || d[key] == null) return fallback;
        try { return (T)Convert.ChangeType(d[key], typeof(T)); } catch (Exception) { return fallback; }
    }

    static void ReadSlots(Side side, IDictionary d)
    {
        var list = d != null && d.Contains("slots") ? d["slots"] as IEnumerable : null;
        side.Slots = new[] { new Slot { Number = 1 }, new Slot { Number = 2 }, new Slot { Number = 3 } };
        if (list == null) return;
        foreach (object o in list)
        {
            var s = o as IDictionary;
            int n = Get(s, "slot", 0);
            if (n < 1 || n > 3) continue;
            Slot slot = side.Slots[n - 1];
            slot.Empty = Get(s, "empty", true);
            slot.Saved = Get(s, "saved", "");
            slot.SavedTime = Get(s, "saved_time", 0L);
            var st = s.Contains("stats") ? s["stats"] as IDictionary : null;
            slot.HasStats = st != null;
            slot.Xp = Get(st, "xp", 0);
            slot.Level = Get(st, "level", 1);
            slot.Certifications = Get(st, "certifications", 0);
            slot.WorkOrders = Get(st, "work_orders", 0);
            slot.Playtime = Get(st, "playtime", "");
            slot.RunInProgress = Get(st, "run_in_progress", false);
        }
        side.VaultFiles = Get(d, "vault_files", 0);
    }

    static IDictionary Parse(string text)
    {
        try { return new JavaScriptSerializer().DeserializeObject(text.Trim()) as IDictionary; } catch (Exception) { return null; }
    }

    // which side each row shows
    void Arrange()
    {
        Side to = foundDest == "headset" ? questSide : foundDest == "venture" ? ventureSide : pcSide;
        sides[PC] = foundMode ? to : pcSide;
        sides[HS] = foundMode ? foundSide : ventureMode ? ventureSide : questSide;
        Unselect();
        Invalidate();
    }

    void Refresh_()
    {
        Unselect();
        Run(loaded ? SavesText.Refreshing : SavesText.Looking, "saves-json", (code, text) =>
        {
            loaded = true;
            IDictionary doc = Parse(text);
            if (code != 0 || doc == null)
            {
                pcSide.Ready = questSide.Ready = ventureSide.Ready = false;
                pcSide.Problem = questSide.Problem = ventureSide.Problem = SavesText.NotRead;
                Failed = true;
                Over(SavesText.Failed, Tail(text, 8), true, new Btn { Text = SavesText.Close, Act = CloseOver, Primary = true });
                return;
            }
            var pc = doc["pc"] as IDictionary;
            pcSide.Ready = true;
            pcSide.Info = Shorten(Get(pc, "dest", ""), 62);
            pcSide.GameRunning = pc != null && pc.Contains("game_running") && pc["game_running"] != null;
            ReadSlots(pcSide, pc);
            var hs = doc["headset"] as IDictionary;
            questSide.Ready = Get(hs, "connected", false) && Get(hs, "installed", false);
            questSide.GameRunning = Get(hs, "game_running", false);
            if (!Get(hs, "connected", false))
            {
                questSide.Problem = Lang.Tr(Get(hs, "message", "No headset found."));
                questSide.Info = SavesText.NotConnected;
                ReadSlots(questSide, null);
            }
            else if (!Get(hs, "installed", false))
            {
                questSide.Problem = SavesText.NotInstalled;
                questSide.Info = Get(hs, "model", "headset");
                ReadSlots(questSide, null);
            }
            else
            {
                questSide.Info = string.Format(SavesText.QuestInfo, Get(hs, "model", "headset"), Get(hs, "build", "?"))
                                 + (Get(hs, "supported", false) ? "" : SavesText.Unsupported);
                ReadSlots(questSide, hs);
            }
            var b = doc.Contains("backups") ? doc["backups"] as IDictionary : null;
            backupPc = Get(b, "pc", false);
            backupHs = Get(b, "headset", false);
            backupVenture = Get(b, "venture", false);
            var v = doc.Contains("venture") ? doc["venture"] as IDictionary : null;
            venture = Get(v, "target", "").Length > 0;          // the game's folder in Venture: its saves can be read and written
            var looked = new List<string>();
            var vl = v != null && v.Contains("looked") ? v["looked"] as IEnumerable : null;
            if (vl != null) foreach (object o in vl) looked.Add(o.ToString());
            ventureLooked = looked.Count > 0 ? looked[0] : "";
            ventureSide.Ready = venture;
            ventureSide.Problem = SavesText.NoVentureSaves;
            ventureSide.GameRunning = Get(v, "running", false);
            string vb = Get(v, "build", "");
            ventureSide.Info = vb.Length > 0 ? string.Format(SavesText.VentureBuild, vb) : SavesText.VentureInfo;
            var cards = new Hashtable();
            if (v != null && v.Contains("cards")) cards["slots"] = v["cards"];
            cards["vault_files"] = Get(v, "vault_files", 0);
            ReadSlots(ventureSide, cards);
            if (!venture) ventureMode = false;
            if (!venture && foundDest == "venture") foundDest = "pc";
            Arrange();
        });
    }

    static string[] Tail(string text, int n)
    {
        var lines = new List<string>();
        foreach (string ln in (text ?? "").Replace("\r", "").Split('\n')) if (ln.Trim().Length > 0) lines.Add(ln.Trim());
        if (lines.Count > n) lines.RemoveRange(0, lines.Count - n);
        return lines.ToArray();
    }

    static string Shorten(string s, int n)
    {
        return s.Length <= n ? s : s.Substring(0, 12) + "..." + s.Substring(s.Length - (n - 15));
    }

    // ------------------------------------------------------------------------------------------------ what is asked
    static string KindName(string kind)
    {
        return kind == "pc" ? SavesText.ThisPc : kind == "headset" ? SavesText.TheHeadset : SavesText.Venture;
    }

    string SideName(int side) { return sides[side].Kind == "found" ? Shorten(foundName, 34) : KindName(sides[side].Kind); }

    string SlotName(int side, int n)
    {
        return sides[side].Kind == "found" ? string.Format(SavesText.SlotFrom, n, Shorten(foundName, 34))
                                           : string.Format(SavesText.SlotOn, n, SideName(side));
    }

    void Over(string title, string[] lines, bool warn, params Btn[] bs)
    {
        overTitle = title; overLines = lines; overWarn = warn;
        overButtons.Clear();
        overButtons.AddRange(bs);
        Invalidate();
        Tell();
    }

    void CloseOver() { overTitle = null; Invalidate(); Tell(); }

    void Done(string[] lines)
    {
        Failed = false;
        Over(SavesText.Done, lines, false, new Btn { Text = SavesText.Ok, Act = () => { overTitle = null; Refresh_(); }, Primary = true });
    }

    void NotDone(string title, string text)
    {
        Failed = true;
        Over(title, Tail(text, 6), true, new Btn { Text = SavesText.Ok, Act = () => { overTitle = null; Refresh_(); }, Primary = true });
    }

    void Unselect() { selSide = selSlot = -1; focusBtn = 0; holdHeld = false; holdFill = 0; }

    // a save onto a slot of the other row: copy
    void Ask(int fromSide, int fromSlot, int toSide, int toSlot)
    {
        Slot from = sides[fromSide].Slots[fromSlot], to = sides[toSide].Slots[toSlot];
        bool newer = !to.Empty && to.SavedTime > from.SavedTime + 2;
        string what = SlotName(fromSide, from.Number) + SavesText.Arrow + SlotName(toSide, to.Number);
        Action go = () => Copy(fromSide, from.Number, toSide, to.Number, newer);
        Unselect();
        if (newer)
            Over(SavesText.Newer, new[]
            {
                what, "",
                string.Format(SavesText.NewerThere, SideName(toSide), to.Saved),
                string.Format(SavesText.NewerYours, from.Saved), "",
                SavesText.NewerLoses,
                SavesText.NewerBackup,
            }, true,
            new Btn { Text = SavesText.KeepNewer, Act = CloseOver, Primary = true },
            new Btn { Text = SavesText.ReplaceOlder, Act = go, Danger = true });
        else
            Over(to.Empty ? SavesText.CopyTitle : SavesText.OverwriteTitle, new[]
            {
                what, "",
                string.Format(SavesText.Saved, from.Saved),
                to.Empty ? SavesText.TargetEmpty : string.Format(SavesText.Replaces, to.Saved),
                vault && sides[fromSide].VaultFiles > 0 ? SavesText.VaultToo : "",
            }, false,
            new Btn { Text = to.Empty ? SavesText.Copy : SavesText.Overwrite, Act = go, Primary = true }, new Btn { Text = SavesText.Cancel, Act = CloseOver });
    }

    void Copy(int fromSide, int from, int toSide, int to, bool replaceNewer)
    {
        overTitle = null;
        string fk = sides[fromSide].Kind, tk = sides[toSide].Kind, args;
        if (fk == "found")
            args = "place-found --path " + Quote(foundPath) + " --from-slot " + from + " --to " + tk + " --to-slot " + to;
        else
        {
            string verb = fk == "pc" ? (tk == "headset" ? "export-saves" : "export-venture") : fk == "headset" ? "import-saves" : "import-venture";
            args = verb + " --from-slot " + from + " --to-slot " + to + (fk == "headset" || tk == "headset" ? " --no-global" : "");
        }
        args += " --yes " + (vault ? "--vault" : "--no-vault") + (replaceNewer ? " --replace-newer" : "");
        Run(string.Format(SavesText.Copying, from, SideName(toSide)), args, (code, text) =>
        {
            if (code == 0)
                Done(new[]
                {
                    string.Format(SavesText.CopiedTo, from, SideName(fromSide), to, SideName(toSide)),
                    SavesText.OldBackedUp,
                    string.Format(tk == "headset" ? SavesText.ChooseOnHeadset : tk == "venture" ? SavesText.ChooseInVenture : SavesText.ChooseOnPc, to),
                });
            else if (code == 10 && text.Contains("NEWER") && !replaceNewer)
            {
                // the tool found something newer that the cards do not show (Vault items of the same name)
                var lines = new List<string>();
                foreach (string ln in Tail(text, 40)) if (ln.Contains("NEWER") || ln.StartsWith("on ") || ln.StartsWith("from ") || ln.StartsWith("Going")) lines.Add(ln);
                Over(SavesText.NewerSomething, lines.ToArray(), true,
                     new Btn { Text = SavesText.KeepNewerShort, Act = () => { overTitle = null; Refresh_(); }, Primary = true },
                     new Btn { Text = SavesText.ReplaceOlderShort, Act = () => Copy(fromSide, from, toSide, to, true), Danger = true });
            }
            else NotDone(SavesText.NothingCopied, text);
        });
    }

    // a save onto another slot of the same row: the two change places
    void AskSwap(int side, int a, int b)
    {
        Slot from = sides[side].Slots[a], to = sides[side].Slots[b];
        Action go = () => Swap(side, from.Number, to.Number, to.Empty);
        Unselect();
        if (to.Empty)
            Over(SavesText.MoveTitle, new[]
            {
                SlotName(side, from.Number) + SavesText.Arrow + SlotName(side, to.Number), "",
                string.Format(SavesText.Saved, from.Saved),
                string.Format(SavesText.MovesTo, to.Number),
            }, false,
            new Btn { Text = SavesText.Move, Act = go, Primary = true }, new Btn { Text = SavesText.Cancel, Act = CloseOver });
        else
            Over(SavesText.SwapTitle, new[]
            {
                SlotName(side, from.Number) + SavesText.SwapArrow + SlotName(side, to.Number), "",
                string.Format(SavesText.SlotSaved, from.Number, from.Saved),
                string.Format(SavesText.SlotSaved, to.Number, to.Saved),
                SavesText.SwapText,
            }, false,
            new Btn { Text = SavesText.Swap, Act = go, Primary = true }, new Btn { Text = SavesText.Cancel, Act = CloseOver });
    }

    void Swap(int side, int a, int b, bool move)
    {
        overTitle = null;
        Run(string.Format(move ? SavesText.Moving : SavesText.Swapping, a, b, SideName(side)),
            "swap-saves --side " + sides[side].Kind + " --a " + a + " --b " + b + " --yes", (code, text) =>
        {
            if (code == 0)
                Done(new[]
                {
                    string.Format(move ? SavesText.Moved : SavesText.Swapped, a, b, SideName(side)),
                    SavesText.OldStateBackedUp,
                });
            else NotDone(SavesText.NothingChanged, text);
        });
    }

    // "From Venture" / "From Quest": which device the lower row shows (with found saves shown: back to that device)
    void ToggleVenture()
    {
        if (foundMode)
        {
            foundMode = false;
            Arrange();
            Tell();
            return;
        }
        if (!ventureMode && !venture)
        {
            Over(SavesText.NoVentureTitle, new[]
            {
                SavesText.VentureIs, "",
                string.Format(SavesText.NoSavesIn, ventureLooked),
                SavesText.PlayVentureOnce,
            }, false, new Btn { Text = SavesText.Ok, Act = CloseOver, Primary = true });
            return;
        }
        ventureMode = !ventureMode;
        Arrange();
        Tell();
    }

    // "From a folder or file...": a folder, or a backup file, chosen in Windows' own browser
    void PickSource()
    {
        Over(SavesText.PickTitle, new[] { SavesText.PickText }, false,
             new Btn { Text = SavesText.PickFolder, Primary = true, Act = () => { CloseOver(); PickFolder(); } },
             new Btn { Text = SavesText.PickFile, Act = () => { CloseOver(); PickFile(); } },
             new Btn { Text = SavesText.Cancel, Act = CloseOver });
    }

    void PickFolder()
    {
        using (var d = new FolderBrowserDialog { Description = SavesText.PickFolderHelp, ShowNewFolderButton = false })
            if (d.ShowDialog(FindForm()) == DialogResult.OK && d.SelectedPath.Length > 0) Scan(d.SelectedPath);
    }

    void PickFile()
    {
        using (var d = new OpenFileDialog { Title = SavesText.PickFileTitle, Filter = SavesText.PickFilter, CheckFileExists = true, Multiselect = false })
            if (d.ShowDialog(FindForm()) == DialogResult.OK) Scan(d.FileName);
    }

    // the save tool's reason (headset.py's FOUND_WHY keys) -> its line
    static string WhyText(string why)
    {
        switch (why)
        {
            case "missing": return SavesText.WhyMissing;
            case "unreadable": return SavesText.WhyUnreadable;
            case "too_many": return SavesText.WhyTooMany;
            case "too_big": return SavesText.WhyTooBig;
            case "damaged": return SavesText.WhyDamaged;
            case "other_game": return SavesText.WhyOtherGame;
            case "backups_none": return SavesText.WhyBackupsNone;
            case "backups_unreadable": return SavesText.WhyBackupsUnreadable;
            case "backups_untried": return SavesText.WhyBackupsUntried;
            default: return SavesText.WhyNone;
        }
    }

    void Scan(string path)
    {
        string name = Path.GetFileName(path.TrimEnd('\\', '/'));
        if (name.Length == 0) name = path;
        Run(string.Format(SavesText.Searching, Shorten(name, 40)), "found-json --path " + Quote(path), (code, text) =>
        {
            IDictionary doc = Parse(text);
            if (code != 0 || doc == null) { NotDone(SavesText.Failed, text); return; }
            if (!Get(doc, "found", false))
            {
                Failed = false;
                Over(SavesText.NothingFoundTitle, new[] { WhyText(Get(doc, "why", "none")) }, false,
                     new Btn { Text = SavesText.Ok, Act = CloseOver, Primary = true });
                return;
            }
            Failed = false;
            foundMode = true;
            foundPath = path;
            foundName = Get(doc, "name", name);
            foundIsFolder = Get(doc, "kind", "file") == "folder";
            var cards = new Hashtable();
            cards["slots"] = doc["cards"];
            cards["vault_files"] = Get(doc, "vault_files", 0);
            ReadSlots(foundSide, cards);
            // a backup file: its name and when it was made (the tool gives "" when no believable time is known)
            string made = Get(doc, "made", "");
            int backups = Get(doc, "backups", 0), passed = Get(doc, "passed", 0);
            foundSide.Info = made.Length > 0 ? string.Format(SavesText.FileMade, Shorten(foundName, 40), made)
                           : backups > 0 ? Shorten(foundName, 62) : Shorten(path, 62);
            Arrange();
            var notes = new List<string>();
            if (passed > 0) notes.Add(SavesText.BackupOlder);
            else if (backups > 1) notes.Add(string.Format(SavesText.BackupNewest, backups));
            if (Get(doc, "more", 0) > 0) notes.Add(SavesText.MoreInside);
            if (Get(doc, "damaged", 0) > 0) notes.Add(SavesText.Damaged);
            if (notes.Count > 0) Over(SavesText.NotAllTitle, notes.ToArray(), false, new Btn { Text = SavesText.Ok, Act = CloseOver, Primary = true });
        });
    }

    void Undo(string kind)
    {
        string where = KindName(kind);
        string verb = kind == "pc" ? "import-saves" : kind == "headset" ? "export-saves" : "export-venture";
        Over(SavesText.UndoTitle, new[]
        {
            string.Format(SavesText.UndoText, where),
            SavesText.UndoBackup,
        }, false,
        new Btn { Text = SavesText.PutBack, Primary = true, Act = () =>
        {
            overTitle = null;
            Run(string.Format(SavesText.PuttingBack, where), verb + " --restore --yes", (code, text) =>
            {
                if (code == 0) Done(Tail(text, 2)); else NotDone(SavesText.NothingChanged, text);
            });
        } },
        new Btn { Text = SavesText.Cancel, Act = CloseOver });
    }

    // the second undo button: the device shown besides this PC
    string OtherKind() { return ventureMode || (foundMode && foundDest == "venture") ? "venture" : "headset"; }

    // ------------------------------------------------------------------------------------------------ Export, Delete
    // shown over the selected card, unless it is a found one (the picked file is only read)
    bool CardButtons()
    {
        return selSide >= 0 && !dragging && sides[selSide].Ready && sides[selSide].Kind != "found" && !sides[selSide].Slots[selSlot].Empty;
    }

    RectangleF ExportRect(int side, int i) { RectangleF r = Card(side, i); return new RectangleF(r.X + 12, r.Y + 10, 84, 30); }

    RectangleF DeleteRect(int side, int i) { RectangleF r = Card(side, i); return new RectangleF(r.Right - 96, r.Y + 10, 84, 30); }

    void AskExport()
    {
        if (!CardButtons()) return;
        Slot s = sides[selSide].Slots[selSlot];
        string kind = sides[selSide].Kind;
        string day = DateTimeOffset.FromUnixTimeSeconds(s.SavedTime > 0 ? s.SavedTime : 0).LocalDateTime.ToString("yyyy-MM-dd");
        string tag = kind == "pc" ? SavesText.ExportPc : kind == "headset" ? SavesText.ExportQuest : SavesText.ExportVenture;
        int side = selSide, slot = selSlot;
        using (var d = new SaveFileDialog { Filter = SavesText.ExportFilter, DefaultExt = "zip", AddExtension = true, OverwritePrompt = true,
                                            FileName = string.Format(SavesText.ExportName, tag, s.Number, day) })
            if (d.ShowDialog(FindForm()) == DialogResult.OK) Export(side, slot, d.FileName);
    }

    void Export(int side, int i, string path)
    {
        int n = sides[side].Slots[i].Number;
        string where = SideName(side);
        Unselect();
        Run(string.Format(SavesText.Exporting, n), "export-slot --side " + sides[side].Kind + " --slot " + n + " --zip " + Quote(path) + (vault ? " --vault" : ""),
            (code, text) =>
        {
            if (code == 0) { Failed = false; Over(SavesText.Done, new[] { string.Format(SavesText.Exported, n, where, Path.GetFileName(path)) }, false,
                                                   new Btn { Text = SavesText.Ok, Act = CloseOver, Primary = true }); }
            else NotDone(SavesText.NothingSaved, text);
        });
    }

    void StartHold(bool byKey)
    {
        holdSide = selSide; holdSlot = selSlot;
        holdHeld = true;
        holdByKey = byKey;
        holdClock.Restart();
        holdTick.Start();
        Invalidate();
    }

    // 60 times a second while Delete is held or still emptying: the fill follows the clock, not the ticks
    void HoldTick()
    {
        double dt = holdClock.Elapsed.TotalSeconds;
        holdClock.Restart();
        holdFill = HoldFill.Step(holdFill, holdHeld, dt);
        if (autoHold >= 0)
        {
            autoHeldFor += dt;
            if (!autoHoldShot && autoHeldFor >= Math.Min(autoHold, HoldFill.Seconds / 2))
            {
                autoHoldShot = true;
                Invalidate();
                Update();
                if (MidHold != null) MidHold();
            }
        }
        if (holdHeld && HoldFill.Complete(holdFill))
        {
            autoHold = -1;
            holdTick.Stop();
            int side = holdSide, slot = holdSlot;
            Delete(side, slot);
            return;
        }
        if (autoHold >= 0 && autoHeldFor >= autoHold) { autoHold = -1; holdHeld = false; Tell(); }
        if (!holdHeld && holdFill <= 0) { holdTick.Stop(); Tell(); }      // empty again (tests go on from here)
        Invalidate();
    }

    void Delete(int side, int i)
    {
        int n = sides[side].Slots[i].Number;
        Unselect();
        Run(string.Format(SavesText.Deleting, n, SideName(side)), "delete-slot --side " + sides[side].Kind + " --slot " + n + " --yes", (code, text) =>
        {
            if (code == 0) { Failed = false; Refresh_(); }
            else NotDone(SavesText.NothingChanged, text);
        });
    }

    // ------------------------------------------------------------------------------------------------ the mouse
    RectangleF Card(int side, int i) { return new RectangleF(RowX + i * (CardW + Gap), side == PC ? PcY : HsY, CardW, CardH); }

    bool CardAt(PointF p, out int side, out int slot)
    {
        for (side = 0; side < 2; side++)
            for (slot = 0; slot < 3; slot++)
                if (Card(side, slot).Contains(p)) return true;
        side = slot = -1;
        return false;
    }

    // a card can be picked up, or clicked to select it: its side is read and it holds a save
    bool Holds(int side, int slot) { return side >= 0 && sides[side].Ready && !sides[side].Slots[slot].Empty; }

    // a card can be dragged: with found saves shown only those (the upper row is where they go)
    bool CanDrag(int side, int slot) { return Holds(side, slot) && !(foundMode && side == PC); }

    // a card can be dropped on: not on found saves
    bool CanDrop(int side) { return sides[side].Ready && sides[side].Kind != "found"; }

    PointF Logical(MouseEventArgs e) { return new PointF(e.X / Zoom, e.Y / Zoom); }

    protected override void OnMouseDown(MouseEventArgs e)
    {
        base.OnMouseDown(e);
        if (e.Button == MouseButtons.Left) Down(Logical(e));
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        base.OnMouseMove(e);
        Move_(Logical(e));
    }

    protected override void OnMouseUp(MouseEventArgs e)
    {
        base.OnMouseUp(e);
        if (e.Button == MouseButtons.Left) Up(Logical(e));
    }

    protected override void OnMouseLeave(EventArgs e)
    {
        base.OnMouseLeave(e);
        if (holdHeld && !holdByKey) holdHeld = false;
        if (!dragging) { mouse = new PointF(-1, -1); Invalidate(); }
    }

    void Down(PointF p)
    {
        mouse = p;
        pressSide = pressSlot = -1;
        pressBtn = 0;
        dragging = false;
        if (busy || overTitle != null) return;
        if (!Focused) Focus();
        focusByKey = false;
        if (CardButtons())
        {
            if (ExportRect(selSide, selSlot).Contains(p)) { pressBtn = 1; focusBtn = 1; Invalidate(); return; }
            if (DeleteRect(selSide, selSlot).Contains(p)) { pressBtn = 2; focusBtn = 2; StartHold(false); return; }
        }
        int side, slot;
        if (CardAt(p, out side, out slot) && CanDrag(side, slot)) { pressSide = side; pressSlot = slot; pressAt = p; }
    }

    void Move_(PointF p)
    {
        mouse = p;
        if (holdHeld && !holdByKey && !DeleteRect(holdSide, holdSlot).Contains(p)) holdHeld = false;   // off the button: it empties
        if (pressSide >= 0 && !dragging && (Math.Abs(p.X - pressAt.X) > 6 || Math.Abs(p.Y - pressAt.Y) > 6))
        {
            dragging = true;
            Unselect();
        }
        Invalidate();
    }

    void Up(PointF p)
    {
        mouse = p;
        if (pressBtn != 0)
        {
            int b = pressBtn;
            pressBtn = 0;
            if (b == 2) holdHeld = false;
            else if (CardButtons() && ExportRect(selSide, selSlot).Contains(p)) AskExport();
            Invalidate();
            return;
        }
        if (dragging)
        {
            int fromSide = pressSide, fromSlot = pressSlot, side, slot;
            dragging = false;
            pressSide = pressSlot = -1;
            if (CardAt(p, out side, out slot) && CanDrop(side) && !(side == fromSide && slot == fromSlot) && !busy)
            {
                if (side == fromSide) AskSwap(side, fromSlot, slot);
                else Ask(fromSide, fromSlot, side, slot);
            }
            Invalidate();
            return;
        }
        pressSide = pressSlot = -1;
        Click_(p);
    }

    bool CanTarget(int side) { return selSide >= 0 && side != selSide && CanDrop(side) && !(foundMode && selSide == PC); }

    void Click_(PointF p)
    {
        if (busy) return;
        if (overTitle != null)
        {
            foreach (Btn b in overButtons) if (b.R.Contains(p)) { b.Act(); return; }
            return;
        }
        foreach (Btn b in buttons) if (b.Enabled && b.R.Contains(p)) { b.Act(); Invalidate(); return; }
        int side, i;
        if (CardAt(p, out side, out i) && sides[side].Ready)
        {
            if (CanTarget(side)) { Ask(selSide, selSlot, side, i); return; }
            if (side == selSide && i == selSlot) Unselect();
            else if (!sides[side].Slots[i].Empty) { Unselect(); selSide = side; selSlot = i; }
            Invalidate();
            return;
        }
        Unselect();
        Invalidate();
    }

    // tests: what a person would do with the mouse or a key, done by itself. False: not now (busy, or nothing to press).
    //   drag=pc,1,hs,3   click=pc,2   ok (the panel's first button)   cancel (its last)   undo=pc|hs|venture   vault
    //   venture   refresh   back   pick (the panel before the file browser)   pickfile=PATH (a folder or file, no
    //   browser)   dest=pc|hs|venture (where found saves go)   select=pc,2 (Export and Delete show)   export=PATH (of
    //   the selected save, no browser)   holddelete=SECONDS (Delete held that long: MidHold takes a picture at
    //   SECONDS or half of HoldFill.Seconds, whichever comes first)
    public bool Auto(string t)
    {
        if (busy || !loaded || holdHeld || holdFill > 0 || autoHold >= 0) return false;
        if (t == "ok" || t == "cancel")
        {
            if (overTitle == null || overButtons.Count == 0) return false;
            overButtons[t == "ok" ? 0 : overButtons.Count - 1].Act();
            Invalidate();
            return true;
        }
        if (overTitle != null) return false;
        if (t == "back") { if (Back != null) Back(); return true; }
        if (t == "refresh") { Refresh_(); return true; }
        if (t == "vault") { vault = !vault; Invalidate(); Tell(); return true; }
        if (t == "venture") { ToggleVenture(); return true; }
        if (t == "pick") { PickSource(); return true; }
        if (t.StartsWith("pickfile=")) { Scan(t.Substring(9)); return true; }
        if (t.StartsWith("export="))
        {
            if (!CardButtons()) return false;
            Export(selSide, selSlot, t.Substring(7));
            return true;
        }
        if (t.StartsWith("undo=")) { string k = t.Substring(5); Undo(k == "hs" ? "headset" : k); return true; }
        if (t.StartsWith("dest="))
        {
            string k = t.Substring(5);
            foundDest = k == "hs" ? "headset" : k;
            Arrange();
            Tell();
            return true;
        }
        if (t.StartsWith("holddelete="))
        {
            double secs;
            if (!CardButtons() || !double.TryParse(t.Substring(11), System.Globalization.NumberStyles.Float,
                                                    System.Globalization.CultureInfo.InvariantCulture, out secs)) return false;
            autoHold = secs;
            autoHeldFor = 0;
            autoHoldShot = false;
            focusBtn = 2;
            StartHold(false);
            return true;
        }
        string[] w = t.Substring(t.IndexOf('=') + 1).Split(',');
        if ((t.StartsWith("click=") || t.StartsWith("select=")) && w.Length == 2)
        {
            int side = w[0] == "pc" ? PC : HS, slot = int.Parse(w[1]) - 1;
            if (t.StartsWith("select="))
            {
                if (!Holds(side, slot)) return false;
                Unselect();
                selSide = side;
                selSlot = slot;
                Invalidate();
                Tell();
                return true;
            }
            PointF c = Middle(Card(side, slot));
            Down(c);
            Up(c);
            Tell();
            return true;
        }
        if (t.StartsWith("drag=") && w.Length == 4)
        {
            PointF a = Middle(Card(w[0] == "pc" ? PC : HS, int.Parse(w[1]) - 1)), b = Middle(Card(w[2] == "pc" ? PC : HS, int.Parse(w[3]) - 1));
            Down(a);
            Move_(new PointF(a.X + 12, a.Y + 12));
            Move_(new PointF(b.X + 20, b.Y - 30));
            if (MidDrag != null) MidDrag();
            Up(new PointF(b.X + 20, b.Y - 30));
            if (overTitle == null) Tell();       // nothing came of it: go on all the same
            return true;
        }
        return false;
    }

    static PointF Middle(RectangleF r) { return new PointF(r.X + r.Width / 2, r.Y + r.Height / 2); }

    // ------------------------------------------------------------------------------------------------ drawing
    static GraphicsPath Round(RectangleF r, float rad)
    {
        var p = new GraphicsPath();
        float d = rad * 2;
        p.AddArc(r.X, r.Y, d, d, 180, 90);
        p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
        p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
        p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
        p.CloseFigure();
        return p;
    }

    static void Text_(Graphics g, string s, float size, FontStyle style, Color c, RectangleF r, StringAlignment h = StringAlignment.Center,
                      StringAlignment v = StringAlignment.Center)
    {
        using (var f = new Font(Family, size, style, GraphicsUnit.Pixel))
        using (var b = new SolidBrush(c))
        using (var sf = new StringFormat { Alignment = h, LineAlignment = v, Trimming = StringTrimming.EllipsisCharacter })
            g.DrawString(s, f, b, r, sf);
    }

    // what letting go of the dragged card here would do, or null
    string DropWord(int side, int i)
    {
        if (!dragging || !CanDrop(side) || (side == pressSide && i == pressSlot)) return null;
        bool empty = sides[side].Slots[i].Empty;
        if (side == pressSide) return empty ? SavesText.DropMove : SavesText.DropSwap;
        return empty ? SavesText.DropCopy : SavesText.DropOverwrite;
    }

    void DrawCard(Graphics g, int side, int i)
    {
        RectangleF r = Card(side, i);
        Slot s = sides[side].Slots[i];
        bool ready = sides[side].Ready, over = r.Contains(mouse) && overTitle == null && !busy && ready;
        bool selected = side == selSide && i == selSlot, target = CanTarget(side);
        bool lifted = dragging && side == pressSide && i == pressSlot;
        string drop = over ? DropWord(side, i) : null;
        Color edge = !ready ? Color.FromArgb(70, 70, 70) : drop != null || selected ? Bright
                   : over && (target || !s.Empty) && !dragging ? LineOver : Line;
        float width = drop != null ? 3f : selected ? 2.6f : 1.6f;
        using (GraphicsPath path = Round(r, 22))
        {
            using (var fill = new SolidBrush(!ready ? Color.FromArgb(47, 47, 47) : drop != null ? Raised : CardFill)) g.FillPath(fill, path);
            using (var pen = new Pen(edge, width)) g.DrawPath(pen, path);
        }
        Color ink = !ready ? Faint : lifted ? Faint : Ink;
        var top = new RectangleF(r.X + 10, r.Y + 34, r.Width - 20, 110);
        if (!ready) Text_(g, "-", 15, FontStyle.Bold, ink, top);
        else if (s.Empty) Text_(g, SavesText.NewGame, 13, FontStyle.Bold, Dim, new RectangleF(r.X, r.Y + 74, r.Width, 24));
        else
        {
            string stats = s.HasStats
                ? string.Format(SavesText.Stats, s.Xp.ToString("N0"), s.Level, s.Certifications, s.WorkOrders, s.Playtime)
                : SavesText.NewGame;
            Text_(g, stats, 13, FontStyle.Bold, ink, top);
            if (s.RunInProgress) Text_(g, SavesText.RunInProgress, 11.5f, FontStyle.Bold, ink, new RectangleF(r.X, r.Y + 146, r.Width, 18));
            Text_(g, string.Format(SavesText.CardSaved, s.Saved), 11, FontStyle.Regular, lifted ? Faint : Dim, new RectangleF(r.X, r.Y + 166, r.Width, 18));
        }
        if (drop != null) Text_(g, drop, 12, FontStyle.Bold, Bright, new RectangleF(r.X, r.Y + 12, r.Width, 18));
        else if (target && ready && over) Text_(g, s.Empty ? SavesText.DropCopy : SavesText.DropOverwrite, 12, FontStyle.Bold, Bright, new RectangleF(r.X, r.Y + 12, r.Width, 18));
        Text_(g, string.Format(SavesText.Slot, i + 1), 27, FontStyle.Bold, ink, new RectangleF(r.X, r.Bottom - 62, r.Width, 40));
        if (selected && CardButtons() && overTitle == null)
        {
            DrawButton(g, new Btn { R = ExportRect(side, i), Text = SavesText.Export }, focusByKey && focusBtn == 1);
            DrawDelete(g, DeleteRect(side, i), focusByKey && focusBtn == 2);
        }
    }

    void DrawButton(Graphics g, Btn b, bool focus = false)
    {
        bool over = b.Enabled && b.R.Contains(mouse) && !busy && !dragging;
        Color fill = b.Primary ? (over ? Color.White : Color.FromArgb(228, 228, 228)) : over ? Color.FromArgb(76, 76, 76) : Raised;
        Color edge = !b.Enabled ? Color.FromArgb(72, 72, 72) : b.Danger ? Red : b.On ? Bright : b.Primary ? fill : Line;
        Color ink = !b.Enabled ? Faint : b.Primary ? Color.FromArgb(30, 30, 30) : b.Danger ? Red : Ink;
        using (GraphicsPath path = Round(b.R, 6))
        {
            using (var brush = new SolidBrush(b.Enabled ? fill : Color.FromArgb(50, 50, 50))) g.FillPath(brush, path);
            using (var pen = new Pen(edge, 1.4f)) g.DrawPath(pen, path);
        }
        Text_(g, b.Text, 13, FontStyle.Bold, ink, b.R);
        if (focus) FocusRing(g, b.R);
    }

    static void FocusRing(Graphics g, RectangleF r)
    {
        var f = RectangleF.Inflate(r, 3, 3);
        using (GraphicsPath path = Round(f, 8))
        using (var pen = new Pen(Bright, 1.2f) { DashStyle = DashStyle.Dot }) g.DrawPath(pen, path);
    }

    // Delete: red fills it from the left as it is held; the label is black where the red is under it, red elsewhere
    void DrawDelete(Graphics g, RectangleF r, bool focus)
    {
        bool hot = HeldHere() || (r.Contains(mouse) && !busy && !dragging);
        float edgeX = r.X + (float)(r.Width * holdFill);
        GraphicsState saved = g.Save();
        using (GraphicsPath path = Round(r, 6))
        {
            using (var brush = new SolidBrush(hot ? Color.FromArgb(76, 76, 76) : Raised)) g.FillPath(brush, path);
            if (holdFill > 0)
            {
                g.SetClip(path);
                g.IntersectClip(new RectangleF(r.X, r.Y, edgeX - r.X, r.Height));
                using (var red = new SolidBrush(Red)) g.FillRectangle(red, r);
                g.Restore(saved);
                saved = g.Save();
            }
            using (var pen = new Pen(Red, 1.4f)) g.DrawPath(pen, path);
        }
        // the label twice, each clipped to its side of the fill's edge
        g.SetClip(new RectangleF(edgeX, r.Y, r.Right - edgeX + 1, r.Height));
        Text_(g, SavesText.Delete, 13, FontStyle.Bold, Red, r);
        g.Restore(saved);
        if (holdFill > 0)
        {
            saved = g.Save();
            g.SetClip(new RectangleF(r.X - 1, r.Y, edgeX - r.X + 1, r.Height));
            Text_(g, SavesText.Delete, 13, FontStyle.Bold, Black, r);
            g.Restore(saved);
        }
        if (focus) FocusRing(g, r);
    }

    bool HeldHere() { return holdHeld && holdSide == selSide && holdSlot == selSlot; }

    void RowTitle(Graphics g, int side, float y, string title, bool info = true)
    {
        Text_(g, title, 17, FontStyle.Bold, Ink, new RectangleF(RowX, y, 300, 24), StringAlignment.Near);
        if (info) Text_(g, sides[side].Info, 11.5f, FontStyle.Regular, Dim, new RectangleF(RowX + 200, y + 3, RowW - 200, 20), StringAlignment.Far);
    }

    static string RowName(string kind)
    {
        return kind == "pc" ? SavesText.RowPc : kind == "headset" ? SavesText.RowQuest : SavesText.RowVenture;
    }

    void Draw(Graphics g)
    {
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
        g.ScaleTransform(Zoom, Zoom);
        g.Clear(Bg);
        Text_(g, SavesText.Title, 26, FontStyle.Bold, Ink, new RectangleF(RowX - 2, 16, 300, 36), StringAlignment.Near);
        RowTitle(g, PC, PcY - 32, RowName(sides[PC].Kind), !foundMode);
        RowTitle(g, HS, HsY - 32, foundMode ? (foundIsFolder ? SavesText.RowFolder : SavesText.RowFile) : RowName(sides[HS].Kind));
        for (int side = 0; side < 2; side++) for (int i = 0; i < 3; i++) if (!(side == selSide && i == selSlot)) DrawCard(g, side, i);
        if (selSide >= 0) DrawCard(g, selSide, selSlot);      // last: its two buttons stay on top

        // between the rows: what to do next, or what stands in the way
        string hint, warn = null;
        if (!loaded) hint = "";
        else if (foundMode && dragging) hint = SavesText.HintFoundDrag;
        else if (foundMode && selSide == HS) hint = string.Format(SavesText.HintSelected, SideName(PC), sides[HS].Slots[selSlot].Number);
        else if (foundMode) hint = SavesText.HintFound;
        else if (dragging) hint = SavesText.HintDragging;
        else if (selSide < 0) hint = SavesText.Hint;
        else hint = string.Format(SavesText.HintSelected, SideName(1 - selSide), selSlot + 1);
        for (int side = 0; side < 2 && loaded && warn == null; side++)
        {
            Side s = sides[side];
            if (s.Kind == "headset" && !s.Ready) warn = string.Format(SavesText.ConnectQuest, s.Problem);
            else if (s.Kind == "venture" && !s.Ready) warn = SavesText.VentureMissing;
        }
        for (int side = 0; side < 2 && warn == null; side++)
            if (sides[side].GameRunning)
                warn = sides[side].Kind == "pc" ? SavesText.RunningPc : sides[side].Kind == "headset" ? SavesText.RunningQuest : SavesText.RunningVenture;
        var mid = new RectangleF(RowX - 80, PcY + CardH + 4, RowW + 160, HsY - 32 - (PcY + CardH + 4));
        if (warn != null && !dragging) Text_(g, warn, 12.5f, FontStyle.Bold, Amber, mid);
        else Text_(g, hint, 12.5f, FontStyle.Regular, Dim, mid);

        buttons.Clear();
        float by = HsY + CardH + 26;
        buttons.Add(new Btn { R = new RectangleF(RowX + RowW - 96, 18, 96, 34), Text = SavesText.Back, Act = () => { if (Back != null) Back(); } });
        buttons.Add(new Btn { R = new RectangleF(RowX + RowW - 96 - 10 - 132, 18, 132, 34),
                              Text = foundMode ? (ventureMode ? SavesText.FromVenture : SavesText.FromQuest) : ventureMode ? SavesText.FromQuest : SavesText.FromVenture,
                              On = ventureMode && !foundMode, Act = ToggleVenture });
        buttons.Add(new Btn { R = new RectangleF(RowX + RowW - 96 - 10 - 132 - 10 - 196, 18, 196, 34), Text = SavesText.FromFile, On = foundMode, Act = PickSource });
        if (foundMode)
        {
            string[] kinds = { "pc", "headset", "venture" };
            string[] names = { SavesText.DestPc, SavesText.DestQuest, SavesText.DestVenture };
            for (int k = 0; k < 3; k++)
            {
                string kind = kinds[k];
                buttons.Add(new Btn { R = new RectangleF(RowX + RowW - (3 - k) * 98 + 6, PcY - 36, 92, 28), Text = names[k], On = foundDest == kind,
                                      Enabled = kind != "venture" || venture, Act = () => { foundDest = kind; Arrange(); } });
            }
        }
        buttons.Add(new Btn { R = new RectangleF(RowX, by, 104, 34), Text = SavesText.Refresh, Act = Refresh_ });
        buttons.Add(new Btn { R = new RectangleF(RowX + 114, by, 156, 34), Text = vault ? SavesText.VaultOn : SavesText.VaultOff, On = vault, Act = () => vault = !vault });
        buttons.Add(new Btn { R = new RectangleF(RowX + RowW - 366, by, 166, 34), Text = SavesText.UndoPc, Enabled = backupPc, Act = () => Undo("pc") });
        bool v = OtherKind() == "venture";
        buttons.Add(new Btn { R = new RectangleF(RowX + RowW - 190, by, 190, 34), Text = v ? SavesText.UndoVenture : SavesText.UndoQuest,
                              Enabled = v ? backupVenture && ventureSide.Ready : backupHs && questSide.Ready, Act = () => Undo(OtherKind()) });
        foreach (Btn b in buttons) DrawButton(g, b);
        Text_(g, SavesText.Footer, 11, FontStyle.Regular, Dim, new RectangleF(0, by + 42, W, 18));

        if (dragging && pressSide >= 0)
        {
            // the card in hand: a small tag at the pointer
            var r = new RectangleF(mouse.X - 64, mouse.Y - 26, 128, 52);
            using (GraphicsPath path = Round(r, 10))
            {
                using (var fill = new SolidBrush(Color.FromArgb(235, 72, 72, 72))) g.FillPath(fill, path);
                using (var pen = new Pen(Bright, 1.6f)) g.DrawPath(pen, path);
            }
            string kind = sides[pressSide].Kind;
            Text_(g, string.Format(SavesText.Slot, pressSlot + 1), 17, FontStyle.Bold, Ink, new RectangleF(r.X, r.Y + 4, r.Width, 24));
            Text_(g, kind == "pc" ? SavesText.ThisPc : kind == "headset" ? SavesText.Quest : kind == "venture" ? SavesText.Venture : SavesText.Found,
                  11, FontStyle.Regular, Dim, new RectangleF(r.X, r.Y + 28, r.Width, 16));
        }

        if (busy || overTitle != null)
            using (var veil = new SolidBrush(Color.FromArgb(busy ? 140 : 170, 30, 30, 30))) g.FillRectangle(veil, 0, 0, W, H);
        if (busy)
        {
            var r = new RectangleF(W / 2 - 230, H / 2 - 40, 460, 80);
            using (GraphicsPath path = Round(r, 10))
            {
                using (var fill = new SolidBrush(CardFill)) g.FillPath(fill, path);
                using (var pen = new Pen(Line, 1.6f)) g.DrawPath(pen, path);
            }
            Text_(g, busyText, 15, FontStyle.Bold, Ink, r);
        }
        else if (overTitle != null)
        {
            // the lines as one block that wraps: the tool's own messages can be long
            float w = 600, h;
            string body = string.Join("\n", overLines);
            using (var f = new Font(Family, 13, FontStyle.Regular, GraphicsUnit.Pixel))
                h = g.MeasureString(body, f, (int)(w - 48)).Height + 12;
            var r = new RectangleF(W / 2 - w / 2, H / 2 - (h + 140) / 2, w, h + 140);
            using (GraphicsPath path = Round(r, 12))
            {
                using (var fill = new SolidBrush(CardFill)) g.FillPath(fill, path);
                using (var pen = new Pen(overWarn ? Amber : LineOver, overWarn ? 2.2f : 1.6f)) g.DrawPath(pen, path);
            }
            Text_(g, overTitle, 21, FontStyle.Bold, overWarn ? Amber : Ink, new RectangleF(r.X + 16, r.Y + 20, r.Width - 32, 32));
            using (var f = new Font(Family, 13, FontStyle.Regular, GraphicsUnit.Pixel))
            using (var b = new SolidBrush(Color.FromArgb(215, 215, 215)))
            using (var sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Near })
                g.DrawString(body, f, b, new RectangleF(r.X + 24, r.Y + 66, r.Width - 48, h), sf);
            float total = -14, bx;
            foreach (Btn b in overButtons) total += Math.Max(110, b.Text.Length * 8.2f + 40) + 14;
            bx = W / 2 - total / 2;
            foreach (Btn b in overButtons)
            {
                float wide = Math.Max(110, b.Text.Length * 8.2f + 40);
                b.R = new RectangleF(bx, r.Bottom - 56, wide, 36);
                bx += wide + 14;
                DrawButton(g, b);
            }
        }
    }

    protected override void OnPaint(PaintEventArgs e) { Draw(e.Graphics); }

    protected override void Dispose(bool disposing)
    {
        if (disposing) holdTick.Dispose();
        base.Dispose(disposing);
    }
}
