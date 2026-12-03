"""Shared SMTP settings dialog for the desktop app and native kit launcher."""
import tkinter as tk
from tkinter import messagebox, ttk

from runner import ROOT
import sys
sys.path.insert(0, str(ROOT / 'MultiCameraRender/scripts'))
import smcr_email
from message_editor import MessageEditor


def show_email_settings(app, standalone=False, native=False):
    dialog = tk.Toplevel(app)
    dialog.title('Email Notifications')
    dialog.configure(bg='#303030')
    dialog.resizable(True, True)
    if not standalone:
        dialog.transient(app)
    outer = ttk.Frame(dialog, padding=18)
    outer.pack(fill='both', expand=True)
    pages = ttk.Notebook(outer)
    pages.pack(fill='both', expand=True)
    panel = ttk.Frame(pages, padding=(0, 10))
    panel.columnconfigure(1, weight=1)
    pages.add(panel, text='Delivery')
    try:
        saved = smcr_email.load_settings()
    except ValueError:
        saved = smcr_email.settings_with_defaults()
    try:
        password = smcr_email.password_from_settings(saved)
        identity = ('host', 'port', 'security', 'username')
        if not password and all(saved.get(key) == app.mail_settings.get(key) for key in identity):
            password = app.mail_password
    except Exception:
        password = ''
        app.mail_status.set('Re-enter the saved SMTP password for this Windows account.')
    fields = {}
    for key in ('enabled', 'on_complete', 'on_error', 'remember_password'):
        fields[key] = tk.BooleanVar(value=saved[key])
    for key in ('host', 'port', 'security', 'username', 'sender', 'recipient'):
        fields[key] = tk.StringVar(value=str(saved[key]))
    fields['password'] = tk.StringVar(value=password)
    editor = MessageEditor(pages, saved, smcr_email)
    pages.add(editor, text='Message Text')
    dialog.message_editor = editor
    ttk.Checkbutton(panel, text='Email render notifications', variable=fields['enabled']).grid(row=0, column=0, columnspan=2, sticky='w')
    events = ttk.Frame(panel)
    events.grid(row=1, column=0, columnspan=2, sticky='w', pady=(6, 12))
    ttk.Checkbutton(events, text='Render completed', variable=fields['on_complete']).pack(side='left')
    ttk.Checkbutton(events, text='Render error', variable=fields['on_error']).pack(side='left', padx=12)
    rows = [('Recipient', 'recipient'), ('From address', 'sender'), ('SMTP server', 'host'),
            ('Port', 'port'), ('Security', 'security'), ('Username', 'username'), ('Password', 'password')]
    for row, (label, key) in enumerate(rows, 2):
        ttk.Label(panel, text=label).grid(row=row, column=0, sticky='w', padx=(0, 12), pady=5)
        if key == 'security':
            widget = ttk.Combobox(panel, textvariable=fields[key], values=('STARTTLS', 'SSL/TLS'), state='readonly', width=37)
        else:
            widget = ttk.Entry(panel, textvariable=fields[key], width=40, show='*' if key == 'password' else '')
        widget.grid(row=row, column=1, sticky='ew', pady=5)
        if key == 'security':
            def match_port(event):
                if fields['port'].get() in ('465', '587'):
                    fields['port'].set('465' if fields['security'].get() == 'SSL/TLS' else '587')
            widget.bind('<<ComboboxSelected>>', match_port)
    note = 'STARTTLS: port 587. SSL/TLS: port 465.\nGmail: use your Google account address and a Google app password (requires 2-Step Verification).'
    if native:
        note += '\nNative Modo needs the password remembered (encrypted) to send after rendering.'
    ttk.Label(panel, text=note,
              foreground='#aaaaaa', wraplength=440).grid(row=9, column=0, columnspan=2, sticky='w', pady=(8, 10))
    ttk.Checkbutton(panel, text='Remember password for this Windows account (encrypted)',
                    variable=fields['remember_password']).grid(row=10, column=0, columnspan=2, sticky='w')
    ttk.Label(outer, textvariable=app.mail_status, wraplength=540).pack(anchor='w', pady=10)

    def collect(validate=True):
        settings = {key: variable.get() for key, variable in fields.items() if key != 'password'}
        settings.update(editor.get_templates(validate=validate))
        return settings, fields['password'].get()

    def close():
        dialog.destroy()
        if standalone:
            app.close_app()

    def save():
        try:
            settings, secret = collect()
            if settings['enabled']:
                settings = smcr_email.validate_settings(settings, secret)
            if native and settings['enabled'] and settings['username'] and not settings['remember_password']:
                raise ValueError('Select Remember password so the native Modo panel can send notifications after this settings window closes.')
            stored = smcr_email.save_settings(settings, secret)
            # A password not remembered on disk remains usable in this app session.
            app.mail_settings = stored
            app.mail_password = secret
            app.mail_status.set('Email notifications ' + ('enabled.' if settings['enabled'] else 'disabled.'))
            close()
        except Exception as error:
            messagebox.showerror('Email Settings', smcr_email.safe_error(error, fields['password'].get()), parent=dialog)

    def test():
        try:
            settings, secret = collect()
            app.start_email(smcr_email.EmailTask(settings, secret), label='Test email')
        except Exception as error:
            messagebox.showerror('Email Settings', smcr_email.safe_error(error, fields['password'].get()), parent=dialog)

    def check():
        try:
            settings, secret = collect(validate=False)
            app.start_email(smcr_email.EmailTask(settings, '', connection_only=True), label='Connection check')
        except Exception as error:
            messagebox.showerror('Connection Check', str(error), parent=dialog)

    buttons = ttk.Frame(outer)
    buttons.pack(fill='x')
    ttk.Button(buttons, text='Check Connection', command=check).pack(side='left')
    ttk.Button(buttons, text='Send Test Email', command=test).pack(side='left', padx=6)
    ttk.Button(buttons, text='Cancel', command=close).pack(side='right')
    ttk.Button(buttons, text='Save', command=save).pack(side='right', padx=8)
    dialog.protocol('WM_DELETE_WINDOW', close)
    dialog.grab_set()
    return dialog
