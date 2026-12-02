# Multi-Camera Render desktop app

Open **Multi-Camera Render.exe** from the `dist` folder. The portable ZIP also contains the executable; extract it before opening. No separate Python installation or Modo GUI plug-in installation is needed. Modo itself must be installed and licensed.

1. The app detects `modo_cl.exe`. If it does not, use **Modo > Browse** to choose the command-line renderer inside your Modo installation. For Modo 17.1 this is normally `C:\Program Files\Modo17.1v1\modo\modo_cl.exe`.
2. Click **Scene > Browse** and choose a saved `.lxo` file. The app briefly starts Modo in headless mode, reads the cameras and scene render range, then exits that process. You can also type a path and click **Load / Refresh Scene**.
3. Check the cameras to render, enter **First**, **Last**, and **Step**, and choose an output folder.
4. Click **Render Cameras**. Progress shows the camera, frame number, and completed camera frames. **Open Output** opens the batch directory. **View Log** opens the Modo worker log.
5. **Stop** terminates only the worker launched by this app. Completed images stay on disk; the active frame may be incomplete. Closing the app also stops its active worker.

Every batch uses a fresh directory and camera/output names with unique IDs. Enabled scene render outputs keep their formats; blank formats default to PNG. Render quality and resolution come from the saved scene. Save scene changes in Modo before opening or refreshing that scene in this app.

## Email notifications

Click **Email Settings** in the desktop app, or use **Email Settings** / `smcr.emailSettings` in the native Modo panel. Both open the same small configuration window and share one configuration.

1. Enable **Email render notifications** and choose **Render completed**, **Render error**, or both.
2. Enter one recipient address, a From address, and the SMTP server, port, security mode, username, and password provided by your mail service. STARTTLS commonly uses 587; SSL/TLS commonly uses 465. The app supports SMTP username/password authentication, including provider-issued SMTP/app passwords; OAuth-only SMTP accounts require a compatible SMTP relay.
3. Optionally select **Remember password for this Windows account**. The saved password is encrypted using Windows DPAPI. Without this option, the standalone app retains the password only for its current session. Native Modo needs the encrypted remembered password for authenticated SMTP because its settings helper exits after saving.
4. **Send Test Email** sends a real test to the entered recipient. This is the only explicit test-send action; opening or saving settings does not send mail. Save the configuration when ready.

Completion and error notices contain the scene path, frame range, camera names, output folder, elapsed time, and any render error. Render images, logs, and traceback files are not attached. The desktop app reports camera-frame progress; native failure notices may have an unknown partial-frame count.

Delivery runs in a background thread after the render outcome is known, including before a render-error dialog blocks for user input. Mail-server failures are displayed separately and never change the render result. The desktop app shows delivery status beside **Email Settings**; the native panel offers **Email Status** / `smcr.emailStatus`. “Accepted by mail server” does not guarantee inbox delivery, so check spam filtering if needed. Automatic retries are omitted to avoid duplicate notifications after an ambiguous server response.

Desktop scene inspection and **Stop** do not send completion/error notices. If cancelling a native Modo render is reported by Modo as a render error, it can generate an error notice. Closing the desktop app stops the render; if an email is already sending, the app waits for that bounded SMTP operation to finish before exiting.

Shared settings are stored in `%LOCALAPPDATA%\MultiCameraRender\email.json`. Passwords are never written in plaintext to this file, job files, or notification logs. Encrypted passwords are tied to the Windows account that saved them. Delivery results are retained under `%LOCALAPPDATA%\MultiCameraRender\notifications`; they contain status and sanitized errors, not credentials. Notifications are disabled by default.

## Memory and processes

The app launches **modo_cl.exe**, not **modo.exe**. It never opens Modo's main interface or Render Display. No Modo process is retained while the app sits idle after a scene scan or completed render. A render worker loads the scene once and renders one frame at a time, across the chosen cameras, then exits and releases its process memory.

The scene, textures, geometry, and renderer still require RAM (and possibly GPU memory depending on the scene's renderer). Headless mode removes the main application GUI overhead; it does not remove the render engine or guarantee a particular memory reduction. If you already have Modo open separately, close it yourself to free that process's memory; this app does not close other Modo sessions.

## Configuration and compatibility

The default uses clean render preferences and Modo's built-in resource files. Check **Use Modo's saved configuration** if a scene needs installed kits, custom path aliases, preferences, or additional config imports. This keeps unrelated kit startup callbacks out of a clean worker. Resource lookup also uses the scene's own directory. Missing assets must still be resolved normally.

The worker always loads its bundled render code, even if an older Multi-Camera Render kit is installed. It does not save the scene or overwrite saved Modo preferences. Job descriptions, logs, and status files are retained in the Windows temporary directory under `smcr_*` for troubleshooting. Local app settings remember the Modo executable, output folder, and config choice.

This version targets **Windows and Modo's built-in renderer**. Third-party render-engine automation and pass-group queues are not implemented. Animated camera transforms are supported. Animated or linked render-camera/range/output controls are rejected to avoid batch overrides being replaced during rendering. One-frame render calls provide progress between frames; this can have more per-frame overhead than Modo's continuous animation command.

**Modo 801 is not supported.** Its Python 2.7 interpreter and scripting modules do not satisfy this implementation's requirements. The desktop EXE's bundled Python does not replace the interpreter embedded in Modo. Modo 17.1v1 on Windows is the tested host; other releases are unverified. Version 1.1.1 reports this limitation explicitly when an older Python host is selected.

## Verification

Tested with Modo 17.1v1: saved scene opened headlessly, two cameras discovered, frames 1 and 3 rendered for both cameras, eight PNGs saved across color/alpha outputs, source scene hash unchanged, worker processes exited. Invalid scene handling, worker termination, and desktop layout construction passed. Automated checks do not replace a visual inspection of the desktop layout.

The frame-range and camera-selection workflow uses a compact charcoal interface with Modo-like spacing, fields, and buttons. As a separate Windows app it uses its own widgets, rather than Modo's native Forms system.

## Running or rebuilding the source

- With system Python installed, open `standalone/app.pyw` or `Launch Multi-Camera Render.cmd`.
- Core checks: `python test_core.py`.
- Email regression checks (stub SMTP; no real mail): `python test_email.py`.
- Native email hooks (stub sender; no real mail): `python verify_native_email.py`.
- Real Modo integration checks: `python verify_headless.py` (creates disposable files under `verification-headless`).
- Native Modo window regression: `python verify_native_ui.py` (uses a separate GUI process and disposable configuration).
- Desktop build: install PyInstaller with `python -m pip install --target .build/packaging pyinstaller`, then run `python build_app.py`.
- Build the desktop EXE first, then run `python build_package.py` for the Modo kit; the kit bundles that EXE as its email-settings helper.

The process/pipe integration follows Foundry's [headless Modo documentation](https://learn.foundry.com/modo/developers/latest/SDK/pages/general/systems/Headless.html).
