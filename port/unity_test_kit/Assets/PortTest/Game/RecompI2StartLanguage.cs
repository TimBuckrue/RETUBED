using System;
using System.Globalization;
using System.Reflection;
using System.Threading;
using UnityEngine;

namespace PortTest
{
    // PORT, A DELIBERATE DIFFERENCE FROM THE ORIGINAL (port/REPAIRS.md #575, approved by the owner 2026-12-17) -
    // NOT recovered code. When the system language is not one of the game's languages, the game's texts start in English.
    //
    // Why: I2 Localization picks its start language (LocalizationManager.SelectStartupLanguage) from the saved choice,
    // else the device language when the table has it, else the FIRST ENABLED COLUMN of the table. The game's table
    // (Resources "I2Languages", on PC <content>/i2languages.json, #421) begins with "Description", a notes column with no
    // language code and no texts, so on a system set to any language outside English, French, German, Italian,
    // Portuguese, and Spanish (Danish, Turkish, Japanese, ...) the current language is "Description". A lookup in it
    // finds an empty cell, and I2's fallback for a column without a code finds nothing, so LocalizationManager.GetTranslation
    // returns the term: every text that goes through I2's current language (LocalizedString, Localize components) shows
    // its key, for example the VendO's "VendOS/SpawnR/FillableSpawnPrefix30" on the SpawnR fill button. The game's own
    // StringExtension.T() / Title() / Desc() ask for the English columns and are not affected. The Quest original does
    // the same on a headset set to such a language (it reads java.util.Locale instead of Application.systemLanguage, same
    // table, same code), so this is a difference from the original, not a repair of the PC's.
    //
    // How: after the first scene has loaded (PortI2Languages.Register has put the table in place before it), when the
    // start language has no language code, the language becomes English for this start, not saved (RememberLanguage
    // false: a player who later sets the system to French still gets French). I2's culture switch is off in the game
    // (mChangeCultureInfo false), so the thread culture, number and date formats, and saves are unchanged. A system
    // language the table has (English, French, German, Italian, Portuguese, Spanish) is left exactly as on the Quest.
    //
    // Test switches (self-test only): -porttest-device-language <SystemLanguage name> stands in for the system language
    // (I2's device language, read only when empty, is set before anything reads it), -porttest-culture <name> runs the
    // start under that culture, -porttest-no-i2-english leaves I2's choice as it is (the comparison run).
    public static class RecompI2StartLanguage
    {
        public const string NoFixSwitch = "-porttest-no-i2-english";
        public const string DeviceLanguageSwitch = "-porttest-device-language";
        public const string CultureSwitch = "-porttest-culture";
        public const string Fallback = "English", FallbackCode = "en";

        static readonly Type LocMgr = Type.GetType("I2.Loc.LocalizationManager, I2.Runtime");
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;

        /// <summary>The device language I2 used, the language it picked, and whether this start switched it.</summary>
        public static string DeviceLanguage { get; private set; }
        public static string StartLanguage { get; private set; }
        public static bool Switched { get; private set; }
        public static bool Checked { get; private set; }
        /// <summary>Test runs: what the switches set (null when not given).</summary>
        public static string TestDeviceLanguage { get; private set; }
        public static string TestCulture { get; private set; }
        public static string SavedLanguageAtStart { get; private set; }

        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            for (int i = 0; i < a.Length - 1; i++)
                if (string.Equals(a[i], name, StringComparison.OrdinalIgnoreCase)) return a[i + 1];
            return null;
        }

        static bool Has(string name)
        {
            foreach (var a in Environment.GetCommandLineArgs())
                if (string.Equals(a, name, StringComparison.OrdinalIgnoreCase)) return true;
            return false;
        }

        // The earliest stage there is (before AfterAssembliesLoaded, BeforeSplashScreen, BeforeSceneLoad, and so before
        // PortI2Languages.Register and anything that asks I2 for a text).
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void TestSwitches()
        {
            string culture = Arg(CultureSwitch);
            if (!string.IsNullOrEmpty(culture))
            {
                try
                {
                    var c = CultureInfo.GetCultureInfo(culture);
                    CultureInfo.DefaultThreadCurrentCulture = c;
                    CultureInfo.DefaultThreadCurrentUICulture = c;
                    Thread.CurrentThread.CurrentCulture = c;
                    Thread.CurrentThread.CurrentUICulture = c;
                    TestCulture = c.Name;
                    Debug.Log($"[RecompLanguage] test: culture {c.Name} for this start ({CultureSwitch})");
                }
                catch (Exception ex) { Debug.LogWarning($"[RecompLanguage] test: culture '{culture}' not set: {ex.Message}"); }
            }
            string device = Arg(DeviceLanguageSwitch);
            if (!string.IsNullOrEmpty(device))
            {
                var f = LocMgr?.GetField("mCurrentDeviceLanguage", Any);
                if (f == null) { Debug.LogWarning("[RecompLanguage] test: I2's device language field not found, the system language stays"); return; }
                f.SetValue(null, device);
                TestDeviceLanguage = device;
                Debug.Log($"[RecompLanguage] test: system language '{device}' for this start ({DeviceLanguageSwitch})");
            }
        }

        /// <summary>I2's saved language choice ("I2 Language"), "" when none.</summary>
        internal static string SavedLanguage()
        {
            var ps = Type.GetType("I2.Loc.PersistentStorage, I2.Runtime");
            return ps?.GetMethod("GetSetting_String", Any, null, new[] { typeof(string), typeof(string) }, null)
                ?.Invoke(null, new object[] { "I2 Language", "" }) as string;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Apply()
        {
            if (Application.isMobilePlatform || LocMgr == null) return;
            try
            {
                // CurrentLanguage runs I2's InitializeIfNeeded (the table is registered by now: PortI2Languages, BeforeSceneLoad)
                string lang = LocMgr.GetProperty("CurrentLanguage", Any)?.GetValue(null) as string;
                string code = LocMgr.GetProperty("CurrentLanguageCode", Any)?.GetValue(null) as string;
                DeviceLanguage = LocMgr.GetField("mCurrentDeviceLanguage", Any)?.GetValue(null) as string;
                StartLanguage = lang;
                Checked = true;
                try { SavedLanguageAtStart = SavedLanguage() ?? ""; } catch (Exception) { }
                if (string.IsNullOrEmpty(lang) || !string.IsNullOrEmpty(code)) return;   // no table, or a real language
                if (Has(NoFixSwitch))
                {
                    Debug.Log($"[RecompLanguage] the system language '{DeviceLanguage}' is not one of the game's languages, texts stay in '{lang}' ({NoFixSwitch})");
                    return;
                }
                var has = LocMgr.GetMethod("HasLanguage", Any, null, new[] { typeof(string), typeof(bool), typeof(bool), typeof(bool) }, null);
                if (has != null && !(bool)has.Invoke(null, new object[] { Fallback, false, true, true })) return;
                var set = LocMgr.GetMethod("SetLanguageAndCode", Any, null, new[] { typeof(string), typeof(string), typeof(bool), typeof(bool) }, null);
                if (set == null) { Debug.LogWarning("[RecompLanguage] I2's SetLanguageAndCode not found, texts stay in '" + lang + "'"); return; }
                set.Invoke(null, new object[] { Fallback, FallbackCode, false, true });
                Switched = true;
                Debug.Log($"[RecompLanguage] the system language '{DeviceLanguage}' is not one of the game's languages: texts switched from '{lang}' to {Fallback}");
            }
            catch (Exception ex)
            {
                Debug.LogWarning("[RecompLanguage] start language not checked: " + (ex.InnerException ?? ex).Message);
            }
        }
    }
}
