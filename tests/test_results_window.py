"""Check the dialog's remote targets without starting Kodi."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET


class Control:
    def __init__(self, control_id):
        self.id = control_id
        self.visible = True
        self.navigation = {}
        self.position = -1

    def setLabel(self, label):
        self.label = label

    setText = setLabel

    def setImage(self, image, useCache=True):
        self.image, self.useCache = image, useCache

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

    def setWidth(self, width):
        self.width = width


def window(actions, focus=100, *, file_pane=False, evidence="", columns=(), artwork=(), statuses=()):
    class Window:
        def getControl(self, control_id):
            return self.controls[control_id]

        def setFocusId(self, control_id):
            self.cursor = control_id

        def close(self):
            self.closed = True

    def item(label):
        props = {}
        return SimpleNamespace(label=label, setProperty=props.__setitem__, props=props)

    src = Path(__file__).resolve().parents[1] / "results_ui.py"
    spec = importlib.util.spec_from_file_location("_test_results_window", src)
    module = importlib.util.module_from_spec(spec)
    with patch.dict("sys.modules", {"xbmcgui": SimpleNamespace(WindowXMLDialog=Window, ListItem=item)}):
        spec.loader.exec_module(module)

    view = module.ResultsWindow()
    view.heading, view.subtitle = "Files", "OK to review"
    view.rows, view.actions = [("First", "Folder A", "First"), ("Second", "Folder B", "Second")], actions
    view.selected, view.focus, view.closed = 1, focus, False
    view.file_pane, view.evidence, view.columns = file_pane, evidence, columns
    view.artwork, view.statuses = artwork, statuses
    view.controls = {i: Control(i) for i in (10, 11, 12, 13, 14, 100, 200, 201, 202, 203, 300,
                                             *range(310, 330))}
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
        elif control.id == 100 and key in ("Up", "Down"):
            control.position = (control.position + (1 if key == "Down" else -1)) % len(control.items)
        else:
            dest = control.navigation[key]
            if not dest.visible:
                raise AssertionError("remote target is hidden")
            view.setFocusId(dest.id)


class ResultsWindowNavigation(unittest.TestCase):
    def test_focused_file_properties_drive_the_always_visible_pane(self):
        view = window([("Compare", "compare"), ("Full path", "paths")], file_pane=True,
                      evidence="Same ID in Kodi")
        list_control = view.getControl(100)

        def details():
            return list_control.items[list_control.position].props

        self.assertEqual(details(), {"Detail": "Folder B", "FileName": "Second"})
        self.assertTrue(view.getControl(12).visible)
        self.assertTrue(view.getControl(14).visible)
        self.assertEqual(view.getControl(13).label, "Same ID in Kodi")
        press(view, "Up")
        self.assertEqual(details(), {"Detail": "Folder A", "FileName": "First"})
        press(view, "Right", "Down", "Left")
        self.assertEqual(details(), {"Detail": "Folder A", "FileName": "First"})
        press(view, "Down", "OK")
        self.assertEqual(view.answer, ("row", 1, 100))

        path = Path(__file__).resolve().parents[1] / "resources/skins/Default/1080i/VideoCopyFinderResults.xml"
        layout = ET.parse(path)
        for control, field in ((12, "Detail"), (14, "FileName")):
            textbox = layout.find(f".//control[@id='{control}']")
            self.assertEqual(textbox.findtext("label"), f"$INFO[Container(100).ListItem.Property({field})]")
            self.assertIsNone(textbox.find("autoscroll"))

    def test_compare_view_has_two_columns_and_back_exits(self):
        view = window([("Full paths", "paths"), ("Back", "back")], focus=200,
                      columns=(["Highlighted", "Name A", "80 B"], ["Compared", "Name B", "90 B"]),
                      artwork=("/fixture/cover.jpg", ""), statuses=("Present", "Unverified"))
        self.assertFalse(view.getControl(100).visible)
        self.assertTrue(view.getControl(300).visible)
        self.assertEqual(view.getControl(311).label, "Name A")
        self.assertEqual(view.getControl(321).label, "Name B")
        self.assertEqual(view.getControl(318).label, "Present")
        self.assertEqual(view.getControl(328).label, "Unverified")
        self.assertTrue(view.getControl(319).visible)
        self.assertFalse(view.getControl(319).useCache)
        self.assertEqual(view.getControl(319).image, "/fixture/cover.jpg")
        self.assertFalse(view.getControl(329).visible)
        press(view, "Back")
        self.assertTrue(view.closed)
        self.assertIsNone(view.answer)

    def test_aligned_columns_and_action_column_fit_the_720p_scaled_layout(self):
        path = Path(__file__).resolve().parents[1] / "resources/skins/Default/1080i/VideoCopyFinderResults.xml"
        layout = ET.parse(path)
        for i in range(7):
            left = layout.find(f".//control[@id='{310+i}']")
            right = layout.find(f".//control[@id='{320+i}']")
            self.assertEqual(left.findtext("top"), right.findtext("top"))
            self.assertEqual(left.findtext("font"), right.findtext("font"))
            self.assertEqual(left.findtext("width"), right.findtext("width"))
            lx, rx = (int(control.findtext("left")) for control in (left, right))
            self.assertLessEqual((lx + 800) * 2 / 3, rx * 2 / 3)
            self.assertLess((rx + 800) * 2 / 3, 1280)
            self.assertLessEqual((int(left.findtext("top")) + int(left.findtext("height"))) * 2 / 3, 720)
            self.assertIn(left.findtext("font"), ("font13", "font32"))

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
