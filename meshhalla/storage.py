"""Local-only bounded chat history. Never stores channel secrets."""
import json
import os
from pathlib import Path
import secrets
import sqlite3
from .model import conversation_identity, valid_key

def data_dir():
    return Path(os.environ.get("LOCALAPPDATA", Path.home()/".local"/"share")) / "MeshHallaWindows"

def load_settings(path):
    try:
        obj = json.loads(path.read_text("utf-8"))
        if isinstance(obj, dict): return obj
    except (OSError, ValueError): pass
    return {}

def save_settings(path, settings):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    temp.replace(path)

class Archive:
    def __init__(self, directory):
        directory.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(directory/"history.sqlite", timeout=2)
        self.db.execute("""CREATE TABLE IF NOT EXISTS messages (
            radio TEXT NOT NULL, conv TEXT NOT NULL, link TEXT NOT NULL, seq INTEGER NOT NULL,
            at INTEGER NOT NULL, msg TEXT NOT NULL, PRIMARY KEY(radio,conv,link,seq))""")
        self.db.execute("CREATE INDEX IF NOT EXISTS chat ON messages(radio,conv,at)")
        self.db.commit()
        self.cache = {}
        self.link = None

    def attach(self, s, link):
        if s.get("demo") or not valid_key(s.get("selfKey")):
            return
        if self.link != link:
            self.cache.clear()
            self.link = link
        radio = s["selfKey"]
        for conv in s.get("conversations",[]):
            identity = conversation_identity(s, conv)
            if not identity: continue
            conversation = ("channel:"+conv["id"]+":" if conv.get("channel") else "direct:") + identity
            for m in conv.get("messages",[]):
                seq = m.get("nativeSequence",0)
                if not seq: continue
                row = dict(m)
                # Do not archive a queued state as if it were confirmed; a
                # subsequent status from the current link updates this row.
                encoded = json.dumps(row, ensure_ascii=False)
                k = (conversation, seq)
                if self.cache.get(k) != encoded:
                    self.db.execute("""INSERT INTO messages(radio,conv,link,seq,at,msg) VALUES(?,?,?,?,?,?)
                      ON CONFLICT(radio,conv,link,seq) DO UPDATE SET msg=excluded.msg, at=excluded.at""",
                        (radio,conversation,link,seq,row["timestamp"],encoded))
                    self.cache[k] = encoded
            history = self.db.execute("""SELECT link,msg FROM messages WHERE radio=? AND conv=?
                           ORDER BY at DESC, rowid DESC LIMIT 500""",(radio,conversation)).fetchall()
            old = []
            for prev, value in reversed(history):
                if prev == link: continue
                m = json.loads(value)
                if m["mine"] and (m["status"] == 1 or (m["status"] == 2 and not conv.get("channel"))):
                    m["status"] = 5
                m["archived"] = True
                old.append(m)
            conv["history"] = old
        if self.db.in_transaction:
            self.db.execute("""DELETE FROM messages WHERE rowid IN
                (SELECT rowid FROM messages ORDER BY at DESC, rowid DESC LIMIT -1 OFFSET 20000)""")
            self.db.commit()
        if len(self.cache)>30000: self.cache.clear()

    def close(self):
        self.db.close()
