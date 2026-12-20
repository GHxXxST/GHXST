"""GHXST self-hosted runtime: local GGUF inference via llama-cpp-python only."""
import base64
import os
import secrets
import sqlite3
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

MODEL_PATH = Path(os.getenv("GHXST_MODEL_PATH", "/var/data/models/ghxst.gguf"))
DB_PATH = Path(os.getenv("GHXST_DB_PATH", "ghxst.db"))
AUTH_USER = os.getenv("GHXST_ACCESS_USERNAME", "")
AUTH_PASS = os.getenv("GHXST_ACCESS_PASSWORD", "")
UNAVAILABLE = ("Install a local GGUF model at GHXST_MODEL_PATH; "
               "no external AI API is configured.")

app = FastAPI(title="GHXST")
_llm = None


def db():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, role TEXT, content TEXT, ts REAL)")
    c.execute("CREATE TABLE IF NOT EXISTS memories (id INTEGER PRIMARY KEY, topic TEXT, lesson TEXT, ts REAL)")
    c.execute("CREATE TABLE IF NOT EXISTS experiments (id INTEGER PRIMARY KEY, topic TEXT, status TEXT, ts REAL)")
    c.commit()
    return c


def get_model():
    global _llm
    if _llm is None:
        try:
            from llama_cpp import Llama
        except ImportError:
            raise HTTPException(503, UNAVAILABLE)
        if not MODEL_PATH.is_file():
            raise HTTPException(503, UNAVAILABLE)
        _llm = Llama(model_path=str(MODEL_PATH), n_ctx=2048, verbose=False)
    return _llm


def generate(prompt: str, max_tokens: int = 256) -> str:
    out = get_model()(prompt, max_tokens=max_tokens, temperature=0.7, stop=["User:", "\nUser"])
    return out["choices"][0]["text"].strip()


class Body(BaseModel):
    message: str = ""
    topic: str = ""


@app.middleware("http")
async def basic_auth(request: Request, call_next):
    if AUTH_USER and AUTH_PASS and not request.url.path.startswith("/health"):
        hdr = request.headers.get("authorization", "")
        ok = False
        if hdr.startswith("Basic "):
            try:
                user, _, pwd = base64.b64decode(hdr[6:]).decode()
                ok = secrets.compare_digest(user, AUTH_USER) and secrets.compare_digest(pwd, AUTH_PASS)
            except Exception:
                pass
        if not ok:
            return JSONResponse({"detail": "Unauthorized"}, 401, {"WWW-Authenticate": 'Basic realm="GHXST"'})
    return await call_next(request)


@app.get("/health")
def health():
    return {"status": "ok", "model_path": str(MODEL_PATH), "model_configured": MODEL_PATH.is_file()}


@app.get("/api/status")
def status():
    c = db()
    n = lambda t: c.execute(f"SELECT COUNT(*) n FROM {t}").fetchone()["n"]
    return {"app": "GHXST", "model": str(MODEL_PATH), "model_ready": MODEL_PATH.is_file(),
            "messages": n("messages"), "memories": n("memories"), "experiments": n("experiments")}


@app.post("/api/chat")
def chat(body: Body):
    c = db()
    c.execute("INSERT INTO messages (role, content, ts) VALUES ('user', ?, ?)", (body.message, time.time()))
    reply = generate(f"You are GHXST, a concise self-hosted assistant.\nUser: {body.message}\nGHXST:")
    c.execute("INSERT INTO messages (role, content, ts) VALUES ('assistant', ?, ?)", (reply, time.time()))
    c.commit()
    return {"reply": reply}


@app.get("/api/memory")
def memory_list():
    c = db()
    return [dict(r) for r in c.execute("SELECT id, topic, lesson, ts FROM memories ORDER BY id DESC LIMIT 50")]


@app.post("/api/memory")
def memory_add(body: Body):
    c = db()
    c.execute("INSERT INTO memories (topic, lesson, ts) VALUES (?, ?, ?)", (body.topic or "note", body.message, time.time()))
    c.commit()
    return {"stored": True}


@app.post("/api/learn")
def learn(body: Body):
    c = db()
    c.execute("INSERT INTO experiments (topic, status, ts) VALUES (?, 'running', ?)", (body.topic, time.time()))
    c.commit()
    teacher = generate(f"Teach concisely about: {body.topic}")
    skeptic = generate(f"Critique this lesson for errors and gaps:\n{teacher}")
    lesson = generate(f"Write one concise corrected lesson about '{body.topic}' using this critique:\n{skeptic}")
    c.execute("INSERT INTO memories (topic, lesson, ts) VALUES (?, ?, ?)", (body.topic, lesson, time.time()))
    c.execute("UPDATE experiments SET status = 'reviewed' WHERE topic = ? AND status = 'running'", (body.topic,))
    c.commit()
    return {"topic": body.topic, "teacher": teacher, "skeptic": skeptic, "lesson": lesson}


@app.post("/v1/chat/completions")
async def openai_compat(request: Request):
    data = await request.json()
    prompt = "\n".join(f"{m.get('role', 'user')}: {m.get('content', '')}" for m in data.get("messages") or [])
    text = generate(f"You are GHXST, a concise self-hosted assistant.\n{prompt}\nassistant:")
    return {"id": "ghxst-local", "object": "chat.completion", "model": "ghxst-local",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}


PAGE = """
\u003c!doctype html\u003e
\u003chtml lang='en'\u003e
\u003chead\u003e
\u003cmeta charset='utf-8'\u003e
\u003cmeta name='viewport' content='width=device-width, initial-scale=1'\u003e
\u003ctitle\u003eGHXST\u003c/title\u003e
\u003cstyle\u003e
body{margin:0;font-family:system-ui,sans-serif;background:#0d1117;color:#e6edf3}
.wrap{max-width:860px;margin:0 auto;padding:16px}
h1{font-size:1.3rem;margin:8px 0}
.tabs{display:flex;gap:8px;margin:10px 0}
.tabs button{background:#161b22;color:#e6edf3;border:1px solid #30363d;border-radius:6px;padding:6px 14px;cursor:pointer}
.tabs button.on{background:#1f6feb;border-color:#1f6feb}
#log{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:10px;height:38vh;overflow-y:auto}
.msg{margin:6px 0;padding:8px 10px;border-radius:8px;max-width:85%}
.user{background:#1f6feb;margin-left:auto}
.bot{background:#21262d}
.row{display:flex;gap:8px;margin-top:10px}
input{flex:1;background:#0d1117;color:#e6edf3;border:1px solid #30363d;border-radius:6px;padding:10px}
.act{background:#238636;color:#fff;border:0;border-radius:6px;padding:10px 14px;cursor:pointer}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:10px 0}
.card{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:12px}
.card b{display:block;font-size:1.2rem}
.hidden{display:none}
#lesson{white-space:pre-wrap;background:#161b22;border:1px solid #30363d;border-radius:8px;padding:10px;margin-top:10px}
@media(max-width:600px){.wrap{padding:8px}}
\u003c/style\u003e
\u003c/head\u003e
\u003cbody\u003e\u003cdiv class='wrap'\u003e
\u003ch1\u003eGHXST - self-hosted local AI\u003c/h1\u003e
\u003cdiv class='tabs'\u003e\u003cbutton id='tabChat' class='on' onclick="show('chat')"\u003eChat\u003c/button\u003e\u003cbutton id='tabLab' onclick="show('lab')"\u003eGrowth Lab\u003c/button\u003e\u003c/div\u003e
\u003csection id='chat'\u003e
\u003cdiv id='log'\u003e\u003c/div\u003e
\u003cdiv class='row'\u003e\u003cinput id='msg' placeholder='Message GHXST...'\u003e\u003cbutton class='act' onclick='sendChat()'\u003eSend\u003c/button\u003e\u003c/div\u003e
\u003c/section\u003e
\u003csection id='lab' class='hidden'\u003e
\u003cdiv class='cards'\u003e
\u003cdiv class='card'\u003eModel\u003cb id='cModel'\u003e-\u003c/b\u003e\u003c/div\u003e
\u003cdiv class='card'\u003eMessages\u003cb id='cMsg'\u003e-\u003c/b\u003e\u003c/div\u003e
\u003cdiv class='card'\u003eMemories\u003cb id='cMem'\u003e-\u003c/b\u003e\u003c/div\u003e
\u003cdiv class='card'\u003eExperiments\u003cb id='cExp'\u003e-\u003c/b\u003e\u003c/div\u003e
\u003c/div\u003e
\u003cdiv class='row'\u003e\u003cinput id='topic' placeholder='Topic to learn...'\u003e\u003cbutton class='act' onclick='runLearn()'\u003eRun learning cycle\u003c/button\u003e\u003c/div\u003e
\u003cdiv id='lesson'\u003e\u003c/div\u003e
\u003ch3\u003eMemories\u003c/h3\u003e\u003cul id='memList'\u003e\u003c/ul\u003e
\u003c/section\u003e
\u003c/div\u003e
\u003cscript\u003e
function show(t){document.getElementById('chat').className=t=='chat'?'':'hidden';document.getElementById('lab').className=t=='lab'?'':'hidden';document.getElementById('tabChat').className=t=='chat'?'on':'';document.getElementById('tabLab').className=t=='lab'?'on':'';if(t=='lab'){loadStatus();loadMemory();}}
function addMsg(r,x){var d=document.createElement('div');d.className='msg '+r;d.textContent=x;var l=document.getElementById('log');l.appendChild(d);l.scrollTop=l.scrollHeight;}
async function api(p,b){var o=b?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}:{};var r=await fetch(p,o);if(r.status==401){location.reload();return null;}return r.json();}
async function sendChat(){var m=document.getElementById('msg');var x=m.value;if(!x)return;m.value='';addMsg('user',x);var d=await api('/api/chat',{message:x});if(d)addMsg('bot',d.reply);else addMsg('bot','(error)');}
async function runLearn(){var t=document.getElementById('topic').value;if(!t)return;var out=document.getElementById('lesson');out.textContent='Running learning cycle...';var d=await api('/api/learn',{topic:t});if(d){out.textContent=d.lesson;loadStatus();loadMemory();}else{out.textContent='(error)';}}
async function loadStatus(){var d=await api('/api/status');if(!d)return;document.getElementById('cModel').textContent=d.model_ready?'ready':'missing';document.getElementById('cMsg').textContent=d.messages;document.getElementById('cMem').textContent=d.memories;document.getElementById('cExp').textContent=d.experiments;}
async function loadMemory(){var d=await api('/api/memory');if(!d)return;var u=document.getElementById('memList');u.innerHTML='';d.forEach(function(m){var li=document.createElement('li');li.textContent=m.topic+': '+m.lesson;u.appendChild(li);});}
document.getElementById('msg').addEventListener('keydown',function(e){if(e.key=='Enter')sendChat();});
\u003c/script\u003e
\u003c/body\u003e\u003c/html\u003e
"""


@app.get("/", response_class=HTMLResponse)
def index():
    return PAGE
