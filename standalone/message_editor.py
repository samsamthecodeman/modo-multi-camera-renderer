"""Editable notification subjects and bodies with sample previews."""
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk


class MessageEditor(ttk.Frame):
    EVENTS = {'Render complete': 'complete', 'Render error': 'error', 'Test email': 'test'}

    def __init__(self, parent, settings, mailer):
        super().__init__(parent, padding=(0, 10))
        self.mailer = mailer
        self.templates = {key: settings.get(key, value) for key, value in mailer.TEMPLATE_DEFAULTS.items()}
        self.current = 'complete'
        self.kind = tk.StringVar(value='Render complete')
        self.subject = tk.StringVar()
        self.placeholder = tk.StringVar(value='{scene_name}')
        self.last_editor = 'body'
        top = ttk.Frame(self)
        top.pack(fill='x', pady=(0, 10))
        ttk.Label(top, text='Message').pack(side='left', padx=(0, 12))
        kinds = ttk.Combobox(top, textvariable=self.kind, values=tuple(self.EVENTS), state='readonly', width=26)
        kinds.pack(side='left')
        kinds.bind('<<ComboboxSelected>>', self.switch_event)
        ttk.Label(self, text='Subject').pack(anchor='w')
        self.subject_entry = ttk.Entry(self, textvariable=self.subject, width=64)
        self.subject_entry.pack(fill='x', pady=(4, 10))
        self.subject_entry.bind('<FocusIn>', lambda event: self.remember_editor('subject'))
        ttk.Label(self, text='Body').pack(anchor='w')
        self.body = scrolledtext.ScrolledText(self, width=64, height=12, wrap='word', undo=True,
            bg='#222222', fg='#eeeeee', insertbackground='#ffffff', selectbackground='#80572f',
            font=('Segoe UI', 10), relief='flat', borderwidth=6)
        self.body.pack(fill='both', expand=True, pady=(4, 10))
        self.body.bind('<FocusIn>', lambda event: self.remember_editor('body'))
        tools = ttk.Frame(self)
        tools.pack(fill='x')
        ttk.Combobox(tools, textvariable=self.placeholder, values=tuple('{' + p + '}' for p in mailer.PLACEHOLDERS),
                     state='readonly', width=18).pack(side='left')
        ttk.Button(tools, text='Insert', command=self.insert_placeholder).pack(side='left', padx=6)
        ttk.Button(tools, text='Preview', command=self.preview).pack(side='right')
        ttk.Button(tools, text='Reset this message', command=self.reset).pack(side='right', padx=6)
        ttk.Label(self, text='Preview uses sample render values. Send Test Email uses the Test email message.\n'
                  'Use {{ and }} for literal braces. Your custom body replaces the entire message text.',
                  foreground='#aaaaaa', wraplength=540).pack(anchor='w', pady=(10, 0))
        self.load_editor()

    def remember_editor(self, kind):
        self.last_editor = kind

    def store_editor(self):
        self.templates[self.current + '_subject'] = self.subject.get()
        self.templates[self.current + '_body'] = self.body.get('1.0', 'end-1c')

    def load_editor(self):
        self.subject.set(self.templates[self.current + '_subject'])
        self.body.delete('1.0', 'end')
        self.body.insert('1.0', self.templates[self.current + '_body'])
        self.body.edit_reset()

    def switch_event(self, event=None):
        self.store_editor()
        self.current = self.EVENTS[self.kind.get()]
        self.load_editor()

    def get_templates(self, validate=True):
        self.store_editor()
        if validate:
            self.mailer.validate_templates(self.templates)
        return dict(self.templates)

    def insert_placeholder(self):
        token = self.placeholder.get()
        if self.last_editor == 'subject':
            if self.subject_entry.selection_present():
                self.subject_entry.delete('sel.first', 'sel.last')
            self.subject_entry.insert('insert', token)
            self.subject_entry.focus_set()
        else:
            if self.body.tag_ranges('sel'):
                self.body.delete('sel.first', 'sel.last')
            self.body.insert('insert', token)
            self.body.see('insert')
            self.body.focus_set()

    def reset(self):
        for suffix in ('_subject', '_body'):
            self.templates[self.current + suffix] = self.mailer.TEMPLATE_DEFAULTS[self.current + suffix]
        self.load_editor()

    def sample_message(self):
        values = dict(self.get_templates(), sender='renderer@example.com', recipient='user@example.com')
        context = {'scene': 'C:/Scenes/example.lxo', 'first': 1, 'last': 120, 'step': 1,
                   'cameras': [{'name': 'Camera A'}, {'name': 'Camera B'}],
                   'elapsed': '12 minutes', 'output': 'C:/Renders/example'}
        status = None if self.current == 'test' else {
            'state': 'complete' if self.current == 'complete' else 'failed',
            'completed': 240 if self.current == 'complete' else 100, 'total': 240,
            'error': 'Example render error: disk full.' if self.current == 'error' else ''}
        return self.mailer.make_message(values, context, status)

    def preview(self):
        try:
            message = self.sample_message()
        except ValueError as error:
            messagebox.showerror('Message Preview', str(error), parent=self)
            return
        parent = self.winfo_toplevel()
        window = tk.Toplevel(parent)
        window.title('Message Preview - sample values')
        window.configure(bg='#303030')
        window.transient(parent)
        text = scrolledtext.ScrolledText(window, width=72, height=22, wrap='word',
            bg='#222222', fg='#eeeeee', font=('Segoe UI', 10), padx=12, pady=12)
        text.pack(fill='both', expand=True, padx=12, pady=12)
        text.insert('1.0', 'Subject: ' + str(message['Subject']) + '\n\n' + message.get_content())
        text.configure(state='disabled')

        def close():
            window.destroy()
            if parent.winfo_exists():
                parent.grab_set()

        ttk.Button(window, text='Close', command=close).pack(pady=(0, 12))
        window.protocol('WM_DELETE_WINDOW', close)
        window.grab_set()
