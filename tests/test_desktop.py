import os
import tempfile
import unittest
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

from PySide6.QtWidgets import QApplication
from desktop import Window
from state import Store,Job

class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.tmp.name)/"review.json")
        self.window=Window(self.store)
        self.window.account=42
        self.window.job=Job(self.store,42)
        self.window.rows={
            "1":dict(id=1,name="Demo bot",username="demo",cat="Bot",date="2025-01-01",reason="Bloquer puis supprimer",allowed=True,auto=True,archived=False),
            "2":dict(id=2,name="Example group",username="",cat="Groupe",date="2025-02-02",reason="Dernier message ancien",allowed=True,auto=True,archived=False),
            "3":dict(id=3,name="Protected",username="",cat="Protégé",date="2025-02-02",reason="Conversation conservée",allowed=False,auto=False,archived=False)}
        self.window.fresh=True;self.window.refresh();self.window.controls()
    def tearDown(self):
        self.window.close_requested=True
        self.window.close()
        from PySide6.QtTest import QTest
        for _ in range(100):
            if self.window.allow_close:break
            QTest.qWait(100)
        self.assertTrue(self.window.allow_close)
        self.window.timer.stop()
        self.window.deleteLater()
        self.app.processEvents()
        self.tmp.cleanup()
    def test_selection_survives_search_and_exclusions(self):
        w=self.window
        w.mark({"1","2","3"},True)
        self.assertEqual(w.selected,{"1","2"})
        w.search.setText("Demo")
        self.assertEqual(w.visible(),{"1"})
        self.assertEqual(w.selected,{"1","2"})
        w.excluded.add("2");w.selected.discard("2");w.persist_review()
        self.assertEqual(self.store.account(42)["excluded"],["2"])
        w.search.clear()
        self.assertEqual(w.selected,{"1"})
    def test_pending_only_during_job(self):
        w=self.window
        w.job.prepare([w.rows["1"],w.rows["2"]],"delete")
        w.selected={"1","2"};w.busy="job"
        w.job.take()
        w.mark({"1","2"},False)
        self.assertEqual(w.selected,{"1"})
        self.assertEqual(w.job.get("2")["status"],"skipped")
        w.job.finish("1","done","test")
        w.busy=None
    def test_language_theme_and_demo_capture(self):
        w=self.window
        w.language.setCurrentIndex(1);w.theme.setCurrentIndex(1)
        self.assertEqual(self.store.settings()["language"],"fr")
        self.assertEqual(self.store.settings()["theme"],"dark")
        self.assertEqual(w.scan_btn.text(),"Analyser / actualiser")
        target=os.environ.get("DEMO_SCREENSHOTS")
        if target:
            p=Path(target);p.mkdir(parents=True,exist_ok=True)
            w.account_label.setText("DEMO / NO CONNECTION")
            w.show();self.app.processEvents()
            self.assertTrue(w.grab().save(str(p/"demo-dark.png")))
            w.theme.setCurrentIndex(0);w.language.setCurrentIndex(0)
            w.account_label.setText("DEMO / NO CONNECTION")
            self.app.processEvents()
            self.assertTrue(w.grab().save(str(p/"demo-light.png")))
