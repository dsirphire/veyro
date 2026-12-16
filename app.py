import sys, threading, time, csv
from pathlib import Path
from storage import Store, atomic, datetime, timedelta, reconcile, analytics

class API:
 def __init__(self,store=None):self.s=store or Store();self.window=None
 def status(self):
  s=self.s;a=s.account or {};m=s.master or {};return dict(setup=not s.profile.exists(),role=a.get('role'),name=a.get('name'),loaded=bool(m),updated=m.get('data_updated',''),validity=m.get('validity',5),shipments=len(m.get('rows',[])),sync=s.sync_note,progress=dict(s.progress),folder=a.get('folder',''),events_folder=a.get('events_folder',''))
 def dialog(self,kind,name=''):
  import webview
  t={'open':webview.OPEN_DIALOG,'folder':webview.FOLDER_DIALOG,'save':webview.SAVE_DIALOG}[kind];kw={'save_filename':name} if kind=='save' else {};r=self.window.create_file_dialog(t,**kw);return r[0] if r else None
 def login(self,pw,mode):
  path=self.dialog('open') if mode=='enroll' else None
  if mode=='enroll' and not path:return self.status()
  self.s.login(pw,path,mode=='create');return self.status()
 def logout(self):self.s.logout();return self.status()
 def scan(self,q):
  r=self.s.scan(q)
  try:
   import winsound
   threading.Thread(target=winsound.Beep,args=(1000 if r['action']=='VALID' else 400,100 if r['action']=='VALID' else 400),daemon=True).start()
  except ImportError:pass
  return r
 def reports(self):
  s=self.s;s.require(True)
  with s.lock:
   e=s.events();p,h=reconcile(s.conn,e) if s.conn else ([],[]);return dict(pending=p,resolved=h,history=sorted(e,key=lambda x:x['time'],reverse=True),unique=len({x.get('family') for x in e}),users=[dict(name=k,active=v['active']) for k,v in (s.master or {}).get('users',{}).items()])
 def analytics(self,start,end):
  self.s.require(True)
  with self.s.lock:
   if not self.s.conn:raise ValueError('Import master first')
   rows,t=analytics(self.s.conn,start,end);return dict(rows=rows,transit=t)
 def import_csv(self):
  self.s.require(True)
  if self.s.progress['busy']:raise ValueError('Import already running')
  p=self.dialog('open')
  if p:
   self.s.progress.update(busy=True,value=0,text='Starting import')
   def work():
    try:self.s.import_csv(p);self.s.sync()
    except Exception as e:self.s.progress.update(busy=False,text=str(e))
   threading.Thread(target=work,daemon=True).start()
 def import_master(self):
  self.s.require();p=self.dialog('open')
  if p:
   with self.s.lock:self.s.load(Path(p).read_bytes())
 def export_master(self):
  self.s.require(True);p=self.dialog('save','master.enc')
  if p:atomic(p,self.s.cache.read_bytes())
 def folders(self,kind):
  self.s.require();p=self.dialog('folder');a=self.s.account
  if p:self.s.set_folders(p if kind=='master' else a.get('folder',''),p if kind=='events' else a.get('events_folder',''))
  return self.status()
 def sync(self):return self.s.sync()
 def add_user(self,name,pw):
  self.s.require(True);p=self.dialog('save',name+'.enroll')
  if p:self.s.add_user(name,pw,p);self.s.sync()
 def block(self,name):self.s.block(name);self.s.sync()
 def validity(self,n):self.s.validity(n);self.s.sync()
 def export_events(self):
  self.s.require();p=self.dialog('folder')
  if p:
   for f in (self.s.home/'history').glob('*.enc'):atomic(Path(p)/f.name,f.read_bytes())
 def import_events(self):
  self.s.require(True);p=self.dialog('folder')
  if p:
   for f in Path(p).glob('*.enc'):atomic(self.s.home/'inbox'/f.name,f.read_bytes())
 def export(self,kind,ids=None):
  self.s.require(True);r=self.reports();rows=r[kind] if kind in ('pending','resolved','history') else []
  if ids is not None:rows=[e for e in rows if (e.get('event_id') in ids)]
  cols=['oid','family','required_action','awb','order_age','age','expiry','qty','user','time','first_seen','current_oid','resolved_oid','actual_status','action','reason'];p=self.dialog('save',kind+'.csv')
  if p:
   with open(p,'w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(cols)
    for row in rows:w.writerow([safe_cell(row.get(k,'')) for k in cols])
 def export_analytics(self,start,end):
  data=self.analytics(start,end);p=self.dialog('save','Daily_Analytics.csv')
  if p:
   with open(p,'w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['Date','Picked Up','Shipped','Delivered']);w.writerows(data['rows'])

def safe_cell(v):return "'"+str(v) if str(v).startswith(('=','+','-','@')) else v

def main():
 import webview
 api=API();base=Path(getattr(sys,'_MEIPASS',Path(__file__).parent));api.window=webview.create_window('Pre Dispatch',str(base/'ui'/'index.html'),js_api=api,width=1280,height=800,min_size=(900,600))
 def loop():
  while True:
   time.sleep(120)
   if api.s.account and not api.s.progress['busy']:
    try:api.s.sync()
    except Exception:pass
 threading.Thread(target=loop,daemon=True).start();webview.start(debug=False,gui='edgechromium' if sys.platform=='win32' else None)
if __name__=='__main__':main()
