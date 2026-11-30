"""Local-only persistent review state and queue. Never serialize API credentials or peers."""
import copy
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

def now():
    return datetime.now(timezone.utc).isoformat()

class Store:
    def __init__(self,path):
        self.path=Path(path)
        self.lock=threading.RLock()
        self.data={"settings":{},"accounts":{},"last_account":None}
        if self.path.exists():
            loaded=json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(loaded,dict) or not isinstance(loaded.get("accounts"),dict):
                raise ValueError("Invalid local state. Keep a backup and repair it before proceeding.")
            self.data.update(loaded)
    def save(self):
        with self.lock:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            tmp=self.path.with_suffix(".tmp")
            with tmp.open("w",encoding="utf-8") as stream:
                json.dump(self.data,stream,ensure_ascii=False,indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp,self.path)
    def settings(self):
        with self.lock:
            return copy.deepcopy(self.data["settings"])
    def set_settings(self,settings):
        with self.lock:
            self.data["settings"]=copy.deepcopy(settings)
            self.save()
    def account(self,account):
        with self.lock:
            return copy.deepcopy(self.data["accounts"].get(str(account),{}))
    def update(self,account,**values):
        with self.lock:
            self.data["accounts"].setdefault(str(account),{}).update(copy.deepcopy(values))
            self.data["last_account"]=str(account)
            self.save()

class Job:
    def __init__(self,store,account):
        self.store=store
        self.account=account
        self.lock=threading.RLock()
        self.items=store.account(account).get("queue",[])
        self._paused=False
        self._stopped=False
        self._retry_ids=None
        for item in self.items:
            if item["status"]=="running":
                item.update(status="uncertain",detail="Previous process ended during a request; verify in Telegram.",updated=now())
        self.persist()
    def persist(self):
        self.store.update(self.account,queue=self.items)
    def prepare(self,rows,action):
        if action not in ("archive","delete"):
            raise ValueError("Invalid action")
        with self.lock:
            history=self.store.account(self.account).get("history",[])
            if self.items:
                history.append({"at":now(),"items":copy.deepcopy(self.items)})
            self.items=[dict(id=str(row["id"]),name=row["name"],action=action,status="pending",detail="",updated=now()) for row in rows]
            self._paused=self._stopped=False
            self._retry_ids=None
            self.store.update(self.account,queue=self.items,history=history)
    def retry_pending(self,ids):
        with self.lock:
            for item in self.items:
                if item["id"] in ids and item["status"] in ("failed","pending"):
                    item.update(status="pending",detail="",updated=now())
            self._paused=self._stopped=False
            self._retry_ids=set(ids)
            self.persist()
    def snapshot(self):
        with self.lock:
            return copy.deepcopy(self.items)
    def get(self,ident):
        return next(item for item in self.snapshot() if item["id"]==ident)
    def take(self):
        with self.lock:
            if self._paused or self._stopped:
                return None
            for item in self.items:
                if item["status"]=="pending" and (self._retry_ids is None or item["id"] in self._retry_ids):
                    item.update(status="running",updated=now())
                    self.persist()
                    return copy.deepcopy(item)
    def finish(self,ident,status,detail):
        with self.lock:
            item=next(x for x in self.items if x["id"]==ident)
            if item["status"]!="running":
                raise ValueError("Not a running item")
            item.update(status=status,detail=detail,updated=now())
            self.persist()
    def skip(self,ids):
        with self.lock:
            changed=set()
            for item in self.items:
                if item["id"] in ids and item["status"]=="pending":
                    item.update(status="skipped",detail="Deselected by user",updated=now())
                    changed.add(item["id"])
            self.persist()
            return changed
    def pause(self,value):
        with self.lock:
            self._paused=value
    def paused(self):
        with self.lock:
            return self._paused
    def stop(self):
        with self.lock:
            self._stopped=True
    def stopped(self):
        with self.lock:
            return self._stopped
