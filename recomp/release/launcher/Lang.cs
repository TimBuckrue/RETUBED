// The languages of the window. English is the source and the fallback: LauncherText, ModsText and SavesText hold it,
// and a key a language does not name is shown as written there. A language is one JSON file in
// recomp/release/launcher/lang/, named by its code (zh-CN.json):
//   {"name": "简体中文",                        the language's own name, as Options -> Language lists it
//    "strings": {"LauncherText.Title": "...",    keyed as the code names them: class.field of the window's C#, and
//                "gui.busy": "...",               gui.py's and modman.py's TEXT keys with their module in front
//                "modman.installed": "..."},
//    "text": {"Checking your APK": "..."}}       whole English lines of rl_build.py, update.py and the like (Tr), as
//                                                gui.py shows them in the log and in messages
// gui.py reads the same files with recomp/release/lang.py, and has the same rules for which language is in use.
//
// Which language: RETUBED_LANG (a code; tests), else <data>\launcher.json "lang", else on the first start the Windows
// display language when there is a file for it - remembered in <data>\launcher.json, so gui.py shows the same; else
// English. Options -> Language (Retubed.cs) saves another one and starts the window again.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Web.Script.Serialization;

internal sealed class LangChoice
{
    public string Code, Name;
    public LangChoice(string code, string name) { Code = code; Name = name; }
}

internal static class Lang
{
    [DllImport("kernel32.dll")] static extern ushort GetUserDefaultUILanguage();

    public const string English = "en";
    public static string Current = English;                                   // the code in use
    public static readonly List<LangChoice> Available = new List<LangChoice>();   // English first, then the files
    static Dictionary<string, string> strings = new Dictionary<string, string>();  // "LauncherText.Title" -> the text
    static Dictionary<string, string> lines = new Dictionary<string, string>();    // an English line -> the line

    // app: <app> (see Retubed.cs); data: <data>
    public static void Init(string app, string data)
    {
        Available.Clear();
        Available.Add(new LangChoice(English, "English"));
        strings = new Dictionary<string, string>();
        lines = new Dictionary<string, string>();
        string folder = Path.Combine(app, "converter", "recomp", "release", "launcher", "lang");
        var cats = new Dictionary<string, IDictionary>();
        try
        {
            var files = new List<string>(Directory.GetFiles(folder, "*.json"));
            files.Sort(StringComparer.OrdinalIgnoreCase);
            foreach (string f in files)
            {
                IDictionary d = Read(f);
                if (d == null) continue;
                string code = Path.GetFileNameWithoutExtension(f);
                cats[code] = d;
                string name = d.Contains("name") ? d["name"] as string : null;
                Available.Add(new LangChoice(code, string.IsNullOrEmpty(name) ? code : name));
            }
        }
        catch (Exception) { }

        string given = (Environment.GetEnvironmentVariable("RETUBED_LANG") ?? "").Trim();
        string saved = Setting(data);
        if (given.Length > 0) Current = Pick(cats, given);
        else if (saved.Length > 0) Current = Pick(cats, saved);
        else
        {
            Current = Pick(cats, SystemLanguage());
            if (Current != English) Save(data, Current);        // the first start remembers it (gui.py reads the same file)
        }
        IDictionary cat;
        if (Current != English && cats.TryGetValue(Current, out cat))
        {
            strings = Section(cat, "strings");
            lines = Section(cat, "text");
        }
    }

    // the text for key in the language in use, or english (the English in the code) when that language has none
    public static string T(string key, string english)
    {
        string v;
        return strings.TryGetValue(key, out v) ? v : english;
    }

    // a whole English line printed by rl_build.py, update.py or the like: the language's line, or the line itself
    public static string Tr(string english)
    {
        string v;
        return english != null && lines.TryGetValue(english, out v) ? v : english;
    }

    // <data>\launcher.json "lang" (the file gui.py's lang.py reads and gui.py set --lang writes), or ""
    public static string Setting(string data)
    {
        try
        {
            IDictionary d = Read(Path.Combine(data, "launcher.json"));
            string v = d != null && d.Contains("lang") ? d["lang"] as string : null;
            return v == null ? "" : v.Trim();
        }
        catch (Exception) { return ""; }
    }

    public static void Save(string data, string code)
    {
        try
        {
            string path = Path.Combine(data, "launcher.json");
            IDictionary d = Read(path) ?? new Dictionary<string, object>();
            d["lang"] = code;
            Directory.CreateDirectory(data);
            File.WriteAllText(path, new JavaScriptSerializer().Serialize(d), new UTF8Encoding(false));
        }
        catch (Exception) { }
    }

    static IDictionary Read(string path)
    {
        try
        {
            if (!File.Exists(path)) return null;
            var json = new JavaScriptSerializer { MaxJsonLength = 64 << 20 };
            return json.DeserializeObject(File.ReadAllText(path, Encoding.UTF8)) as IDictionary;
        }
        catch (Exception) { return null; }
    }

    // one section of a catalog ("strings" or "text"): its text entries
    static Dictionary<string, string> Section(IDictionary cat, string name)
    {
        var d = new Dictionary<string, string>();
        IDictionary part = cat != null && cat.Contains(name) ? cat[name] as IDictionary : null;
        if (part == null) return d;
        foreach (DictionaryEntry kv in part)
            if (kv.Key is string && kv.Value is string && ((string)kv.Value).Length > 0) d[(string)kv.Key] = (string)kv.Value;
        return d;
    }

    // the code of a language name: the same code, else the first file of that language ("zh" -> "zh-CN"), else English
    static string Pick(Dictionary<string, IDictionary> cats, string name)
    {
        if (string.IsNullOrEmpty(name)) return English;
        foreach (string code in cats.Keys)
            if (string.Equals(code, name, StringComparison.OrdinalIgnoreCase)) return code;
        string two = name.Split('-', '_')[0];
        var codes = new List<string>(cats.Keys);
        codes.Sort(StringComparer.OrdinalIgnoreCase);
        foreach (string code in codes)
            if (code.StartsWith(two + "-", StringComparison.OrdinalIgnoreCase)) return code;
        return English;
    }

    // the Windows display language: "zh-CN" on a Chinese Windows, "en-US" on an English one
    static string SystemLanguage()
    {
        try { return CultureInfo.GetCultureInfo(GetUserDefaultUILanguage()).Name; }
        catch (Exception) { return English; }
    }
}
