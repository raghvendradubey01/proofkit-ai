import json, os, re, sqlite3
from pathlib import Path
from typing import Literal
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
load_dotenv(Path(__file__).with_name(".env"))
DB_PATH=os.getenv("DATABASE_PATH", "/tmp/proofkit.db" if os.getenv("VERCEL") else str(Path(__file__).with_name("proofkit.db")))
app=FastAPI(title="ProofKit AI API",version="0.1.0")
app.add_middleware(CORSMiddleware,allow_origins=["*"],allow_methods=["*"],allow_headers=["*"])
def db():
 c=sqlite3.connect(DB_PATH);c.row_factory=sqlite3.Row;return c
def init_db():
 with db() as c:
  c.executescript("""CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,requirements TEXT NOT NULL,summary TEXT NOT NULL DEFAULT '');
  CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL,title TEXT NOT NULL,description TEXT NOT NULL,priority TEXT NOT NULL,acceptance_criteria TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'todo',verification_status TEXT NOT NULL DEFAULT 'unverified');
  CREATE TABLE IF NOT EXISTS evidence(id INTEGER PRIMARY KEY AUTOINCREMENT,task_id INTEGER NOT NULL,method TEXT NOT NULL,result TEXT NOT NULL,evidence TEXT NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);""")
init_db()
class Analyze(BaseModel):
 project_name:str=Field(min_length=1,max_length=120)
 requirements:str=Field(min_length=20,max_length=12000)
class ProjectIn(BaseModel):
 name:str=Field(min_length=1,max_length=120)
 requirements:str
 analysis:dict
class TaskIn(BaseModel): status:Literal["todo","in_progress","done"]
class VerifyIn(BaseModel):
 method:Literal["manual"]="manual"
 result:Literal["pass","fail"]
 evidence:str=Field(min_length=3,max_length=2000)
def fallback(text):
 lines=[x.strip(" •-\t") for x in re.split(r"(?<=[.!?])\s+|\n+",text) if len(x.strip())>12][:6] or [text[:150]]
 return [{"title":s[:65].rstrip(" ."),"description":s,"priority":"high" if i==0 else "medium" if i<4 else "low","acceptance_criteria":[f"Demonstrate this requirement: {s[:120]}","Record a manual test result and evidence note"]} for i,s in enumerate(lines)]
def gemini(name,requirements):
 key=os.getenv("GEMINI_API_KEY")
 if not key:return {"summary":f"Plan for {name}; local fallback used because Gemini API key is not configured.","features":fallback(requirements)}
 import urllib.request
 model=os.getenv("GEMINI_MODEL","gemini-2.5-flash")
 prompt=f'Return ONLY JSON with summary and features (3-6 objects: title,description,priority high/medium/low,acceptance_criteria array). Project: {name}. Requirements: {requirements}'
 url=f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
 req=urllib.request.Request(url,data=json.dumps({"contents":[{"parts":[{"text":prompt}]}],"generationConfig":{"responseMimeType":"application/json"}}).encode(),headers={"Content-Type":"application/json"})
 try:
  with urllib.request.urlopen(req,timeout=25) as res:data=json.loads(res.read())
  parsed=json.loads(data["candidates"][0]["content"]["parts"][0]["text"])
  if not parsed.get("features"):raise ValueError("No features returned")
  return {"summary":str(parsed.get("summary","")),"features":parsed["features"][:8]}
 except Exception as e:raise HTTPException(status_code=502,detail=f"Gemini analysis failed: {e}")
@app.get("/api/health")
def health():return {"status":"ok","service":"ProofKit AI API"}
@app.post("/api/analyze")
def analyze(b:Analyze):return gemini(b.project_name,b.requirements)
@app.post("/api/projects")
def create(b:ProjectIn):
 features=b.analysis.get("features",[])
 if not isinstance(features,list) or not features:raise HTTPException(422,"At least one feature is required")
 with db() as c:
  cur=c.execute("INSERT INTO projects(name,requirements,summary) VALUES(?,?,?)",(b.name,b.requirements,str(b.analysis.get("summary",""))));pid=cur.lastrowid
  for f in features:
   p=f.get("priority","medium");p=p if p in ("high","medium","low") else "medium"
   c.execute("INSERT INTO tasks(project_id,title,description,priority,acceptance_criteria) VALUES(?,?,?,?,?)",(pid,str(f.get("title","Untitled"))[:160],str(f.get("description","")),p,json.dumps(f.get("acceptance_criteria",[]))))
 return {"id":pid,"name":b.name,"status":"created"}
@app.get("/api/projects/{pid}")
def get_project(pid:int):
 with db() as c:
  p=c.execute("SELECT * FROM projects WHERE id=?",(pid,)).fetchone()
  if not p:raise HTTPException(404,"Project not found")
  tasks=c.execute("SELECT * FROM tasks WHERE project_id=? ORDER BY id",(pid,)).fetchall();out=[]
  for t in tasks:
   item=dict(t);item["acceptance_criteria"]=json.loads(item["acceptance_criteria"])
   ev=c.execute("SELECT result,evidence FROM evidence WHERE task_id=? ORDER BY id DESC LIMIT 1",(t["id"],)).fetchone()
   item["result"]=ev["result"] if ev else None;item["evidence"]=ev["evidence"] if ev else None;out.append(item)
 return {**dict(p),"tasks":out}
@app.patch("/api/tasks/{tid}")
def update_task(tid:int,b:TaskIn):
 with db() as c:
  cur=c.execute("UPDATE tasks SET status=? WHERE id=?",(b.status,tid))
  if not cur.rowcount:raise HTTPException(404,"Task not found")
 return {"id":tid,"status":b.status}
@app.post("/api/tasks/{tid}/verify")
def verify(tid:int,b:VerifyIn):
 with db() as c:
  if not c.execute("SELECT id FROM tasks WHERE id=?",(tid,)).fetchone():raise HTTPException(404,"Task not found")
  c.execute("INSERT INTO evidence(task_id,method,result,evidence) VALUES(?,?,?,?)",(tid,b.method,b.result,b.evidence.strip()))
  state="verified" if b.result=="pass" and b.evidence.strip() else "failed"
  c.execute("UPDATE tasks SET verification_status=? WHERE id=?",(state,tid))
 return {"id":tid,"verification_status":state}
@app.get("/api/projects/{pid}/report")
def report(pid:int):
 with db() as c:
  p=c.execute("SELECT * FROM projects WHERE id=?",(pid,)).fetchone()
  if not p:raise HTTPException(404,"Project not found")
  tasks=c.execute("SELECT * FROM tasks WHERE project_id=?",(pid,)).fetchall()
 total=len(tasks);verified=sum(t["verification_status"]=="verified" for t in tasks);failed=sum(t["verification_status"]=="failed" for t in tasks);unverified=total-verified-failed
 draft=f"# {p['name']}\n\n{p['summary']}\n\n## Verification\n- Total: {total}\n- Verified: {verified}\n- Unverified: {unverified}\n- Failed: {failed}\n"
 return {"project_name":p["name"],"total_tasks":total,"verified":verified,"unverified":unverified,"failed":failed,"readme_draft":draft,"demo_steps":["Paste requirements and analyze them.","Review the extracted features.","Create the task board.","Mark a task Done; it remains Unverified.","Record a passing test with evidence to make it Verified.","Record a failing test to show Failed.","Generate the report."]}
