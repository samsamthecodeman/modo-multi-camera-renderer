#python
"""Modo 801 native action dispatcher using built-in script commands."""
import lx
import smcr_commands as commands


def dispatch(arguments):
    actions = {'open': commands.Open, 'refresh': commands.Refresh, 'sceneRange': commands.SceneRange,
               'choose': commands.Choose, 'browse': commands.Browse, 'summary': commands.Summary,
               'render': commands.Render, 'emailSettings': commands.EmailSettings,
               'emailStatus': commands.EmailStatus, 'updates': commands.Updates}
    if not arguments or arguments[0] not in actions:
        raise ValueError('Choose a valid Multi-Camera Render action.')
    action = actions[arguments[0]]()
    action.arguments = arguments[1:]
    action.execute()


if __name__ == '__main__':
    try:
        dispatch(lx.args())
    except Exception as error:
        commands.modo.dialogs.alert('Multi-Camera Render', commands.text(error), dtype='error')
