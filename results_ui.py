"""A TV-sized picker with a stable cursor and predictable remote navigation."""
import xbmcgui

PAGE_SIZE = 100
BACK = {9, 10, 92, 216, 247}
LIST = 100


class ResultsWindow(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        self.answer = None

    def onInit(self):
        self.getControl(10).setLabel(self.heading)
        self.getControl(11).setLabel(self.subtitle)
        control = self.getControl(LIST)
        control.reset()
        for label, detail in self.rows:
            item = xbmcgui.ListItem(label=label)
            item.setProperty("Detail", detail)
            control.addItem(item)
        if self.rows:
            control.selectItem(min(self.selected, len(self.rows)-1))
        buttons = [self.getControl(i) for i in range(200, 204)]
        visible = buttons[:len(self.actions)]
        for i, button in enumerate(buttons):
            button.setVisible(i < len(visible))
        for i, (button, (label, _)) in enumerate(zip(visible, self.actions)):
            button.setLabel(label)
            button.setNavigation(visible[i-1], visible[(i+1) % len(visible)], control, button)
        control.controlRight(visible[0] if visible else control)
        top = 244 if not visible else 251 + 84 * len(visible)
        details = self.getControl(12)
        details.setPosition(1216, top)
        details.setHeight(960 - top)
        self.setFocusId(self.focus if 200 <= self.focus < 200+len(self.actions) else LIST)

    def onClick(self, control_id):
        position = self.getControl(LIST).getSelectedPosition()
        if control_id == LIST and 0 <= position < len(self.rows):
            self.answer = ("row", position, LIST)
        elif 200 <= control_id < 200 + len(self.actions):
            action = self.actions[control_id-200][1]
            self.answer = (action, max(position, 0), control_id)
        else:
            return
        self.close()

    def onAction(self, action):
        if action.getId() in BACK:
            self.close()


def select(addon_path, heading, subtitle, rows, actions, selected=0, focus=LIST):
    w = ResultsWindow("VideoCopyFinderResults.xml", addon_path, "Default", "1080i")
    w.heading, w.subtitle, w.rows, w.actions = heading, subtitle, rows, actions
    w.selected, w.focus = selected, focus
    w.doModal()
    answer = w.answer
    del w
    return answer
