import os, secrets, sqlite3, uuid
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Form, Depends, HTTPException, Request
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.responses import FileResponse, HTMLResponse
from datetime import datetime, timezone
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
root=Path(os.getenv('DATA_DIR','data')); root.mkdir(parents=True,exist_ok=True)
password=os.environ['INBOX_PASSWORD']; auth=HTTPBasic(auto_error=False)
token=os.getenv("INBOX_TOKEN", "")
def guard(c:HTTPBasicCredentials=Depends(auth)):
 if not (c and secrets.compare_digest(c.username.encode(),b'codex') and secrets.compare_digest(c.password.encode(),password.encode())): raise HTTPException(401,headers={'WWW-Authenticate':'Basic'})
def read_guard(request:Request,c:HTTPBasicCredentials=Depends(auth)):
 supplied=request.headers.get("X-Inbox-Token", "")
 if token and secrets.compare_digest(supplied.encode(),token.encode()): return
 guard(c)
def db():
 c=sqlite3.connect(root/'inbox.db'); c.row_factory=sqlite3.Row; return c
with db() as c: c.execute('CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY,name TEXT,note TEXT,size INTEGER,created TEXT)')
@app.get('/',response_class=HTMLResponse,dependencies=[Depends(guard)])
def home(): return Path(__file__).with_name('index.html').read_text()
@app.get('/api/files',dependencies=[Depends(read_guard)])
def listing():
 with db() as c: return [dict(r)|{'download_url':'/api/files/'+r['id']+'/download'} for r in c.execute('SELECT * FROM files ORDER BY created DESC')]
@app.post('/api/files',dependencies=[Depends(guard)])
async def upload(files:list[UploadFile]=File(...),note:str=Form('')):
 out=[]
 for f in files:
  ident=uuid.uuid4().hex; p=root/ident; size=0
  try:
   with p.open('wb') as w:
    while chunk:=await f.read(1024*1024):
     size+=len(chunk)
     if size>50*1024*1024: raise HTTPException(413,'50 MB maximum per file')
     w.write(chunk)
   with db() as c: c.execute('INSERT INTO files VALUES(?,?,?,?,?)',(ident,Path(f.filename or 'file').name,note,size,datetime.now(timezone.utc).isoformat()))
   out.append(ident)
  except Exception: p.unlink(missing_ok=True); raise
 return {'ids':out}
@app.get('/api/files/{ident}/download',dependencies=[Depends(read_guard)])
def download(ident:str):
 with db() as c: r=c.execute('SELECT * FROM files WHERE id=?',(ident,)).fetchone()
 if not r: raise HTTPException(404)
 return FileResponse(root/r['id'],filename=r['name'],media_type='application/octet-stream')
@app.delete('/api/files/{ident}',dependencies=[Depends(guard)])
def delete(ident:str):
 with db() as c:
  r=c.execute('SELECT id FROM files WHERE id=?',(ident,)).fetchone()
  if not r: raise HTTPException(404)
  c.execute('DELETE FROM files WHERE id=?',(ident,))
 (root/r['id']).unlink(missing_ok=True); return {'ok':True}
