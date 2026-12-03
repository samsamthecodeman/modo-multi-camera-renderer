"""Clear, DPI-aware checkbox indicators for the dark desktop interface."""
import tkinter as tk


def install_checkbox_style(root, style):
    size = max(18, round(14 * float(root.tk.call('tk', 'scaling'))))

    def indicator(fill, border, checked=False, mark='#ffffff'):
        image = tk.PhotoImage(master=root, width=size, height=size)
        image.put(border, to=(1, 1, size - 1, size - 1))
        image.put(fill, to=(3, 3, size - 3, size - 3))
        if checked:
            points = ((.24, .49), (.43, .68), (.78, .30))
            radius = max(1, round(size * .065))
            for start, end in zip(points, points[1:]):
                x0, y0 = (round(v * (size - 1)) for v in start)
                x1, y1 = (round(v * (size - 1)) for v in end)
                steps = max(abs(x1 - x0), abs(y1 - y0), 1)
                for step in range(steps + 1):
                    x = round(x0 + (x1 - x0) * step / steps)
                    y = round(y0 + (y1 - y0) * step / steps)
                    image.put(mark, to=(x - radius, y - radius, x + radius + 1, y + radius + 1))
        return image

    off = indicator('#191919', '#aaaaaa')
    on = indicator('#ae641a', '#f5bd79', checked=True)
    hover = indicator('#292929', '#eeeeee')
    disabled_off = indicator('#303030', '#666666')
    disabled_on = indicator('#655038', '#888888', checked=True, mark='#cccccc')
    # Tk image resources must stay alive as long as the widgets using them.
    root._checkbox_images = (off, on, hover, disabled_off, disabled_on)
    style.element_create('SMCR.Check.indicator', 'image', off,
                         ('disabled', 'selected', disabled_on), ('disabled', disabled_off),
                         ('selected', on), ('active', hover), sticky='')
    style.layout('TCheckbutton', [
        ('Checkbutton.padding', {'sticky': 'nswe', 'children': [
            ('SMCR.Check.indicator', {'side': 'left', 'sticky': ''}),
            ('Checkbutton.focus', {'side': 'left', 'sticky': 'w', 'children': [
                ('Checkbutton.label', {'sticky': 'nswe'})]})]})])
    style.configure('TCheckbutton', padding=(0, 3, 0, 3))
    style.map('TCheckbutton', foreground=[('disabled', '#999999')],
              background=[('active', '#3b3b3b')])
    style.configure('Camera.TCheckbutton', background='#272727', padding=(8, 4))
