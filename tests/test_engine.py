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

    async def test_user_not_participant_confirmed_absent_reports_already_absent(self):
        other=dict(self.row,id=100,name="Other bot")
        chan=dict(id=-100123,name="Old channel",cat="Canal",allowed=True,peer="chan_peer")
        self.e.client.get_entity.side_effect=[
            SimpleNamespace(id=123,creator=False,broadcast=True),
            SimpleNamespace(id=100,creator=False,bot=True),
        ]
        self.e.client.delete_dialog.side_effect=[
            engine.errors.UserNotParticipantError(request=None),
            None,
        ]
        self.e.client.get_dialogs.return_value=[]
        self.job.prepare([chan,other],"delete")
        with patch.object(engine,"REPORTS",Path(self.tmp.name)),patch.object(engine.asyncio,"sleep",new=AsyncMock()):
            await self.e.run_job(self.job,{"-100123":chan,"100":other},42)
        self.assertEqual(self.e.client.delete_dialog.await_count,2)
        self.assertEqual(self.job.get("-100123")["status"],"already_absent")
        self.assertNotEqual(self.job.get("-100123")["status"],"done")
        self.assertIn(("removed","-100123","already_absent"),self.events)
        self.assertEqual(self.job.get("100")["status"],"done")

    async def test_user_not_participant_still_present_marks_uncertain_and_stops_batch(self):
        other=dict(self.row,id=100,name="Other bot")
        chan=dict(id=-100123,name="Left channel",cat="Canal",allowed=True,peer="chan_peer")
        self.e.client.get_entity.return_value=SimpleNamespace(id=123,creator=False,broadcast=True)
        self.e.client.delete_dialog.side_effect=engine.errors.UserNotParticipantError(request=None)
        self.e.client.get_dialogs.return_value=[SimpleNamespace(id=-100123,entity=SimpleNamespace(id=123,left=True))]
        self.job.prepare([chan,other],"delete")
        with patch.object(engine,"REPORTS",Path(self.tmp.name)),patch.object(engine.asyncio,"sleep",new=AsyncMock()):
            await self.e.run_job(self.job,{"-100123":chan,"100":other},42)
        self.e.client.delete_dialog.assert_awaited_once()
        item=self.job.get("-100123")
        self.assertEqual(item["status"],"uncertain")
        self.assertIn("still present",item["detail"])
        self.assertNotIn(("removed","-100123","already_absent"),self.events)
        self.assertEqual(self.job.get("100")["status"],"pending")

    async def test_user_not_participant_check_failure_marks_uncertain(self):
        chan=dict(id=-100123,name="Unknown channel",cat="Canal",allowed=True,peer="chan_peer")
        self.e.client.get_entity.return_value=SimpleNamespace(id=123,creator=False,broadcast=True)
        self.e.client.delete_dialog.side_effect=engine.errors.UserNotParticipantError(request=None)
        self.e.client.get_dialogs.side_effect=ConnectionError("refresh failed")
        self.job.prepare([chan],"delete")
        with patch.object(engine,"REPORTS",Path(self.tmp.name)),patch.object(engine.asyncio,"sleep",new=AsyncMock()):
            await self.e.run_job(self.job,{"-100123":chan},42)
        item=self.job.get("-100123")
        self.assertEqual(item["status"],"uncertain")
        self.assertIn("read-only refresh failed",item["detail"])

    async def test_bot_block_then_delete_failure_preserves_partial_result(self):
        self.job.prepare([self.row],"delete")
        self.e.client.delete_dialog.side_effect=ConnectionError("lost after block")
        with patch.object(engine,"REPORTS",Path(self.tmp.name)),patch.object(engine.asyncio,"sleep",new=AsyncMock()):
            await self.e.run_job(self.job,{"99":self.row},42)
        item=self.job.get("99")
        self.assertEqual(item["status"],"uncertain")
        self.assertTrue(item["detail"].startswith("Bot blocked; "))
