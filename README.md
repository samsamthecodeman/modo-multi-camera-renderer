# Multi-Camera Render for Modo

[Download the Windows app](https://github.com/samsamthecodeman/modo-multi-camera-renderer/releases/latest)

**Standalone desktop app:** open `dist/Multi-Camera Render.exe` to choose a saved scene, cameras, and frame range, then render through `modo_cl.exe` without opening Modo's main GUI. See [HEADLESS.md](HEADLESS.md) for setup, memory behavior, and compatibility. Version 1.2.0 includes the desktop app, native Modo kit, and optional completion/error email notifications for both.

**Email notifications:** open **Email Settings** in either interface, enter the recipient and your SMTP server credentials, enable completion/error notices, and save. Both interfaces share the configuration. Passwords can be remembered using Windows account encryption. Native Modo requires remembered credentials for authenticated SMTP; the desktop app can keep a password in memory for its current session. Details are in [HEADLESS.md](HEADLESS.md#email-notifications).

**Compatibility:** Modo 17.1v1 on Windows is tested. Modo 801 is **not supported**: it embeds Python 2.7 and lacks modules/APIs required by this implementation. Other releases are unverified. The Windows EXE bundles its own modern Python, but its worker still runs inside Modo's interpreter; using the EXE does not make 801 compatible.

**1.1.1 fix:** `smcr.open` now opens a pinned native form instead of the unavailable viewport that caused an empty `(none)` window and error `8000001c`. The alternate palette definition also uses a proper single-viewport layout. Restart Modo after updating the kit so it reloads the Python commands.

Native Modo kit for rendering one frame range through a checklist of cameras. Uses Modo's own Forms system: native numeric fields, camera checkboxes, dividers, buttons, and a resizable palette that follows your Modo theme. No Qt stylesheet, external Python, or pip dependencies.

## Install

Drag `MultiCameraRender-1.2.0.lpk` onto Modo and restart when prompted. The kit includes the email-settings helper app. The standalone EXE also works independently.

For manual installation, copy the **MultiCameraRender** folder into your Modo Kits folder and restart. On this Windows installation, a kit search folder is `%APPDATA%\Luxology\Kits`. The resulting file must be `Kits\MultiCameraRender\index.cfg`.

## Open and render

1. In Modo's command entry, execute `smcr.open`. This opens a pinned native form. You can bind this command to a key in the Input Editor. A launcher is also included in the general Render Properties form.
2. Enter **First Frame**, **Last Frame**, and **Frame Step**, or click **Use Scene Render Range**. The range includes both endpoints when the last frame falls on a step.
3. Check the cameras you want. **Select All**, **Select None**, and **Use Selected Camera Items** provide shortcuts. Click **Refresh Cameras** after adding, deleting, or renaming cameras or switching scenes.
4. Choose an **Output Folder**. At least one Render Output must be enabled in the Shader Tree.
5. Click **Review Batch** to see the camera names and frame count, then **Render Cameras** to start.

The built-in renderer runs each camera sequentially with the current scene's resolution, materials, lighting, and quality settings. Enabled Render Outputs retain their existing image formats; outputs with no format set use PNG. This kit renders through Modo's `render.animation` command; third-party render engines such as Octane and V-Ray have not been integrated or tested.

Each run creates a unique directory:

```text
Output Folder/
  batch_YYYYMMDD_HHMMSS_uniqueID/
    batch.json
    c_Camera_A_uniqueID/
      c_Final_Color_Output_uniqueID.0001.png
      c_Final_Color_Output_uniqueID.0002.png
    c_Camera_B_uniqueID/
      ...
```

The IDs prevent collisions between duplicate camera or output names. Frame numbering is enforced during the batch, including separate stereo-eye names. The original camera, render range, frame step, output pattern, output paths, formats, and timeline time are restored afterward, including when the render command raises an error. The scene may remain marked as modified because settings were temporarily edited; the plug-in does not save your scene.

## Stopping and limitations

Rendering is synchronous and uses Modo's own progress/cancel UI. If Modo reports cancellation as an error, the rest of the batch stops and settings are restored. Cancellation behavior in the GUI has not been manually verified; there is no separate background queue or custom stop button. Already rendered files stay on disk. `batch.json` records completed cameras, a stopped camera, and any restoration errors.

Animated or channel-linked render-camera/range/output controls are rejected to avoid altering their animation or allowing a camera switch to override the batch. Camera transform animation is supported. Pass groups are not queued; this renders the current scene state for the chosen cameras.

## Verification

Verified in **Modo 17.1v1, Windows**, using the actual built-in renderer: two cameras, frames 1 and 3 with step 2, color and alpha outputs, eight PNGs saved, original render settings restored, camera checkbox selection retained. Kit discovery and command registration were also verified from an isolated configuration.

Six Python tests cover invalid input, negative-frame counting, cancellation propagation, restoration errors, duplicate names, and distinct repeat-batch directories. Run `python test_core.py` from this directory.

In 1.1.1, the actual `smcr.open`, camera-selection, and corrected palette-opening commands were executed successfully in a separate Modo 17.1 GUI process. Screenshot-based inspection remains blocked by the Windows computer-use runtime failing to start (`CreateProcessWithLogonW failed: 32`). Modo 801 is unsupported; other Modo releases and operating systems are untested.

## Source

`MultiCameraRender/scripts/lxserv/smcr_plugin.py` loads the native commands from `scripts/smcr_commands.py`. `scripts/smcr_core.py` contains validation and batch execution, and `scripts/smcr_backend.py` supplies the shared Modo renderer adapter. `ui.cfg` defines the palette. `standalone` contains the desktop app, process runner, and headless worker. Build the desktop EXE/ZIP with `build_app.py`, then create the kit LPK/ZIP with `build_package.py`; the kit includes the desktop EXE for its email-settings window. Both exclude test renders and bytecode caches.

`scripts/smcr_email.py` handles SMTP, message formatting, shared email settings, and encrypted password storage. `python test_email.py` tests email delivery with stub transports; `python verify_native_email.py` verifies native completion/error hooks in Modo with a stub sender. These tests do not send real email.

The implementation follows Foundry's [Forms and plug-ins](https://learn.foundry.com/modo/developers/latest/SDK/pages/ui/User%20Interface%20and%20Plug-Ins.html), [Form Command List](https://learn.foundry.com/modo/developers/latest/sdk/pages/examples/Form%20Command%20List%20example.html), [render automation](https://learn.foundry.com/modo/developers/latest/SDK/pages/tutorials/Network%20Rendering.html), and [kit packaging](https://learn.foundry.com/modo/developers/latest/SDK/pages/general/general/Kits.html) documentation.
