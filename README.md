# Multi-Camera Render for Modo

**Standalone desktop app:** open `dist/Multi-Camera Render.exe` to choose a saved scene, cameras, and frame range, then render through `modo_cl.exe` without opening Modo's main GUI. See [HEADLESS.md](HEADLESS.md) for setup, memory behavior, and compatibility. Version 1.7.0 includes the desktop app, native Modo kit, and optional completion/error email notifications for both.

Native Modo kit for rendering one frame range through a checklist of cameras. Uses Modo's own Forms system: native numeric fields, camera checkboxes, dividers, buttons, and a resizable palette that follows your Modo theme. No Qt stylesheet, external Python, or pip dependencies.

**Download:** [Latest release](https://github.com/samsamthecodeman/modo-multi-camera-renderer/releases/latest)

Version 1.7.0 includes the desktop app, the native Modo kit, and optional email notifications for completion and errors.

## Contents

- [Compatibility](#compatibility)
- [Install the native kit](#install-the-native-kit)
- [Render with the native kit](#render-with-the-native-kit)
- [Output structure](#output-structure)
- [Email notifications](#email-notifications)
- [Stop a render](#stop-a-render)
- [Limitations](#limitations)
- [Verification](#verification)
- [Source](#source)
- [Release notes](#release-notes)

## Compatibility

| Item | Status |
| ---- | ------ |
| Modo 17.1v1 on Windows | Tested |
| Modo 801 SP5 on Windows (64-bit) | Command-line rendering, native actions, palette opening and refresh tested |
| Other Modo versions and other operating systems | Not tested |
| Modo built-in renderer | Supported |
| Third-party render engines (for example Octane, V-Ray) | Not integrated and not tested |

Modo 801 support was added in version 1.6.0. A Python 2.7 compatibility layer uses its public lx SDK. Email and update checks run in the bundled modern helper application.

## Install the native kit

### Option A: Install the .lpk file (recommended)

1. Download `MultiCameraRender-1.5.2.lpk`.
2. Drag the file onto the Modo window.
3. Restart Modo when Modo asks you to.

The kit includes the helper app for email settings. The standalone EXE also works by itself.

### Option B: Install manually

1. Copy the `MultiCameraRender` folder into your Modo Kits folder. A typical folder is `%APPDATA%\Luxology\Kits`.
2. Make sure this file exists: `Kits\MultiCameraRender\index.cfg`.
3. Restart Modo.

## Render with the native kit

**Before you start:** Enable at least one Render Output in the Shader Tree.

1. Choose **Multi-Camera Render > Open Renderer...** in the top menu bar, beside Help. You can also run `smcr.open` in the command entry.
   A pinned native form opens.
   - You can bind this command to a key in the Input Editor.
   - A launcher is also in the general Render Properties form.
2. Set the frame range. Do one of these:
   - Enter **First Frame**, **Last Frame**, and **Frame Step**.
   - Click **Use Scene Render Range**.

   The range includes the last frame if the last frame falls on a step.
3. Select the cameras. Use the checkboxes, or use these buttons:
   - **Select All**
   - **Select None**
   - **Use Selected Camera Items**
4. Click **Refresh Cameras** if you add, delete, or rename a camera, or if you switch scenes.
5. Set **Output Folder**.
6. Click **Review Batch**. Check the camera names and the frame count.
7. Click **Render Cameras**.

### How the render works

- The kit renders the cameras one after the other.
- The kit uses the resolution, materials, lighting, and quality settings of the current scene.
- Enabled Render Outputs keep their image formats. An output with no format uses PNG.
- The kit renders with the Modo command `render.animation`.

### What the kit restores

After the batch, the kit restores these settings:

- Original camera
- Render range
- Frame step
- Output pattern
- Output paths
- Formats
- Timeline time

The kit restores them even if the render command fails.

The scene can stay marked as modified, because the kit changes settings temporarily. The kit does not save your scene.

## Output structure

Enter **Scene Name** under Output to name the render folder. It starts from the scene filename; editing it only changes render output naming, not your saved scene.

```
Output Folder/
  Product Demo/
    batch.json
    CAM 01 - Orbit/
      Final Color Output.0001.jpg
      Final Color Output.0002.jpg
    CAM 02 - Dolly/
      ...
```

- Repeated runs use `Product Demo_02`, `Product Demo_03`, and so on. Existing files are never overwritten.
- Camera folders and render-output filenames keep readable names without generated prefixes or hashes.
- Duplicate or case-insensitive matching camera/output names receive `_02`, `_03`, etc.
- Characters Windows cannot use in a name are replaced with underscores; reserved device names are prefixed with an underscore. Blank Scene Name uses `Scene`.
- Frame numbering and stereo-eye suffixes are retained.
- `batch.json` records the chosen name, completed cameras, stopped camera, and restoration errors.

## Email notifications

You can receive an email when a render completes or fails.

1. Open **Email Settings**.
   - Desktop app: Click **Email Settings**.
   - Native Modo kit: Click **Email Settings** or run `smcr.emailSettings`.
2. Enter the recipient address and your SMTP server credentials.
3. Enable the completion notice, the error notice, or both.
4. Save the settings.

Both interfaces use the same settings.

**Password storage:**

- You can select **Remember password for this Windows account**. Windows account encryption protects the saved password.
- The native Modo kit needs a remembered password for authenticated SMTP.
- The desktop app can keep the password in memory for the current session only.

For full details, see [Email notifications in HEADLESS.md](HEADLESS.md#email-notifications).

## Stop a render

The native kit renders in one process. It uses the progress and cancel interface of Modo. There is no separate background queue and no custom stop button.

- If Modo reports a cancel as an error, the rest of the batch stops. The kit restores your settings.
- Images that are already rendered stay on disk.
- A cancel in Modo can cause an error notice by email.

> **Not verified:** No one has manually tested cancellation in the GUI.

## Limitations

- The kit rejects animated or channel-linked controls for the render camera, the render range, and the outputs. This prevents changes to your animation and prevents a camera switch from overriding the batch.
- Camera transform animation is supported.
- The kit does not queue pass groups. It renders the current scene state for the selected cameras.

## Verification

**Test environment:** Modo 17.1v1 on Windows, with the actual built-in renderer.

**Test result:** Two cameras, frames 1 and 3 (step 2), color and alpha outputs. The test saved eight PNG files. The original render settings were restored. The camera checkbox selection was kept.

Other checks:

- Kit discovery and command registration passed in an isolated configuration.
- Six Python tests cover these cases: invalid input, negative-frame counting, cancellation propagation, restoration errors, duplicate names, and different directories for repeated batches.
- In version 1.1.1, a separate Modo 17.1 GUI process ran `smcr.open`, camera selection, and the corrected palette-opening commands.

Run the Python tests from this directory:

```
python test_core.py
```

**Known gaps:**

- Screenshot-based inspection is blocked. The Windows computer-use runtime fails to start (`CreateProcessWithLogonW failed: 32`).
- Other Modo releases and other operating systems are not tested.

## Source

| File | Purpose |
| ---- | ------- |
| `MultiCameraRender/scripts/lxserv/smcr_plugin.py` | Loads the native commands from `scripts/smcr_commands.py` |
| `MultiCameraRender/scripts/smcr_core.py` | Validation and batch execution |
| `MultiCameraRender/scripts/smcr_backend.py` | Shared Modo renderer adapter |
| `MultiCameraRender/scripts/smcr_email.py` | SMTP, message format, shared email settings, encrypted password storage |
| `MultiCameraRender/ui.cfg` | Palette definition |
| `standalone/` | Desktop app, process runner, and headless worker |

### Build

1. Run `python build_app.py`. This builds the desktop EXE and ZIP.
2. Run `python build_package.py`. This builds the kit LPK and ZIP. The kit includes the desktop EXE for its email-settings window.

Both build scripts exclude test renders and bytecode caches.

### Email tests

These tests do not send real email.

| Command | Purpose |
| ------- | ------- |
| `python test_email.py` | Tests email delivery with stub transports |
| `python verify_native_email.py` | Verifies the native completion and error hooks in Modo with a stub sender |

### Foundry documentation used

- [Forms and plug-ins](https://learn.foundry.com/modo/developers/latest/SDK/pages/ui/User%20Interface%20and%20Plug-Ins.html)
- [Form Command List](https://learn.foundry.com/modo/developers/latest/sdk/pages/examples/Form%20Command%20List%20example.html)
- [Render automation](https://learn.foundry.com/modo/developers/latest/SDK/pages/tutorials/Network%20Rendering.html)
- [Kit packaging](https://learn.foundry.com/modo/developers/latest/SDK/pages/general/general/Kits.html)

## Release notes

**1.1.1:** `smcr.open` opens a pinned native form. Before this fix, it opened an unavailable viewport. This caused an empty `(none)` window and error `8000001c`. The alternate palette definition now uses a correct single-viewport layout.

After you update the kit, restart Modo. Modo then reloads the Python commands.

**1.2.1:** Larger, high-contrast checkbox indicators throughout the desktop app and email settings. Selected boxes have an orange fill and a white checkmark; unchecked boxes have a dark fill and a visible gray outline.

**1.2.2:** SMTP errors now identify the failed stage and connection settings. A connection-only check tests SMTP/TLS without signing in or sending email. Authentication uses one mechanism per attempt so a later disconnect cannot hide the original login rejection.

**1.3.0:** Email Settings now has a Message Text page. Customize subjects and bodies independently for completion, error, and test emails, insert render placeholders, preview sample messages, and reset individual messages to defaults. The same templates apply to the standalone app and native Modo panel.

**1.5.2:** Adds a Multi-Camera Render menu after Help in Modo’s main menu bar, with Open Renderer, Email Settings, and Email Status. Install the updated kit and restart Modo to load it.


### Batch render settings

Both interfaces now have Render Settings: keep scene formats or choose PNG/JPG for all enabled outputs. Check Override Resolution to enter width and height in pixels at 100%. JPG is 8-bit without transparency. Native batch overrides are restored after success or failure; headless jobs never save the source scene.


### Optional update checks

Choose Check for Updates in the dedicated Updates section of the desktop app or native Modo panel. It is also a separate item in the Modo menu. Check Now queries the latest stable GitHub release in the background; Open Release Page opens its download page. Enable Check for updates when opening the renderer for automatic checks (off by default, shared by both interfaces). Modo checks once per session when opening the tool. Automatic checks only display a window when an update is available; offline checks do not interrupt rendering. Updates are downloaded and installed manually.


### Using Modo 801 SP5

Use the same 1.6.0 LPK or standalone app. In the desktop app, Browse to `C:\Program Files\Luxology\modo\801_SP5\modo_cl.exe`, then load an 801-compatible saved scene. Keep your original scene files; the tool does not convert scenes saved by newer Modo versions.

For the native tool, install the LPK in 801 and restart it, then choose Multi-Camera Render > Open Renderer. The legacy command entry is `@smcr.legacy open`; `smcr.open` remains the modern-host command. Camera checkboxes are rebuilt when opening or refreshing the 801 palette. Format/resolution overrides, completion/error email templates and opt-in updates are available. Native email uses the encrypted remembered password and the bundled Windows helper, so install the complete kit.

Verified with 801 SP5: two cameras, stepped frame ranges, PNG/JPG output and resolution overrides, source scene unchanged, restoration after success and injected failure, kit discovery, script alias, native action controls and palette configuration import. Version 1.6.1 fixes palette opening with the 801-supported layout.createOrClose command. A disposable 801 GUI process successfully opened and refreshed the palette. The port does not change licensing settings. Other 801 service packs and 32-bit Modo are untested.
