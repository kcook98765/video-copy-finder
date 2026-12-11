"""Check the dialog's remote targets without starting Kodi."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch


class Control:
    def __init__(self, control_id):
        self.id = control_id
        self.visible = True
        self.navigation = {}
        self.position = -1

    def setLabel(self, label):
        self.label = label

    def setVisible(self, visible):
        self.visible = visible

    def setNavigation(self, up, down, left, right):
        self.navigation = dict(zip(("Up", "Down", "Left", "Right"), (up, down, left, right)))

    def controlRight(self, control):
        self.navigation["Right"] = control

    def reset(self):
        self.items = []

    def addItem(self, item):
        self.items.append(item)

    def selectItem(self, position):
        self.position = position

    def getSelectedPosition(self):
        return self.position

    def setPosition(self, x, y):
        self.bounds = (x, y)

    def setHeight(self, height):
        self.height = height


def window(actions, focus=100):
    class Window:
        def getControl(self, control_id):
            return self.controls[control_id]

        def setFocusId(self, control_id):
            self.cursor = control_id

        def close(self):
            self.closed = True

    def item(label):
        return SimpleNamespace(label=label, setProperty=lambda *_: None)

    src = Path(__file__).resolve().parents[1] / "results_ui.py"
    spec = importlib.util.spec_from_file_location("_test_results_window", src)
    module = importlib.util.module_from_spec(spec)
    with patch.dict("sys.modules", {"xbmcgui": SimpleNamespace(WindowXMLDialog=Window, ListItem=item)}):
        spec.loader.exec_module(module)

    view = module.ResultsWindow()
    view.heading, view.subtitle = "Files", "OK to review"
    view.rows, view.actions = [("First", ""), ("Second", "")], actions
    view.selected, view.focus, view.closed = 1, focus, False
    view.controls = {i: Control(i) for i in (10, 11, 12, 100, 200, 201, 202, 203)}
    view.onInit()
    return view


def press(view, *keys):
    for key in keys:
        if view.closed:
            raise AssertionError("unexpected remote press after the dialog closed")
        control = view.getControl(view.cursor)
        if key == "OK":
            view.onClick(control.id)
        elif key == "Back":
            view.onAction(SimpleNamespace(getId=lambda: 92))
        else:
            dest = control.navigation[key]
            if not dest.visible:
                raise AssertionError("remote target is hidden")
            view.setFocusId(dest.id)


class ResultsWindowNavigation(unittest.TestCase):
    def test_left_returns_to_highlighted_row_for_ok(self):
        view = window([("Filter", "filter"), ("Reports", "reports")])
        press(view, "Right", "Down", "Left", "OK")
        self.assertEqual(view.answer, ("row", 1, 100))
        self.assertTrue(view.closed)
        self.assertFalse(view.getControl(202).visible)

    def test_right_then_up_wraps_to_last_visible_action(self):
        view = window([("Filter", "filter"), ("Reports", "reports")])
        press(view, "Right", "Up", "OK")
        self.assertEqual(view.answer, ("reports", 1, 201))

    def test_no_buttons_keeps_focus_on_list_and_back_exits(self):
        view = window([], focus=203)
        press(view, "Right", "Back")
        self.assertEqual(view.cursor, 100)
        self.assertIsNone(view.answer)
        self.assertTrue(view.closed)
