import tempfile
import unittest
from pathlib import Path
from state import Store,Job

class QueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"state.json"
        self.store=Store(self.path)
        self.job=Job(self.store,42)
        self.job.prepare([{"id":"1","name":"A"},{"id":"2","name":"B"}],"delete")
    def test_pending_only(self):
        self.assertEqual(self.job.take()["id"],"1")
        self.assertEqual(self.job.skip({"1","2"}),{"2"})
        self.job.finish("1","done","ok")
        self.assertIsNone(self.job.take())
    def test_pause_stop(self):
        self.job.pause(True)
        self.assertIsNone(self.job.take())
        self.job.pause(False)
        self.job.stop()
        self.assertIsNone(self.job.take())
    def test_reopen_uncertain_and_isolation(self):
        self.job.take()
        restored=Job(Store(self.path),42)
        self.assertEqual(restored.get("1")["status"],"uncertain")
        self.assertEqual(restored.get("2")["status"],"pending")
        self.assertEqual(Job(Store(self.path),99).snapshot(),[])
    def test_settings_round_trip(self):
        self.store.set_settings({"language":"fr","theme":"dark"})
        self.assertEqual(Store(self.path).settings()["language"],"fr")

    def test_retry_keeps_success_and_uncertain_and_unselected_pending(self):
        self.job.prepare([{"id":str(i),"name":str(i)} for i in range(1,6)],"delete")
        for status in ("done","uncertain","failed"):
            item=self.job.take()
            self.job.finish(item["id"],status,"test")
        self.job.retry_pending({"3","4"})
        self.assertEqual(self.job.take()["id"],"3")
        self.job.finish("3","done","ok")
        self.assertEqual(self.job.take()["id"],"4")
        self.job.finish("4","done","ok")
        self.assertIsNone(self.job.take())
        self.assertEqual(self.job.get("1")["status"],"done")
        self.assertEqual(self.job.get("2")["status"],"uncertain")
        self.assertEqual(self.job.get("5")["status"],"pending")
