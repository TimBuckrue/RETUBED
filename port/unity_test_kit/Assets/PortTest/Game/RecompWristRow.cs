using System;
using System.Reflection;
using Footlong;
using Footlong.SharedUI;
using Retubed;
using TMPro;
using UnityEngine;
using Math = System.Math;

namespace PortTest
{
    // PORT - NOT recovered code: one row of RETUBED's wrist page, built from the wrist's own fields (ported from TubeKit's
    // TubeKitWristRow): the game's few-option field for a toggle or a choice, its free slider in whole steps for a step row
    // (the read-out is the step's text, written here), its label for a label row, and a copy of one of the game's wrist
    // buttons for a button row. The fields take their data through RecompWristLink, our own IMenuLinkableObject: the field
    // calls OnDataUpdated when the player moves it, and the link calls the row's set delegate. The link never touches the
    // game's linked item, so the LinkedObject page keeps working.
    //
    // The row holds no value of its own: every refresh asks the row's delegates (options, get, shown, enabled) again, with
    // Refreshing up, so a refresh is never taken for the player's change. A row whose options changed (a list that is
    // rebuilt, Resolution's sizes, Refresh Rate's rates) gets new data for its field.
    //
    // Game members used (v200609): IMenuLinkableObject (ObjectLabel, DataCount, OnBeforeReadData, GetData, OnDataUpdated)
    // and its FloatData and IntArrayData, LinkedObjectMenuField_FloatInt and _FloatIntArray (SetData, private _label,
    // _valueLabel and _slider), LinkedObjectMenu_FreeSlider (SetValue, Index), LinkedObjectMenu_FixedSlider (SetIndex,
    // Index), SharedUI.ReactiveButton (OnClick, OnPointerClick).
    public sealed class RecompWristLink : IMenuLinkableObject
    {
        public RecompWristRow Owner;
        public IMenuLinkableObject.Data Data;

        public string ObjectLabel => Owner != null && Owner.Row != null && Owner.Row.Page != null ? Owner.Row.Page.Title : "";

        public int DataCount => 1;

        public void OnBeforeReadData() { }

        public IMenuLinkableObject.Data GetData(int index) => Data;

        public void OnDataUpdated(int index)
        {
            if (Owner != null) Owner.FromField();
        }
    }

    public sealed class RecompWristRow : MonoBehaviour
    {
        static FieldInfo floatIntLabel, floatIntValue, floatIntSlider, arrayLabel, arrayValue, arraySlider;

        /// <summary>up while the host itself sets a field: the field's change is not the player's</summary>
        public static bool Refreshing;

        public WristMenu.Row Row;
        public RecompWrist.Screen Screen;
        public RecompWrist.View View;
        public Component Field;          // the game's field component, the button's ReactiveButton, or the label's text
        public TMP_Text LabelText;       // a field's label
        public TMP_Text ValueText;       // a field's value read-out
        public TMP_Text Text;            // a button's or a label's text
        public RecompWristLink Link;
        public bool ShownNow = true;
        public bool Toggle => Row != null && Row.Kind == WristRowKind.Toggle;
        public bool Options => Row != null && (Row.Kind == WristRowKind.Toggle || Row.Kind == WristRowKind.Choice);
        public bool Steps => Row != null && Row.Kind == WristRowKind.Steps;

        string[] options = new string[0];
        bool bound, enabledNow = true;
        int lastIndex = int.MinValue;
        string want;

        public string[] CurrentOptions => options;

        public bool EnabledNow => enabledNow;

        /// <summary>the reflection the rows need: null when it is all there, else what is missing</summary>
        public static string Probe()
        {
            const BindingFlags f = BindingFlags.NonPublic | BindingFlags.Instance;
            floatIntLabel = typeof(LinkedObjectMenuField_FloatInt).GetField("_label", f);
            floatIntValue = typeof(LinkedObjectMenuField_FloatInt).GetField("_valueLabel", f);
            floatIntSlider = typeof(LinkedObjectMenuField_FloatInt).GetField("_slider", f);
            arrayLabel = typeof(LinkedObjectMenuField_FloatIntArray).GetField("_label", f);
            arrayValue = typeof(LinkedObjectMenuField_FloatIntArray).GetField("_valueLabel", f);
            arraySlider = typeof(LinkedObjectMenuField_FloatIntArray).GetField("_slider", f);
            if (floatIntLabel == null) return "LinkedObjectMenuField_FloatInt._label is missing";
            if (floatIntValue == null) return "LinkedObjectMenuField_FloatInt._valueLabel is missing";
            if (floatIntSlider == null) return "LinkedObjectMenuField_FloatInt._slider is missing";
            if (arrayLabel == null) return "LinkedObjectMenuField_FloatIntArray._label is missing";
            if (arrayValue == null) return "LinkedObjectMenuField_FloatIntArray._valueLabel is missing";
            if (arraySlider == null) return "LinkedObjectMenuField_FloatIntArray._slider is missing";
            return null;
        }

        /// <summary>the row's object on a page: a copy of the field, button, or label it is drawn as</summary>
        public static RecompWristRow Build(RecompWrist.Screen s, RecompWrist.View v, WristMenu.Row row)
        {
            GameObject go;
            RecompWristRow w;
            var parent = v.Root.transform;
            switch (row.Kind)
            {
                case WristRowKind.Toggle:
                case WristRowKind.Choice:
                case WristRowKind.Steps:
                {
                    bool opts = row.Kind != WristRowKind.Steps;
                    var prefab = opts ? s.ArrayPrefab : s.FloatIntPrefab;
                    if (prefab == null) throw new InvalidOperationException("the wrist menu has no field to copy");
                    go = Instantiate(prefab, parent, false);
                    w = go.AddComponent<RecompWristRow>();
                    if (opts)
                    {
                        w.Field = go.GetComponent<LinkedObjectMenuField_FloatIntArray>();
                        w.LabelText = arrayLabel.GetValue(w.Field) as TMP_Text;
                        w.ValueText = arrayValue.GetValue(w.Field) as TMP_Text;
                    }
                    else
                    {
                        w.Field = go.GetComponent<LinkedObjectMenuField_FloatInt>();
                        w.LabelText = floatIntLabel.GetValue(w.Field) as TMP_Text;
                        w.ValueText = floatIntValue.GetValue(w.Field) as TMP_Text;
                    }
                    if (w.Field == null) throw new InvalidOperationException("the wrist menu's field has no field component");
                    w.Link = new RecompWristLink { Owner = w };
                    break;
                }
                case WristRowKind.Button:
                {
                    RecompWristRow holder = null;
                    var b = RecompWrist.CopyButton(s, parent, "RETUBED_Row", row.Label, () => { if (holder != null) holder.Pressed(); });
                    go = b.gameObject;
                    w = holder = go.AddComponent<RecompWristRow>();
                    w.Field = b;
                    w.Text = go.GetComponentInChildren<TMP_Text>(true);
                    break;
                }
                default:
                {
                    if (s.LabelPrefab == null) throw new InvalidOperationException("the wrist menu has no label to copy");
                    go = Instantiate(s.LabelPrefab, parent, false);
                    w = go.AddComponent<RecompWristRow>();
                    w.Text = go.GetComponentInChildren<TMP_Text>(true);
                    w.Field = w.Text;
                    if (w.Text != null) w.Text.text = row.Label;
                    break;
                }
            }
            go.name = RecompWrist.RowPrefix + row.Label;
            w.Row = row;
            w.Screen = s;
            w.View = v;
            go.SetActive(false);
            return w;
        }

        void OnEnable()
        {
            try { Bind(); Refresh(); }
            catch (Exception e) { WristMenu.Warn("row-bind:" + Row?.Page?.Key + ":" + Row?.Label, $"showing the wrist row \"{Row?.Label}\"", e); }
        }

        static bool Same(string[] a, string[] b)
        {
            if (ReferenceEquals(a, b)) return true;
            if (a == null || b == null || a.Length != b.Length) return false;
            for (int i = 0; i < a.Length; i++) if (!string.Equals(a[i], b[i], StringComparison.Ordinal)) return false;
            return true;
        }

        int Count => Math.Max(1, options.Length);

        static int Clamp(int i, int n) => i < 0 ? 0 : i >= n ? Math.Max(0, n - 1) : i;

        /// <summary>gives the field its data: the first time it shows, and again when its options changed</summary>
        void Bind()
        {
            if (Row == null) return;   // AddComponent on an active object: Build sets the row right after
            if (!Options && !Steps) { bound = true; return; }
            var fresh = Row.Options();
            if (bound && (fresh == null || Same(fresh, options))) return;
            if (fresh != null) options = fresh;
            if (options.Length == 0) options = new[] { "" };
            int index = Clamp(Row.Get(), Count);
            bool was = Refreshing;
            Refreshing = true;
            try
            {
                if (Options)
                {
                    var data = new IMenuLinkableObject.IntArrayData { Name = Row.Label };
                    data.Values = new int[options.Length];
                    for (int i = 0; i < options.Length; i++) data.Values[i] = i;
                    data.ValueLabels = options;
                    data.Index = index;
                    Link.Data = data;
                    ((LinkedObjectMenuField_FloatIntArray)Field).SetData(Link, 0, data);
                }
                else
                {
                    // whole steps: a value of 1 a step, so the field's value is the index into the options
                    var data = new IMenuLinkableObject.FloatData { Name = Row.Label, Increment = 1f, FormatString = "F0", LimitRange = true,
                                                                   Range = new Vector2(0f, Math.Max(0, options.Length - 1)) };
                    data.Value = index;
                    Link.Data = data;
                    ((LinkedObjectMenuField_FloatInt)Field).SetData(Link, 0, data);
                }
                bound = true;
                lastIndex = int.MinValue;
            }
            finally { Refreshing = was; }
        }

        /// <summary>the field moved: the player's change, unless the host itself set it</summary>
        public void FromField()
        {
            if (Refreshing || Row == null || !bound) return;
            int index = FieldIndex();
            if (!enabledNow || index != Clamp(index, Count))
            {
                Refresh();
                return;
            }
            if (index == Row.Get()) return;
            Row.Set(index);
            RecompWrist.AfterChange(Screen, View);
        }

        /// <summary>the index the field holds now</summary>
        public int FieldIndex()
        {
            switch (Link?.Data)
            {
                case IMenuLinkableObject.IntArrayData a: return a.Index;
                case IMenuLinkableObject.FloatData f: return Mathf.RoundToInt(f.Value);
            }
            return Row != null ? Row.Get() : 0;
        }

        /// <summary>a button row was pressed</summary>
        public void Pressed()
        {
            if (Refreshing || Row == null || !enabledNow) return;
            Row.Press();
            RecompWrist.AfterChange(Screen, View);
        }

        /// <summary>shows the row's value, options, and state again from its delegates</summary>
        public void Refresh()
        {
            if (Row == null) return;
            bool was = Refreshing;
            Refreshing = true;
            try
            {
                Bind();
                enabledNow = Row.IsEnabled();
                if (Options || Steps)
                {
                    int i = Clamp(Row.Get(), Count);
                    switch (Link?.Data)
                    {
                        case IMenuLinkableObject.IntArrayData a:
                        {
                            a.Index = i;
                            var slider = arraySlider.GetValue(Field) as LinkedObjectMenu_FixedSlider;
                            if (slider != null && slider.Index != i) slider.SetIndex(i, true);
                            break;
                        }
                        case IMenuLinkableObject.FloatData f:
                        {
                            f.Value = i;
                            var slider = floatIntSlider.GetValue(Field) as LinkedObjectMenu_FreeSlider;
                            if (slider != null && Mathf.RoundToInt(slider.Index) != i) slider.SetValue(i);
                            break;
                        }
                    }
                    lastIndex = int.MinValue;
                }
                RecompWrist.Dim(this, enabledNow);
                if (Row.Kind == WristRowKind.Button && Text != null)
                {
                    string why = enabledNow ? null : Row.Reason;
                    Text.text = !string.IsNullOrEmpty(why) ? Row.Label + "\n<size=70%>" + why + "</size>" : Row.Label;
                }
                LateUpdate();
            }
            finally { Refreshing = was; }
        }

        /// <summary>the text to show as the value: the reason of a dimmed row that has one, else the option's text</summary>
        string Wanted()
        {
            if (!enabledNow)
            {
                string why = Row.Reason;
                if (!string.IsNullOrEmpty(why)) return why;
            }
            switch (Link?.Data)
            {
                case IMenuLinkableObject.IntArrayData a: return options[Clamp(a.Index, options.Length)];
                case IMenuLinkableObject.FloatData f: return options[Clamp(Mathf.RoundToInt(f.Value), options.Length)];
            }
            return null;
        }

        // the read-out: the field writes its own after each change (a number for a step row), so it is put right after
        // every frame's updates
        void LateUpdate()
        {
            if (Row == null || ValueText == null || !bound || (!Options && !Steps)) return;
            int i = FieldIndex();
            if (i != lastIndex || want == null || !enabledNow)
            {
                lastIndex = i;
                want = Wanted();
            }
            if (want != null && !string.Equals(ValueText.text, want, StringComparison.Ordinal)) ValueText.text = want;
        }

        /// <summary>what the row shows now, as the player reads it: the value, a dimmed row's reason, a button's or label's text</summary>
        public string Shown()
        {
            if (Options || Steps) return ValueText != null ? ValueText.text : null;
            return Text != null ? Text.text : null;
        }

        /// <summary>sets the field to an index as the player's drag or press does: its own change event calls the row's set (probes)</summary>
        public string SetIndex(int index)
        {
            Bind();
            switch (Row.Kind)
            {
                case WristRowKind.Toggle:
                case WristRowKind.Choice:
                {
                    var slider = arraySlider.GetValue(Field) as LinkedObjectMenu_FixedSlider;
                    if (slider == null) return "the field has no slider";
                    slider.SetIndex(index, false);
                    return null;
                }
                case WristRowKind.Steps:
                {
                    var slider = floatIntSlider.GetValue(Field) as LinkedObjectMenu_FreeSlider;
                    if (slider == null) return "the field has no slider";
                    slider.SetValue(index, true);
                    return null;
                }
                case WristRowKind.Button:
                {
                    var b = Field as ReactiveButton;
                    if (b == null) return "the button has no ReactiveButton";
                    b.OnPointerClick(new UnityEngine.EventSystems.PointerEventData(UnityEngine.EventSystems.EventSystem.current));
                    return null;
                }
            }
            return "a label takes no value";
        }

        public bool Bound => bound;
    }
}
