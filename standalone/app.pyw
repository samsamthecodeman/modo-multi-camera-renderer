"""Compact desktop front end for Modo's headless renderer."""
import json
import os
from pathlib import Path
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from runner import HeadlessJob, discover_modo, ROOT
import sys
sys.path.insert(0, str(ROOT / 'MultiCameraRender/scripts'))
from smcr_core import FORMAT_CHOICES, validate_render_options
from checkbox_style import install_checkbox_style
from update_settings import show_updates, check_on_startup
import smcr_updates
from email_settings import show_email_settings, smcr_email


class App(tk.Tk):
    def __init__(self, check_updates=False):
        super().__init__()
        self.title('Multi-Camera Render')
        self.geometry('650x970')
        self.minsize(560, 840)
        self.configure(bg='#303030')
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure('.', background='#303030', foreground='#dedede', font=('Segoe UI', 10))
        style.configure('TNotebook', background='#303030', bordercolor='#515151')
        style.configure('TNotebook.Tab', background='#424242', foreground='#dedede', padding=(12, 6))
        style.map('TNotebook.Tab', background=[('selected', '#80532d'), ('active', '#565656')], foreground=[('selected', '#ffffff')])
        style.configure('TCombobox', fieldbackground='#222222', foreground='#eeeeee', arrowcolor='#eeeeee')
        style.map('TCombobox', fieldbackground=[('readonly', '#222222')], foreground=[('readonly', '#eeeeee')], selectbackground=[('readonly', '#80532d')], selectforeground=[('readonly', '#ffffff')])
        style.configure('TEntry', fieldbackground='#222222', insertcolor='#eeeeee')
        style.configure('TSpinbox', fieldbackground='#222222', arrowcolor='#dddddd')
        style.configure('TButton', background='#494949', padding=(10, 5))
        style.map('TButton', background=[('active', '#606060')], foreground=[('disabled', '#888888')])
        style.configure('Render.TButton', background='#aa6c2a', font=('Segoe UI', 10, 'bold'))
        style.configure('TLabelframe', bordercolor='#515151')
        style.configure('TLabelframe.Label', foreground='#bbbbbb')
        install_checkbox_style(self, style)
        style.configure('Horizontal.TProgressbar', background='#b38040', troughcolor='#222222')
        self.preferences = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'MultiCameraRender/settings.json'
        try:
            saved = json.loads(self.preferences.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            saved = {}
        self.executable = tk.StringVar(value=saved.get('executable') or discover_modo())
        self.scene = tk.StringVar()
        self.render_name = tk.StringVar()
        self._suggested_render_name = ''
        self.output = tk.StringVar(value=saved.get('output', str(Path.home() / 'Desktop/Modo Renders')))
        self.saved_config = tk.BooleanVar(value=saved.get('saved_config', False))
        self.image_format = tk.StringVar(value=saved.get('image_format', 'Use scene settings'))
        self.override_resolution = tk.BooleanVar(value=saved.get('override_resolution', False))
        self.width = tk.StringVar(value=str(saved.get('width', 1920)))
        self.height = tk.StringVar(value=str(saved.get('height', 1080)))
        self.first = tk.StringVar(value='1')
        self.last = tk.StringVar(value='150')
        self.step = tk.StringVar(value='1')
        self.status = tk.StringVar(value='Open a saved Modo scene to load its cameras.')
        self.summary = tk.StringVar(value='No scene loaded')
        self.controls = []
        self.camera_vars = []
        self.info = None
        self.job = None
        self.last_log = None
        self.result_folder = None
        self.closing = False
        self.mail_status = tk.StringVar(value='Email notifications disabled.')
        self.mail_password = ''
        self.mail_settings = smcr_email.settings_with_defaults()
        self.mail_tasks = []
        self.render_mail = None
        try:
            self.mail_settings = smcr_email.load_settings()
            self.mail_password = smcr_email.password_from_settings(self.mail_settings)
            if self.mail_settings['enabled']:
                self.mail_status.set('Email notifications enabled.')
        except Exception:
            self.mail_status.set('Open Email Settings to re-enter your SMTP settings or password.')
        self._build()
        self.protocol('WM_DELETE_WINDOW', self.close_app)
        self.after(250, self.poll_email)
        if check_updates:
            self.after(500, lambda: check_on_startup(self))

    def _button(self, parent, text, command, **options):
        widget = ttk.Button(parent, text=text, command=command, **options)
        self.controls.append(widget)
        return widget

    def _path_row(self, parent, label, variable, command, row):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky='w', padx=(0, 10), pady=5)
        entry = ttk.Entry(parent, textvariable=variable)
        entry.grid(row=row, column=1, sticky='ew', pady=5)
        self.controls.append(entry)
        self._button(parent, 'Browse...', command).grid(row=row, column=2, padx=(8, 0), pady=5)

    def _build(self):
        outer = ttk.Frame(self, padding=16)
        outer.pack(fill='both', expand=True)
        header = ttk.Frame(outer)
        header.pack(fill='x')
        ttk.Label(header, text='MULTI-CAMERA RENDER', font=('Segoe UI', 15, 'bold')).pack(side='left')
        ttk.Label(outer, text='Modo command-line rendering', foreground='#ababab').pack(anchor='w', pady=(2, 14))
        paths = ttk.Frame(outer)
        paths.pack(fill='x')
        paths.columnconfigure(1, weight=1)
        self._path_row(paths, 'Modo', self.executable, self.browse_modo, 0)
        self._path_row(paths, 'Scene', self.scene, self.browse_scene, 1)
        self._button(paths, 'Load / Refresh Scene', self.load_scene).grid(row=2, column=1, sticky='w', pady=(4, 8))
        config = ttk.Checkbutton(paths, text="Use Modo's saved configuration (custom paths / preferences)", variable=self.saved_config)
        config.grid(row=3, column=0, columnspan=3, sticky='w')
        self.controls.append(config)
        frames = ttk.LabelFrame(outer, text='Frame Range', padding=10)
        frames.pack(fill='x', pady=14)
        for column, (label, variable) in enumerate((('First', self.first), ('Last', self.last), ('Step', self.step))):
            ttk.Label(frames, text=label).grid(row=0, column=column * 2, padx=(0, 6))
            field = ttk.Spinbox(frames, from_=-100000000, to=100000000, width=9, textvariable=variable)
            field.grid(row=0, column=column * 2 + 1, sticky='ew', padx=(0, 12))
            frames.columnconfigure(column * 2 + 1, weight=1)
            self.controls.append(field)
        camera_group = ttk.LabelFrame(outer, text='Cameras', padding=8)
        camera_group.pack(fill='both', expand=True)
        camera_tools = ttk.Frame(camera_group)
        camera_tools.pack(fill='x', pady=(0, 6))
        self._button(camera_tools, 'All', lambda: self.choose(True)).pack(side='left')
        self._button(camera_tools, 'None', lambda: self.choose(False)).pack(side='left', padx=6)
        ttk.Label(camera_tools, textvariable=self.summary).pack(side='right')
        self.canvas = tk.Canvas(camera_group, background='#272727', highlightthickness=0, height=150)
        scroll = ttk.Scrollbar(camera_group, orient='vertical', command=self.canvas.yview)
        scroll.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.camera_frame = tk.Frame(self.canvas, background='#272727')
        window = self.canvas.create_window((0, 0), window=self.camera_frame, anchor='nw')
        self.camera_frame.bind('<Configure>', lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(window, width=e.width))
        self.canvas.configure(yscrollcommand=scroll.set)
        self.canvas.bind('<MouseWheel>', lambda e: self.canvas.yview_scroll(-int(e.delta / 120), 'units'))
        settings = ttk.LabelFrame(outer, text='Render Settings', padding=10)
        settings.pack(fill='x', pady=(12, 0))
        ttk.Label(settings, text='Image format').grid(row=0, column=0, sticky='w')
        self.format_control = ttk.Combobox(settings, textvariable=self.image_format,
            values=[label for label, code in FORMAT_CHOICES], state='readonly', width=22)
        self.format_control.grid(row=0, column=1, columnspan=3, sticky='w', padx=8)
        toggle = ttk.Checkbutton(settings, text='Override resolution', variable=self.override_resolution,
                                 command=self.update_resolution_controls)
        toggle.grid(row=1, column=0, sticky='w', pady=8)
        self.dimension_controls = []
        for column, (label, variable) in enumerate((('Width', self.width), ('Height', self.height))):
            group = ttk.Frame(settings)
            group.grid(row=1, column=column + 1, padx=8)
            ttk.Label(group, text=label).pack(side='left', padx=(0, 6))
            field = ttk.Spinbox(group, from_=1, to=32768, width=7, textvariable=variable)
            field.pack(side='left')
            self.dimension_controls.append(field)
        ttk.Label(settings, text='Pixels at 100%. JPG: 8-bit, no transparency.', foreground='#ababab').grid(
            row=2, column=0, columnspan=4, sticky='w')
        self.controls.extend([self.format_control, toggle] + self.dimension_controls)
        self.update_resolution_controls()
        out = ttk.Frame(outer)
        out.pack(fill='x', pady=12)
        out.columnconfigure(1, weight=1)
        self._path_row(out, 'Output', self.output, self.browse_output, 0)
        ttk.Label(out, text='Scene Name').grid(row=1, column=0, sticky='w', padx=(0, 10), pady=5)
        name_field = ttk.Entry(out, textvariable=self.render_name)
        name_field.grid(row=1, column=1, sticky='ew', pady=5)
        self.controls.append(name_field)
        ttk.Label(out, text='Folder name', foreground='#ababab').grid(row=1, column=2, padx=(8, 0))
        mail = ttk.Frame(outer)
        mail.pack(fill='x', pady=(0, 10))
        self._button(mail, 'Email Settings...', lambda: show_email_settings(self)).pack(side='right')
        ttk.Label(mail, textvariable=self.mail_status, wraplength=410).pack(side='left', anchor='w')
        updates = ttk.LabelFrame(outer, text='Updates', padding=(10, 6))
        updates.pack(fill='x', pady=(0, 10))
        ttk.Button(updates, text='Check for Updates...', command=lambda: show_updates(self)).pack(side='left')
        ttk.Label(updates, text='Version ' + smcr_updates.VERSION, foreground='#ababab').pack(side='right')
        self.progress = ttk.Progressbar(outer, mode='determinate')
        self.progress.pack(fill='x', pady=(0, 8))
        ttk.Label(outer, textvariable=self.status, wraplength=590).pack(anchor='w')
        actions = ttk.Frame(outer)
        actions.pack(fill='x', pady=(12, 8))
        self._button(actions, 'View Log', self.open_log).pack(side='left')
        self._button(actions, 'Open Output', self.open_output).pack(side='left', padx=6)
        self.stop_button = ttk.Button(actions, text='Stop', command=self.stop, state='disabled')
        self.stop_button.pack(side='right', padx=(8, 0))
        self.render_button = self._button(actions, 'Render Cameras', self.render, style='Render.TButton')
        self.render_button.pack(side='right')
        ttk.Label(outer, text='Modo runs only while reading or rendering a scene. A Modo license is required.',
                  foreground='#aaaaaa', wraplength=590, font=('Segoe UI', 9)).pack(anchor='w')

    def browse_modo(self):
        filename = filedialog.askopenfilename(title='Choose modo_cl.exe', filetypes=[('Modo command-line renderer', 'modo_cl.exe')])
        if filename:
            self.executable.set(filename)
            self.info = None

    def browse_scene(self):
        filename = filedialog.askopenfilename(title='Open Modo Scene', filetypes=[('Modo scene', '*.lxo'), ('All files', '*.*')])
        if filename:
            self.scene.set(filename)
            self.load_scene()

    def browse_output(self):
        folder = filedialog.askdirectory(title='Choose Render Output Folder')
        if folder:
            self.output.set(folder)

    def choose(self, checked):
        for camera, variable in self.camera_vars:
            variable.set(checked)
        self.update_summary()

    def update_summary(self):
        self.summary.set('{0} / {1} selected'.format(sum(v.get() for c, v in self.camera_vars), len(self.camera_vars)))

    def update_resolution_controls(self):
        active = self.job is not None
        self.format_control.configure(state='disabled' if active else 'readonly')
        for field in self.dimension_controls:
            field.configure(state='normal' if self.override_resolution.get() and not active else 'disabled')

    def _busy(self, active):
        for widget in self.controls:
            widget.configure(state='disabled' if active else 'normal')
        for widget in self.camera_frame.winfo_children():
            widget.configure(state='disabled' if active else 'normal')
        self.stop_button.configure(state='normal' if active else 'disabled')
        self.update_resolution_controls()

    def _start(self, mode, **options):
        try:
            notification = None
            if mode == 'render':
                latest = smcr_email.load_settings()
                if latest != self.mail_settings:
                    self.mail_password = smcr_email.password_from_settings(latest) if latest['enabled'] else ''
                    self.mail_settings = latest
                if self.mail_settings['enabled']:
                    settings = smcr_email.validate_settings(self.mail_settings, self.mail_password)
                    selected = set(options.get('cameras', ()))
                    context = dict(options, scene=self.scene.get(), cameras=[c for c, checked in self.camera_vars if c['id'] in selected])
                    notification = (dict(settings), self.mail_password, context, time.monotonic())
            self.job = HeadlessJob(self.executable.get(), self.scene.get(), mode,
                                   saved_config=self.saved_config.get(), **options)
            self.render_mail = notification
            self._busy(True)
            self.status.set('Starting Modo command-line renderer...')
            self.progress.configure(value=0)
            try:
                self.preferences.parent.mkdir(parents=True, exist_ok=True)
                self.preferences.write_text(json.dumps({'executable': self.executable.get(),
                    'output': self.output.get(), 'saved_config': self.saved_config.get(),
                    'image_format': self.image_format.get(), 'override_resolution': self.override_resolution.get(),
                    'width': self.width.get(), 'height': self.height.get()}), encoding='utf-8')
            except OSError:
                pass
            self.after(250, self.poll_job)
        except Exception as error:
            messagebox.showerror('Multi-Camera Render', str(error))

    def load_scene(self):
        self.info = None
        self._start('inspect')

    def render(self):
        if not self.info or Path(self.scene.get()).resolve() != Path(self.info['scene']).resolve():
            messagebox.showerror('Load Scene', 'Load / Refresh Scene before choosing cameras to render.')
            return
        try:
            first, last, step = int(self.first.get()), int(self.last.get()), int(self.step.get())
        except ValueError:
            messagebox.showerror('Frame Range', 'Enter whole numbers for First, Last, and Step.')
            return
        try:
            resolution = (int(self.width.get()), int(self.height.get())) if self.override_resolution.get() else None
            options = validate_render_options(dict(FORMAT_CHOICES).get(self.image_format.get(), 'invalid'), resolution)
        except ValueError as error:
            messagebox.showerror('Render Settings', str(error))
            return
        cameras = [c['id'] for c, checked in self.camera_vars if checked.get()]
        self._start('render', first=first, last=last, step=step, cameras=cameras, output=self.output.get(), scene_name=self.render_name.get(), **options)

    def poll_job(self):
        status = self.job.poll()
        self.last_log = status['log']
        detail = status.get('phase', 'Working')
        if status.get('camera'):
            detail += ' | {0} | Frame {1} | {2}/{3}'.format(status['camera'], status['frame'], status['completed'], status['total'])
        self.status.set(detail)
        self.progress.configure(maximum=max(1, status.get('total', 1)), value=status.get('completed', 0))
        if not status['exited']:
            self.after(250, self.poll_job)
            return
        notification = self.render_mail
        self.render_mail = None
        if notification:
            settings, password, context, started = notification
            if smcr_email.notification_needed(settings, status):
                context['elapsed'] = '{0:.1f} seconds'.format(time.monotonic() - started)
                try:
                    self.start_email(smcr_email.EmailTask(settings, password, context, dict(status)))
                except Exception as error:
                    self.mail_status.set('Email could not start: ' + smcr_email.safe_error(error, password))
        self.job = None
        if self.closing:
            self.close_app()
            return
        self._busy(False)
        if status['state'] == 'complete' and 'scene_info' in status:
            self.info = status['scene_info']
            suggested = Path(self.info['scene']).stem
            if not self.render_name.get().strip() or self.render_name.get() == self._suggested_render_name:
                self.render_name.set(suggested)
            self._suggested_render_name = suggested
            if not self.override_resolution.get():
                self.width.set(str(self.info.get('width', 1920)))
                self.height.set(str(self.info.get('height', 1080)))
            for variable, key in ((self.first, 'first'), (self.last, 'last'), (self.step, 'step')):
                variable.set(str(self.info[key]))
            for widget in self.camera_frame.winfo_children():
                widget.destroy()
            self.camera_vars = []
            for camera in self.info['cameras']:
                checked = tk.BooleanVar(value=True)
                ttk.Checkbutton(self.camera_frame, text=camera['name'], variable=checked,
                    command=self.update_summary, style='Camera.TCheckbutton').pack(fill='x')
                self.camera_vars.append((camera, checked))
            self.update_summary()
            self.status.set('Scene ready. Choose cameras and a frame range.')
        elif status['state'] == 'failed':
            messagebox.showerror('Multi-Camera Render', status.get('error', 'Render failed.') + '\n\nLog: ' + status['log'])
        elif status['state'] == 'cancelled':
            self.status.set('Stopped. Completed files remain; the active frame may be incomplete.')
        if status.get('batch_dir'):
            self.result_folder = status['batch_dir']

    def stop(self):
        if self.job:
            self.job.stop()
            self.status.set('Stopping renderer...')
            self.stop_button.configure(state='disabled')

    def open_log(self):
        if self.last_log and Path(self.last_log).exists():
            os.startfile(self.last_log)

    def open_output(self):
        folder = self.result_folder or self.output.get()
        if Path(folder).is_dir():
            os.startfile(folder)

    def close_app(self):
        if self.job:
            self.closing = True
            self.stop()
        elif self.mail_tasks:
            self.closing = True
            self.status.set('Waiting for email delivery to finish...')
        else:
            self.destroy()

    def start_email(self, task, label='Render email'):
        self.mail_tasks.append((task, label))
        self.mail_status.set(label + ': sending...')

    def poll_email(self):
        remaining = []
        for task, label in self.mail_tasks:
            result = task.poll()
            if result['state'] == 'sending':
                remaining.append((task, label))
            elif result['state'] == 'connected':
                self.mail_status.set(label + ': SMTP and TLS succeeded. No login or email was attempted.')
            elif result['state'] == 'sent':
                self.mail_status.set(label + ': accepted by mail server for ' + result['recipient'])
            else:
                self.mail_status.set(label + ' failed: ' + result.get('error', 'Unknown email error'))
        self.mail_tasks = remaining
        if self.closing and self.job is None and not self.mail_tasks:
            self.destroy()
            return
        self.after(250, self.poll_email)


if __name__ == '__main__':
    import sys
    if len(sys.argv) == 2 and sys.argv[1] in ('--email-settings', '--email-settings-native'):
        app = App()
        app.withdraw()
        show_email_settings(app, standalone=True, native=sys.argv[1] == '--email-settings-native')
        app.mainloop()
    elif len(sys.argv) == 3 and sys.argv[1] == '--notify-native':
        from notification_helper import deliver
        deliver(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] in ('--updates-native', '--updates-startup-native'):
        app = App()
        app.withdraw()
        if sys.argv[1] == '--updates-native':
            show_updates(app, current=sys.argv[2], standalone=True)
        else:
            check_on_startup(app, current=sys.argv[2], standalone=True)
        app.mainloop()
    elif len(sys.argv) == 6 and sys.argv[1] == '--check-smtp':
        try:
            result = smcr_email.check_connection({'host': sys.argv[2], 'port': sys.argv[3], 'security': sys.argv[4]})
            result['state'] = 'connected'
        except Exception as error:
            result = {'state': 'failed', 'error': str(error)}
        Path(sys.argv[5]).write_text(json.dumps(result, indent=2), encoding='utf-8')
    elif len(sys.argv) in (4, 5) and sys.argv[1] == '--verify-installation':
        # Exercise frozen-app resources and Tk startup in automated packaging QA.
        import time
        report = {}
        app = None
        job = None
        try:
            app = App()
            app.withdraw()
            app.update_idletasks()
            report['desktop_layout_created'] = True
            settings_dialog = show_email_settings(app)
            settings_dialog.withdraw()
            app.update_idletasks()
            settings_dialog.destroy()
            report['email_settings_dialog_created'] = True
            updates_dialog = show_updates(app, result={'state': 'current', 'url': smcr_updates.REPOSITORY + '/releases/latest'})
            updates_dialog.withdraw()
            app.update_idletasks()
            updates_dialog.destroy()
            report['update_dialog_created'] = True
            encrypted = smcr_email.settings_for_storage({'remember_password': True}, 'packaged-test-password')
            assert smcr_email.password_from_settings(encrypted) == 'packaged-test-password'
            report['email_password_encryption_available'] = True
            job = HeadlessJob(sys.argv[4] if len(sys.argv) == 5 else discover_modo(), sys.argv[2])
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                state = job.poll()
                if state['exited']:
                    report.update(state)
                    break
                time.sleep(0.1)
            else:
                raise TimeoutError('Packaged app inspection timed out.')
        except BaseException as error:
            report.update(state='failed', error=str(error))
        finally:
            if job and job.process.poll() is None:
                job.stop()
                job.process.wait(timeout=15)
            if app:
                app.destroy()
            Path(sys.argv[3]).write_text(json.dumps(report, indent=2), encoding='utf-8')
    else:
        App(check_updates=True).mainloop()
