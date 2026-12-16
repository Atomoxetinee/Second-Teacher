"""Regression for immediate navigation and interrupted screen fades."""
import unittest
from test_qt_shell import QApplication
if QApplication:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from trainer_qt import Desktop, DATA, init_font, load_dataset, load_voice


@unittest.skipUnless(QApplication, "PySide6-Essentials отсутствует")
class TransitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        init_font()

    def setUp(self):
        self.window = Desktop(load_dataset(DATA),load_voice(DATA/"chomik_phrases.json"))
        self.window.resize(1536,960)
        self.window.show()
        self.page = self.window.studio
        QTest.qWait(20)

    def tearDown(self):
        self.page.show_home()
        self.window.close()
        self.window.deleteLater()
        QTest.qWait(15)

    def click_at_child_center(self, key):
        widget = self.page.controls[key]
        vp = self.window.viewport()
        # Real hit-testing, not a direct call to the button signal.
        point = widget.mapTo(vp, widget.rect().center())
        target = vp.childAt(point)
        self.assertIs(widget,target)
        QTest.mouseClick(target, Qt.MouseButton.LeftButton)

    def test_quick_navigation_keeps_focus_without_overlay_intercept(self):
        self.click_at_child_center("unit0")
        self.assertEqual(self.page.stage,"module")
        self.assertTrue(self.window.fade.isVisible())
        self.click_at_child_center("mode0")
        self.assertEqual(self.page.stage,"study")
        self.click_at_child_center("dict")
        self.assertEqual(self.page.stage,"quiz")
        answer = self.page.controls["answer"]
        self.assertTrue(answer.hasFocus())
        QTest.keyClicks(answer,"dog")
        for _ in range(25):
            if not self.window.fade.isVisible():
                break
            QTest.qWait(25)
        self.assertFalse(self.window.fade.isVisible())
        self.assertEqual(answer.text(),"dog")
        self.assertEqual(self.page.quiz.processed,0)

    def fill_result(self, correct, wrong, early=False):
        for i in range(correct+wrong):
            q=self.page.quiz
            q.submit(q.current.en if i<correct else "not it")
        if early:
            self.page.quiz.finish_early()
        self.page.publish_results()

    def test_perfect_after_partial_retry_does_not_claim_all_errors_corrected(self):
        self.page.show_module(self.page.book.modules[0])
        self.page.new_quiz(quick=True)
        self.fill_result(2,4)
        self.page.controls["retry"].click()
        self.fill_result(1,1,early=True)
        self.assertEqual(self.page.quiz.processed,2)
        self.page.controls["retry"].click()
        self.fill_result(1,0)
        self.assertEqual(self.page.result_event,"all_correct")
        self.assertNotEqual(self.page.finale.kind,"corrections")
        self.assertFalse(self.page.correction_chain_complete)

    def test_first_partial_dictation_does_not_taint_perfect_retry(self):
        self.page.show_module(self.page.book.modules[0])
        self.page.new_quiz(quick=True)
        self.fill_result(1,1,early=True)
        self.page.controls["retry"].click()
        self.fill_result(1,0)
        self.assertEqual(self.page.result_event,"corrections_success")
        self.assertEqual(self.page.finale.kind,"corrections")

    def test_short_result_table_does_not_leave_full_height_blank_card(self):
        self.page.show_module(self.page.book.modules[0])
        self.page.new_quiz(quick=True)
        self.fill_result(1,0,early=True)
        table_y, table_h, actions_y = self.page.results_geometry()
        self.assertEqual(table_h,103)
        self.assertGreater(actions_y, table_y+table_h)
        self.assertLess(actions_y, self.page.h-170)
        self.page.controls["new"].click()
        self.fill_result(6,0)
        self.assertGreater(self.page.results_geometry()[1],table_h+100)
