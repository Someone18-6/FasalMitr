"""SQLite persistence. Conversations belong to an anonymous per-browser `owner` id (sent by the frontend as X-Client-Id), so one farmer's history is never listed to,
or readable by, another browser. There are no accounts: this is isolation between devices, not authentication."""
import json, os, re, sqlite3, threading, uuid, datetime as dt
from contextlib import contextmanager
PATH = os.getenv("DB_PATH", "/data/annadata.db")
ANON = "anonymous"                       # callers that send no id (curl, scripts, legacy rows) share this bucket
_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_ready: set = set(); _ready_lock = threading.Lock()

def valid_owner(v) -> bool: return bool(v) and bool(_ID.match(v))

def _init(c):
    c.executescript("""CREATE TABLE IF NOT EXISTS conversations(id TEXT PRIMARY KEY, lang TEXT, asked INTEGER DEFAULT 0, created TEXT, updated TEXT);
    CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, conv_id TEXT, role TEXT, text TEXT, lang TEXT, ts TEXT);""")
    cols = {r[1] for r in c.execute("PRAGMA table_info(conversations)")}
    if "context" not in cols: c.execute("ALTER TABLE conversations ADD COLUMN context TEXT")   # remembered crop/symptoms per conversation
    if "owner" not in cols: c.execute("ALTER TABLE conversations ADD COLUMN owner TEXT")
    c.execute("CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conv_id, id)"); c.execute("CREATE INDEX IF NOT EXISTS idx_conv_owner ON conversations(owner, updated)")
    c.commit()

def conn():
    """Open a connection (schema created once per process and path). Prefer `session()`, which always closes it."""
    os.makedirs(os.path.dirname(PATH) or ".", exist_ok=True)
    c = sqlite3.connect(PATH, timeout=15); c.row_factory = sqlite3.Row
    with _ready_lock:
        if PATH not in _ready:
            try: c.execute("PRAGMA journal_mode=WAL")      # readers no longer block the single writer ("database is locked" under concurrent requests)
            except sqlite3.DatabaseError: pass
            _init(c); _ready.add(PATH)
    return c

@contextmanager
def session():
    c = conn()
    try: yield c
    finally: c.close()

def now(): return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"
def _o(owner): return owner if valid_owner(owner) else ANON

def get_or_create(c, cid, lang, owner=None):
    """An id that belongs to another owner is treated as unknown (a NEW conversation is created): its existence is not revealed."""
    owner = _o(owner)
    row = c.execute("SELECT * FROM conversations WHERE id=? AND COALESCE(owner,?)=?", (cid, ANON, owner)).fetchone() if cid else None
    if row: return row
    cid = uuid.uuid4().hex
    c.execute("INSERT INTO conversations(id,lang,asked,created,updated,owner) VALUES(?,?,?,?,?,?)", (cid, lang, 0, now(), now(), owner))
    return c.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()

def add(c, cid, role, text, lang):
    c.execute("INSERT INTO messages(conv_id,role,text,lang,ts) VALUES(?,?,?,?,?)", (cid, role, text, lang, now()))
    c.execute("UPDATE conversations SET updated=? WHERE id=?", (now(), cid))

def history(c, cid, limit=40):
    """The most recent `limit` messages, oldest first (bounded: a very long conversation no longer grows every request)."""
    rows = c.execute("SELECT role,text FROM messages WHERE conv_id=? ORDER BY id DESC LIMIT ?", (cid, limit)).fetchall()
    return [(r["role"], r["text"]) for r in reversed(rows)]

def list_conversations(c, owner=None):
    return [dict(r) for r in c.execute("""SELECT c.id,c.lang,c.updated,(SELECT text FROM messages m WHERE m.conv_id=c.id AND role='user' ORDER BY id LIMIT 1) AS preview
        FROM conversations c WHERE COALESCE(c.owner,?)=? AND EXISTS(SELECT 1 FROM messages m WHERE m.conv_id=c.id) ORDER BY c.updated DESC""", (ANON, _o(owner))).fetchall()]

def get_conversation(c, cid, owner=None):
    conv = c.execute("SELECT * FROM conversations WHERE id=? AND COALESCE(owner,?)=?", (cid, ANON, _o(owner))).fetchone()
    if not conv: return None
    msgs = c.execute("SELECT role,text,lang,ts FROM messages WHERE conv_id=? ORDER BY id", (cid,)).fetchall()
    d = dict(conv); d.pop("owner", None); return {**d, "messages": [dict(m) for m in msgs]}

def delete_conversation(c, cid, owner=None) -> bool:
    if not c.execute("SELECT 1 FROM conversations WHERE id=? AND COALESCE(owner,?)=?", (cid, ANON, _o(owner))).fetchone(): return False
    c.execute("DELETE FROM messages WHERE conv_id=?", (cid,)); c.execute("DELETE FROM conversations WHERE id=?", (cid,)); c.commit(); return True

def get_context(row) -> dict:
    try: return json.loads(row["context"] or "{}")
    except (KeyError, ValueError): return {}

def set_context(c, cid, ctx: dict):
    c.execute("UPDATE conversations SET context=? WHERE id=?", (json.dumps(ctx, ensure_ascii=False), cid))
