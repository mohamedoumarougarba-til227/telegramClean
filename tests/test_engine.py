import asyncio
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock,Mock,patch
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
        self.e.client.is_connected=Mock(return_value=True)
        self.e.client.is_user_authorized.return_value=True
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

    async def test_scan_reconnects_same_session(self):
        self.e.client.is_connected.side_effect=[False,True]
        self.e.client.get_dialogs.return_value=[]
        await self.e.scan_async(42,3,False,set(),False)
        self.e.client.connect.assert_awaited_once()
        self.assertIn(("rows",[]),self.events)

    async def test_ambiguous_request_stops_batch_without_replay(self):
        other=dict(self.row,id=100,name="Other bot")
        self.job.prepare([self.row,other],"archive")
        self.e.client.edit_folder.side_effect=ConnectionError("lost")
        with patch.object(engine,"REPORTS",Path(self.tmp.name)):
            await self.e.run_job(self.job,{"99":self.row,"100":other},42)
        self.e.client.edit_folder.assert_awaited_once()
        self.assertEqual(self.job.get("99")["status"],"uncertain")
        self.assertEqual(self.job.get("100")["status"],"pending")

    async def test_shutdown_invokes_disconnect_inside_loop(self):
        self.e.active=None
        expected=asyncio.get_running_loop()
        async def disconnect():
            self.assertIs(asyncio.get_running_loop(),expected)
        self.e.client.disconnect.side_effect=disconnect
        await self.e.shutdown()
        self.assertIsNone(self.e.client)
