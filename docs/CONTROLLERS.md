# Controllers

RETUBED has built-in profiles for the controllers below. Hand position and angle were checked against the controllers' 3D models. Only Touch was tested in hand.

Back to the [front page](../README.md).

| Controllers | Status |
|---|---|
| Meta Quest Touch (Quest 2, Rift S, Quest 3 Touch Plus, Touch Pro) | As on Quest. |
| Valve Index | Supported with finger tracking. |
| HTC Vive wands | Supported. Trackpad: press down = A, up = B, center = stick click. Touch and hold = stick. |
| Windows Mixed Reality, HP Reverb G2 | Supported. WMR trackpad halves = A / B. |
| HTC Vive Cosmos / Focus 3, PICO 4 / Neo 3 | Supported when the runtime offers their profile. Otherwise they work as Touch. |
| Steam Frame (via SteamVR) | Supported with finger tracking. The D-pad works as X (down) and Y, X / Y as B, and the bumpers as triggers. |
| PICO 4 Ultra (via SteamVR) | Works as Touch. Hand angle may need the offset option. |
| PlayStation VR2 Sense (via Sony's PC adapter and SteamVR) | Work as Touch. Adaptive triggers and headset vibration with the PSVR2 Toolkit (experimental). |
| Basic "simple controller" profile | Not playable (no grab or stick). |

## Valve Index

- **Fingers.** The fingers of your empty hand follow your own fingers one by one. This also works on Steam Frame.
- **Powerups.** Squeeze hard to pop the powerup you're holding.

## PlayStation VR2 extras (experimental)

Sony's PC software supports neither of these features. The game can use them through the third-party **PSVR2 Toolkit** driver, which you install yourself. Nothing of it comes with RETUBED.

- **Adaptive triggers** follow each firearm's own break and reset points. The trigger is rigid with the safety on, heavy and long on a double-action pull, and buzzes at the rate of fire of an automatic.
- **Headset vibration** gives a pulse with each of your shots and a longer one when you are hurt. It needs a headset modified as the toolkit describes.
- A section *PSVR2* appears on the wrist menu's RETUBED tab when everything is set up correctly. The VendO's ConfiguR menu still has it as *RETUBED PSVR2 (Experimental)* for now.

Setup and what to send if it does not work: [Troubleshooting](TROUBLESHOOTING.md#playstation-vr2-adaptive-triggers-and-headset-vibration-experimental).

## Hands at a wrong angle

For controllers that SteamVR reports as Touch although they are not (PICO 4 Ultra), add an offset after `--`:

```
RETUBED.exe -- -pcvr-controller-offset oculus=-15,0,0,0,0,0
```

## Untested hardware

The Index, PSVR2, and eye-tracking features were written without testing on actual hardware. If you have any of these, I would really appreciate a report.
