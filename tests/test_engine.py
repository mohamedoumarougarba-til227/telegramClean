import asyncio
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
import engine
from state import Store,Job

class EngineTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/"state.json")
        self.job=Job(self.store,42)
        self.events=[]
        self.e=engine.Engine.__new__(engine.Engine)
        self.e.post=lambda *a:self.events.append(a)
        self.e.stop=threading.Event()
        self.e.client=AsyncMock()
        self.e.client.get_me.return_value=SimpleNamespace(id=42)
        self.e.client.get_entity.return_value=SimpleNamespace(id=99,creator=False,bot=True)
        self.row=dict(id=99,name="Demo bot",cat="Bot",allowed=True,peer="peer")
    async def test_archive_never_deletes_or_blocks(self):
        self.job.prepare([self.row],"archive")
        with patch.object(engine,"REPORTS",Path(self.tmp.name)),patch.object(engine.asyncio,"sleep",new=AsyncMock()):
            await self.e.run_job(self.job,{"99":self.row},42)
        self.e.client.edit_folder.assert_awaited_once_with("peer",folder=1)
        self.e.client.delete_dialog.assert_not_awaited()
        self.e.client.assert_not_awaited()
        self.assertEqual(self.job.get("99")["status"],"done")
    async def test_protected_never_mutates(self):
        self.job.prepare([self.row],"delete")
        self.e.client.get_entity.return_value=SimpleNamespace(id=99,creator=True,bot=True)
        with patch.object(engine,"REPORTS",Path(self.tmp.name)),patch.object(engine.asyncio,"sleep",new=AsyncMock()):
            await self.e.run_job(self.job,{"99":self.row},42)
        self.e.client.delete_dialog.assert_not_awaited()
        self.e.client.assert_not_awaited()
        self.assertEqual(self.job.get("99")["status"],"failed")
    async def test_transport_failure_is_uncertain(self):
        self.job.prepare([self.row],"archive")
        self.e.client.edit_folder.side_effect=TimeoutError("connection lost")
        with patch.object(engine,"REPORTS",Path(self.tmp.name)),patch.object(engine.asyncio,"sleep",new=AsyncMock()):
            await self.e.run_job(self.job,{"99":self.row},42)
        self.assertEqual(self.job.get("99")["status"],"uncertain")
