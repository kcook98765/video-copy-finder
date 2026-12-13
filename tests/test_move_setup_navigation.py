"""Keep holding-folder configuration scoped to the read-only move workflow."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from folder_inspection import folder_path
from review_ui import ReadOnlyReview
from tests.test_results_navigation import load_app


class MoveSetupNavigation(TestCase):
    def make_ui(self, answers):
        options=[]
        def select(title, subtitle, rows, actions, **kwargs):
            options.append({k for _,k in actions})
            return next(answers)
        progress=SimpleNamespace(create=Mock(),close=Mock(),iscanceled=lambda:False)
        ui=ReadOnlyReview(SimpleNamespace(ok=Mock(),textviewer=Mock()),str,select,
                          lambda:progress,object(),lambda:())
        return ui,options

    def preview(self, operation, ui, blockers=()):
        inputs=dict(matched_bytes=True,scan_complete=True,scan_signature=None,
                    shared=False,reference=None,media_roots=())
        with patch('review_ui.plan_dry_run', return_value=SimpleNamespace(blockers=blockers)) as plan, \
                patch('review_ui.render_summary', return_value="fixture"):
            ui._review_plan(operation,"/media/Film.mkv",inputs)
        return plan.call_count

    def test_move_can_adjust_a_current_mapping_without_a_rescan_on_back(self):
        ui,options=self.make_ui(iter([('setup',0,202),None]))
        ui.setup=Mock(return_value=False)
        self.assertEqual(self.preview('move',ui),1)
        ui.setup.assert_called_once()
        self.assertIn('setup',options[0])

    def test_move_refreshes_plan_after_a_mapping_change_only(self):
        ui,options=self.make_ui(iter([('setup',0,202),None]))
        ui.setup=Mock(return_value=True)
        self.assertEqual(self.preview('move',ui,blockers=(32258,)),2)
        self.assertEqual(len(options),2)

    def test_delete_and_unsafe_move_do_not_expose_dry_run_destinations(self):
        for op,blocks in [('delete',()),('move',(32252,)),('move',(32255,)),('move',(32261,))]:
            with self.subTest(op=op, blocks=blocks):
                ui,options=self.make_ui(iter([None]))
                self.preview(op,ui,blockers=blocks)
                self.assertNotIn('setup',options[0])

    def test_mapping_manager_reports_in_memory_removal_and_nothing_else(self):
        ui,_=self.make_ui(iter([]))
        ui.tr=lambda k:{32128:'{} → {}',32129:'Forget {}?'}.get(k,str(k))
        ui.mappings=[(folder_path('/media'),folder_path('/holding'))]
        ui.dialog.select=Mock(side_effect=[1,-1])
        ui.dialog.yesno=Mock(return_value=True)
        self.assertTrue(ui.setup())
        self.assertEqual(ui.mappings,[])
        ui.dialog.select=Mock(return_value=-1)
        self.assertFalse(ui.setup())
