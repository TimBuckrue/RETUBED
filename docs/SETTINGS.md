# RETUBED settings

RETUBED's settings are on the wrist menu. Open the wrist menu and press **RETUBED**, the tab left of **Kit**. Every setting that touches the picture in the headset starts at the Quest game's own value.

Back to the [front page](../README.md).

<!-- gameplay: clips for the web page (left out of the copy inside the zip) -->
<p align="center">
  <img src="media/wrist-list.webp" alt="The wrist menu's RETUBED tab with its list: Graphics, Spectator, Spectator Effects, and Desktop" width="800">
</p>
<!-- /gameplay -->

- **The list.** Press a section to open it. **Back** returns to the list.
- **Pages.** A section shows three rows at a time. **Previous** and **Next** turn the page.
- **Mods.** Mods can add their own entries below RETUBED's sections.
- **The VendO.** The same settings are still in the VendO's ConfiguR menu for now, as the last pages in its list. Both menus change the same settings.

## Graphics

Picture quality in the headset. Every default is marked "Quest", and **Reset to Quest Defaults** on the last page puts them all back.

<!-- gameplay: clips for the web page (left out of the copy inside the zip) -->
<p align="center">
  <img src="media/wrist-graphics.webp" alt="The Graphics section of the wrist menu with its default values" width="800">
</p>
<!-- /gameplay -->

| Setting | Default | What it does |
|---|---|---|
| LOD Distance | Quest 1x | How far away objects keep their detailed models, up to 8x. |
| Render Scale | Quest 1.0x | Multiplier for the render resolution. |
| Anti-Aliasing | Quest 2x | Off, 2x, 4x, or 8x MSAA. |
| Anisotropic Filtering | Quest | Forced On fixes blurry textures at sharp angles. |
| Texture Quality | Full Res | Half, Quarter, or Eighth Res uses smaller textures and less graphics memory. |
| Foveated Rendering | Off | Lowers the resolution toward the edges of the view. |
| Foveation Follows Eyes | On | With an eye-tracking headset, the sharp area follows where you look. |

## Spectator

A separate camera for recording and streaming. It is off by default as it can reduce performance on lower end hardware. While it is off, this section shows only **Spectator Camera**.

<!-- gameplay: clips for the web page (left out of the copy inside the zip) -->
<p align="center">
  <img src="media/wrist-spectator.webp" alt="The Spectator section of the wrist menu with the camera on" width="800">
</p>
<!-- /gameplay -->

| Setting | Default | What it does |
|---|---|---|
| Spectator Camera | Off | Turns the spectator camera on. |
| Smoothness | 30 | How much the camera smooths out head movement. |
| FOV | 75 | The camera's field of view. |
| Eye | Right Eye | Where the camera sits: left eye, centered, or right eye. |
| Lens | Barrel | A straight (rectilinear) lens or a barrel lens, like an action camera. |
| Barrel Strength | 5 | How strong the barrel lens is. Shown with the Barrel lens. |
| Frame Cap | 60 FPS | The most frames per second the camera draws. Lower will improve in-headset performance. |
| Spectator Preview | Off | A live preview panel of the camera beside the menu (not visible to the spectator camera). It closes when you leave the section. |

## Spectator Effects

Effects for the spectator camera. **None of them are visible in the headset, only to the spectator camera.** They need the spectator camera on.

<!-- gameplay: clips for the web page (left out of the copy inside the zip) -->
<p align="center">
  <img src="media/wrist-effects.webp" alt="The Spectator Effects section of the wrist menu with the camera on and default values" width="800">
</p>
<!-- /gameplay -->

| Setting | Default | What it does |
|---|---|---|
| Motion Blur | Off | Off, Low, or High. |
| Bloom | Off | Subtle glow around bright lights. |
| Chromatic Aberration | Off | Color fringes toward the edges of the picture. |
| Film Grain | Off | A light film noise over the picture. |
| Depth of Field | Off | Blurs what is out of focus. |
| Camera Shake | Off | Adds shake to the camera on nearby gunfire or explosion events. |
| Screen Effects | On | The game's own overlays in the spectator picture, such as the yellow mustard when you get shot. |

## Desktop

The desktop window.

<!-- gameplay: clips for the web page (left out of the copy inside the zip) -->
<p align="center">
  <img src="media/wrist-desktop.webp" alt="The Desktop section of the wrist menu with its default values" width="800">
</p>
<!-- /gameplay -->

| Setting | Default | What it does |
|---|---|---|
| Mirror Eye | Right Eye | Which eye the desktop window shows. Not used while the spectator camera is on. |
| Window Mode | Borderless | Full Screen, Borderless, or Window. |
| Resolution | Display dependent | The size of the screen mode. Full Screen only. |
| Refresh Rate | Display dependent | The refresh rate of the screen mode. Full Screen only. |
| VSync | On | Ties the desktop window to the monitor's refresh rate and prevents screen tearing. |

## PSVR2

This section appears only when a PlayStation VR2 headset with the PSVR2 Toolkit driver is set up. It is experimental. See [PSVR2 extras](CONTROLLERS.md#playstation-vr2-extras-experimental).

| Setting | Default | What it does |
|---|---|---|
| Adaptive Triggers | On | The triggers follow the held firearm's trigger. |
| Trigger Strength | 75 | How strong the triggers push back. Shown with Adaptive Triggers on. |
| Headset Vibration | On | A pulse in the headset for each shot and when you are hurt. |
| Vibration Strength | 75 | How long the pulses are. Shown with Headset Vibration on. |

## With TubeKit 1.2 or 1.3

TubeKit 1.2 and 1.3 draw their own tab on the wrist menu for mods. RETUBED then adds no tab of its own, so there is only one, and RETUBED's settings are in the VendO's ConfiguR menu.
