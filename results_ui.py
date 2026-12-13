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
        evidence = self.getControl(13)
        evidence.setText(self.evidence)
        evidence.setVisible(bool(self.evidence))
        comparing = bool(self.columns)
        control = self.getControl(LIST)
        control.setVisible(not comparing)
        self.getControl(300).setVisible(comparing)
        self.getControl(14).setVisible(self.file_pane and not comparing)
        for side, (start, column) in enumerate(zip((310, 320), self.columns)):
            art = self.artwork[side] if self.artwork else ""
            status = self.statuses[side] if self.statuses else ""
            for offset, text in enumerate(column):
                label = self.getControl(start + offset)
                label.setLabel(text)
                if art and offset:
                    label.setWidth(560)
            poster = self.getControl(start + 9)
            poster.setVisible(bool(art))
            if art:
                poster.setImage(art, useCache=True)
            self.getControl(start + 8).setLabel(status)
        control.reset()
        for label, detail, *name in self.rows:
            item = xbmcgui.ListItem(label=label)
            item.setProperty("Detail", detail)
            if name:
                item.setProperty("FileName", name[0])
            control.addItem(item)
        if self.rows:
            control.selectItem(min(self.selected, len(self.rows)-1))
        buttons = [self.getControl(i) for i in range(200, 204)]
        visible = buttons[:len(self.actions)]
        for i, button in enumerate(buttons):
            button.setVisible(i < len(visible))
        for i, (button, (label, _)) in enumerate(zip(visible, self.actions)):
            button.setLabel(label)
            previous, following = visible[i-1], visible[(i+1) % len(visible)]
            if comparing:
                button.setPosition(80 + i * 360, 882)
                button.setNavigation(button, button, previous, following)
            else:
                if not self.file_pane:
                    button.setPosition(842, 258 + 84 * i)
                    button.setWidth(992)
                button.setNavigation(previous, following, control, button)
        control.controlRight(visible[0] if visible else control)
        details = self.getControl(12)
        details.setVisible(not comparing)
        top = 374 if self.file_pane else 266 + 84 * len(visible)
        details.setPosition(842, top)
        details.setWidth(610 if self.file_pane else 992)
        details.setHeight(986 - top)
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


def select(addon_path, heading, subtitle, rows, actions, selected=0, focus=LIST, *,
           file_pane=False, evidence="", columns=(), artwork=(), statuses=()):
    w = ResultsWindow("VideoCopyFinderResults.xml", addon_path, "Default", "1080i")
    w.heading, w.subtitle, w.rows, w.actions = heading, subtitle, rows, actions
    w.selected, w.focus = selected, focus
    w.file_pane, w.evidence, w.columns = file_pane, evidence, columns
    w.artwork, w.statuses = artwork, statuses
    w.doModal()
    answer = w.answer
    del w
    return answer
