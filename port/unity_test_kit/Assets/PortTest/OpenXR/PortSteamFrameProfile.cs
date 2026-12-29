// Port-added (port/REPAIRS.md #355): the OpenXR interaction profile of the Steam Frame's controllers, which the Unity
// OpenXR package (1.16.1) does not ship. See PortControllerProfile.cs. Without it SteamVR presents them as Touch with
// their own grip pose, and held items point 17.8 degrees low (#353 has the correction for this profile).
// Component paths: as SteamVR 2.19.7 accepts them from other games.
// The four face buttons: the bottom one is the Quest's A / X, the other three are B / Y. The bumper is a second trigger.
// This is how SteamVR maps them for a Touch game, so the buttons stay as they were.
using UnityEngine.XR.OpenXR;
using UnityEngine.XR.OpenXR.Features;
#if UNITY_EDITOR
using UnityEditor;
#endif

namespace PortTest.OpenXR
{
#if UNITY_EDITOR
    [UnityEditor.XR.OpenXR.Features.OpenXRFeature(UiName = "Port: Steam Frame Controller Profile",
        BuildTargetGroups = new[] { BuildTargetGroup.Standalone },
        Company = "PortTest", Desc = "/interaction_profiles/valve/frame_controller_valve for the PC port",
        OpenxrExtensionStrings = "XR_VALVE_frame_controller_interaction", Version = "0.0.1",
        Category = UnityEditor.XR.OpenXR.Features.FeatureCategory.Interaction, FeatureId = featureId)]
#endif
    public class PortSteamFrameProfile : PortControllerProfile
    {
        public const string featureId = "com.porttest.openxr.feature.input.steamframe";
        protected override string ProfilePath => "/interaction_profiles/valve/frame_controller_valve";
        protected override string ExtensionName => "XR_VALVE_frame_controller_interaction";
        protected override string DeviceName => "Steam Frame Controller OpenXR (port)";
        protected override string Manufacturer => "Valve";
        protected override string MapName => "portsteamframe";
        protected override Binding[] Bindings => new[]
        {
            new Binding("primarybutton", ActionType.Binary, "PrimaryButton", "/input/dpad_down/click", Hand.Left),
            new Binding("primarybutton", ActionType.Binary, "PrimaryButton", "/input/a/click", Hand.Right),
            new Binding("primarytouched", ActionType.Binary, "PrimaryTouch", "/input/dpad_down/touch", Hand.Left),
            new Binding("primarytouched", ActionType.Binary, "PrimaryTouch", "/input/a/touch", Hand.Right),
            new Binding("secondarybutton", ActionType.Binary, "SecondaryButton", "/input/dpad_up/click", Hand.Left),
            new Binding("secondarybutton", ActionType.Binary, "SecondaryButton", "/input/dpad_left/click", Hand.Left),
            new Binding("secondarybutton", ActionType.Binary, "SecondaryButton", "/input/dpad_right/click", Hand.Left),
            new Binding("secondarybutton", ActionType.Binary, "SecondaryButton", "/input/b/click", Hand.Right),
            new Binding("secondarybutton", ActionType.Binary, "SecondaryButton", "/input/x/click", Hand.Right),
            new Binding("secondarybutton", ActionType.Binary, "SecondaryButton", "/input/y/click", Hand.Right),
            new Binding("secondarytouched", ActionType.Binary, "SecondaryTouch", "/input/dpad_up/touch", Hand.Left),
            new Binding("secondarytouched", ActionType.Binary, "SecondaryTouch", "/input/dpad_left/touch", Hand.Left),
            new Binding("secondarytouched", ActionType.Binary, "SecondaryTouch", "/input/dpad_right/touch", Hand.Left),
            new Binding("secondarytouched", ActionType.Binary, "SecondaryTouch", "/input/b/touch", Hand.Right),
            new Binding("secondarytouched", ActionType.Binary, "SecondaryTouch", "/input/x/touch", Hand.Right),
            new Binding("secondarytouched", ActionType.Binary, "SecondaryTouch", "/input/y/touch", Hand.Right),
            new Binding("menu", ActionType.Binary, "MenuButton", "/input/view/click", Hand.Left),
            new Binding("trigger", ActionType.Axis1D, "Trigger", "/input/trigger/value"),
            new Binding("trigger", ActionType.Axis1D, "Trigger", "/input/bumper/click"),
            new Binding("triggerpressed", ActionType.Binary, "TriggerButton", "/input/trigger/click"),
            new Binding("triggerpressed", ActionType.Binary, "TriggerButton", "/input/bumper/click"),
            new Binding("triggertouched", ActionType.Binary, "TriggerTouch", "/input/trigger/touch"),
            new Binding("grip", ActionType.Axis1D, "Grip", "/input/squeeze/value"),
            new Binding("grippressed", ActionType.Binary, "GripButton", "/input/squeeze/click"),
            new Binding("thumbstick", ActionType.Axis2D, "Primary2DAxis", "/input/thumbstick"),
            new Binding("thumbstickclicked", ActionType.Binary, "Primary2DAxisClick", "/input/thumbstick/click"),
            new Binding("thumbsticktouched", ActionType.Binary, "Primary2DAxisTouch", "/input/thumbstick/touch"),
            new Binding("devicepose", ActionType.Pose, "Device", "/input/grip/pose"),
            new Binding("pointer", ActionType.Pose, "Pointer", "/input/aim/pose"),
            new Binding("haptic", ActionType.Vibrate, "Haptic", "/output/haptic"),
        };
    }
}
