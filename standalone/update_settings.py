"""Shared update dialog for the desktop app and native Modo helper."""
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser
import smcr_updates


class UpdateDialog(tk.Toplevel):
    def __init__(self, app, current=smcr_updates.VERSION, standalone=False, result=None):
        super().__init__(app)
        self.title('Multi-Camera Render Updates')
        self.configure(bg='#303030')
        self.minsize(480, 260)
        self.current = current
        self.standalone = standalone
        self.task = None
        self.poll_id = None
        self.url = None
        self.protocol('WM_DELETE_WINDOW', self.close)
        if not standalone:
            self.transient(app)
        panel = ttk.Frame(self, padding=18)
        panel.pack(fill='both', expand=True)
        ttk.Label(panel, text='Multi-Camera Render ' + current, font=('Segoe UI', 12, 'bold')).pack(anchor='w')
        self.enabled = tk.BooleanVar(value=smcr_updates.startup_enabled())
        ttk.Checkbutton(panel, text='Check for updates when opening the renderer',
                        variable=self.enabled, command=self.save).pack(anchor='w', pady=(14, 8))
        ttk.Label(panel, text='Checks GitHub for new releases. Downloads and installation are manual.',
                  wraplength=450, foreground='#ababab').pack(anchor='w')
        self.status = tk.StringVar(value='Checking for updates...')
        ttk.Label(panel, textvariable=self.status, wraplength=450).pack(anchor='w', pady=16)
        actions = ttk.Frame(panel)
        actions.pack(fill='x')
        self.check_button = ttk.Button(actions, text='Check Now', command=self.check)
        self.check_button.pack(side='left')
        self.release_button = ttk.Button(actions, text='Open Release Page', command=self.open_release, state='disabled')
        self.release_button.pack(side='left', padx=8)
        ttk.Button(actions, text='Close', command=self.close).pack(side='right')
        if result is None:
            self.check()
        else:
            self.display(result)

    def save(self):
        try:
            smcr_updates.save_startup(self.enabled.get())
        except OSError as error:
            self.enabled.set(smcr_updates.startup_enabled())
            messagebox.showerror('Update Settings', 'Could not save update settings: ' + str(error), parent=self)

    def check(self):
        if self.task is not None:
            return
        self.url = None
        self.release_button.configure(state='disabled')
        self.check_button.configure(state='disabled')
        self.status.set('Checking for updates...')
        self.task = smcr_updates.UpdateTask(self.current)
        self.poll_id = self.after(100, self.poll)

    def poll(self):
        self.poll_id = None
        result = self.task.poll()
        if result is None:
            self.poll_id = self.after(100, self.poll)
            return
        self.task = None
        self.display(result)

    def display(self, result):
        self.check_button.configure(state='normal')
        if result['state'] == 'error':
            self.status.set(result['error'])
        else:
            self.url = result['url']
            self.release_button.configure(state='normal')
            if result['state'] == 'update':
                self.status.set('Version {0} is available. You have {1}.'.format(result['latest'], self.current))
            else:
                self.status.set('You are up to date. Installed version: ' + self.current)

    def open_release(self):
        if self.url:
            webbrowser.open(self.url)

    def destroy(self):
        if self.poll_id is not None:
            self.after_cancel(self.poll_id)
            self.poll_id = None
        super().destroy()

    def close(self):
        if self.standalone:
            self.master.destroy()
        else:
            self.destroy()


def show_updates(app, current=smcr_updates.VERSION, standalone=False, result=None):
    existing = getattr(app, '_update_dialog', None)
    if existing is not None and existing.winfo_exists():
        existing.deiconify()
        existing.lift()
        return existing
    dialog = UpdateDialog(app, current, standalone, result)
    app._update_dialog = dialog
    return dialog


def check_on_startup(app, current=smcr_updates.VERSION, standalone=False):
    if not smcr_updates.startup_enabled():
        if standalone:
            app.destroy()
        return
    task = smcr_updates.UpdateTask(current)
    def poll():
        result = task.poll()
        if result is None:
            app.after(100, poll)
        elif result['state'] == 'update':
            show_updates(app, current, standalone, result)
        elif standalone:
            app.destroy()
    app.after(100, poll)
