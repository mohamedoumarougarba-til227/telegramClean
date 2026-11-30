import os
import tempfile
import unittest
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont,QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtCore import QTimer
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
            self.assertIn("Segoe UI",QFontDatabase.families())
            self.app.setFont(QFont("Segoe UI",10))
            w.show();w.mark({"1","2"},True);QTest.qWait(250)
            w.account_label.setText("DEMO / DONNÉES FICTIVES")
            self.app.processEvents()
            self.assertTrue(w.grab().save(str(p/"demo-fr.png")))
            w.language.setCurrentIndex(0);QTest.qWait(200)
            w.account_label.setText("DEMO / FICTIONAL DATA")
            self.assertTrue(w.grab().save(str(p/"demo-dark.png")))
            w.theme.setCurrentIndex(0);QTest.qWait(200)
            w.account_label.setText("DEMO / FICTIONAL DATA")
            self.assertTrue(w.grab().save(str(p/"demo-light.png")))
            w.search.setText("Demo");QTest.qWait(100)
            w.account_label.setText("DEMO / FICTIONAL DATA")
            self.assertTrue(w.grab().save(str(p/"demo-search.png")))
            w.search.clear()
            w.excluded.add("3");w.refresh()
            def capture_dialog(name):
                dialog=self.app.activeModalWidget()
                if dialog is not None:
                    dialog.grab().save(str(p/name))
                    dialog.accept()
            QTimer.singleShot(300,lambda:capture_dialog("demo-exclusions.png"))
            QTimer.singleShot(2000,lambda:self.app.activeModalWidget().reject() if self.app.activeModalWidget() else None)
            w.exclusions()
            self.assertTrue((p/"demo-exclusions.png").is_file())
            w.job.prepare([w.rows["1"],w.rows["2"]],"archive")
            item=w.job.take();w.job.finish(item["id"],"done","Fictional test: archived")
            w.job.take();w.busy="job";w.refresh();w.controls()
            w.status_text("DEMO / FICTIONAL JOB — no Telegram connection")
            w.account_label.setText("DEMO / FICTIONAL DATA")
            self.assertTrue(w.grab().save(str(p/"demo-job.png")))
            w.job.finish("2","failed","Fictional test: connection lost")
            w.busy=None;w.refresh();w.controls()
            QTimer.singleShot(300,lambda:capture_dialog("demo-history.png"))
            QTimer.singleShot(2000,lambda:self.app.activeModalWidget().reject() if self.app.activeModalWidget() else None)
            w.history()
            self.assertTrue((p/"demo-history.png").is_file())

    def test_transport_loss_reenables_scan_without_mutations(self):
        w=self.window
        w.transport=True
        w.events.put(("transport",False))
        w.poll()
        self.assertFalse(w.fresh)
        self.assertTrue(w.scan_btn.isEnabled())
        self.assertFalse(w.delete_btn.isEnabled())

    def test_error_clears_busy(self):
        w=self.window
        from unittest.mock import patch
        w.busy="scan"
        with patch("desktop.QMessageBox.warning"):
            w.events.put(("error","simulated transport failure"))
            w.poll()
        self.assertIsNone(w.busy)
        self.assertTrue(w.scan_btn.isEnabled())

    def test_already_absent_and_uncertain_not_retried_and_distinct_summary(self):
        w=self.window
        from unittest.mock import patch
        w.job.prepare([w.rows["1"],w.rows["2"]],"delete")
        first=w.job.take()
        w.job.finish(first["id"],"already_absent","Already not a member")
        second=w.job.take()
        w.job.finish(second["id"],"uncertain","Still present")
        w.busy="job"
        with patch("desktop.QMessageBox.information"):
            w.events.put(("job_done","report.csv"))
            w.events.put(("done","Batch finished"))
            w.poll()
        self.assertIn("0 successful, 1 already absent, 0 failed, 1 uncertain",w.status.text())
        self.assertNotIn("2",w.uncertain_ids()^set(["2"]))
        w.fresh=True
        with patch("desktop.QMessageBox.information") as info:
            w.retry()
            info.assert_called_once()

    def test_transport_reconnect_lifecycle(self):
        w=self.window
        w.transport=True
        w.events.put(("transport",False))
        w.poll()
        self.assertFalse(w.fresh)
        self.assertTrue(w.scan_btn.isEnabled())
        self.assertFalse(w.delete_btn.isEnabled())
        w.busy="scan"
        w.events.put(("transport",True))
        w.events.put(("rows",[dict(id=1,name="Demo bot",username="demo",cat="Bot",date="2025-01-01",reason="Bloquer puis supprimer",allowed=True,auto=True,archived=False)]))
        w.events.put(("done","1 conversations analysées"))
        w.poll()
        self.assertTrue(w.transport)
        self.assertTrue(w.fresh)
        self.assertIsNone(w.busy)
        self.assertTrue(w.delete_btn.isEnabled())
