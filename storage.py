from core import *
import threading

HOME=Path(os.getenv('LOCALAPPDATA',str(Path.home())))/'Pre Dispatch'

class Store:
 def __init__(self, home=HOME):
  self.home=Path(home);self.home.mkdir(parents=True,exist_ok=True);self.profile=self.home/'account.enc';self.cache=self.home/'master.enc';self.account=None;self.password=None;self.master=None;self.conn=None;self.lock=threading.RLock();self.event_cache={};self.cleared=set();self.sync_note='Local only';self.progress={'busy':False,'value':0,'text':''}
 def require(self,admin=False):
  if not self.account or (admin and self.account['role']!='admin'):raise PermissionError('Not authorized')
 def key(self):return U(self.account['key'])
 def pub(self):return public(self.account['admin_pub'])
 def save(self):password_save(self.profile,self.password,self.account)
 def login(self,password,enroll=None,create=False):
  with self.lock:
   if self.profile.exists():a=password_open(self.profile,password)
   elif create:
    if len(password)<12:raise ValueError('Minimum 12 characters')
    sk=Ed25519PrivateKey.generate();a=dict(role='admin',name='admin',key=B(os.urandom(32)),priv=raw_private(sk),admin_pub=raw_public(sk.public_key()),folder='')
   elif enroll:a=password_open(enroll,password)
   else:raise ValueError('Enrollment required')
   self.account=a;self.password=password;self.save();self.master=None
   if self.conn:self.conn.close();self.conn=None
   if self.cache.exists():
    try:self.load(self.cache.read_bytes())
    except Exception as e:self.sync_note='Local master rejected: '+str(e)
   self.cleared={e['awb'] for e in self.events() if e.get('action')=='VALID' and e.get('awb')};return a['role']
 def logout(self):
  with self.lock:
   if self.progress['busy']:raise ValueError('Import running')
   if self.conn:self.conn.close()
   self.conn=self.master=self.account=self.password=None;self.cleared.clear();self.event_cache.clear()
 def load(self,blob):
  m=verified(self.key(),self.pub(),blob)
  if m['version']<self.account.get('highest_version',0):raise ValueError('Older master rejected')
  if self.account['role']=='user':
   u=m['users'].get(self.account['name'],{})
   if not u.get('active') or u.get('pub')!=self.account.get('user_pub'):
    if self.conn:self.conn.close()
    self.conn=self.master=None;self.account['highest_version']=m['version'];self.save();atomic(self.cache,blob);raise PermissionError('Account blocked or not authorized')
  c=db(m['rows'],m.get('products',[]),m.get('validity',5));atomic(self.cache,blob)
  if self.conn:self.conn.close()
  self.conn=c;self.master=m;self.account['highest_version']=m['version'];self.save()
 def publish(self,rows,products,users,validity=5,data_updated=False,output=None):
  self.require(True);old=self.master or {};stamp=datetime.now().isoformat();m=dict(version=max(int(time.time()),old.get('version',0)+1),published=stamp,data_updated=stamp if data_updated else old.get('data_updated',stamp),rows=rows,products=products,users=users,validity=int(validity));blob=signed(self.key(),private(self.account['priv']),m);self.load(blob)
  if output:atomic(output,blob)
  return len(rows)
 def import_csv(self,path,output=None):
  self.require(True)
  with self.lock:
   if self.cache.exists() and not self.master:raise ValueError('Existing master could not be loaded; refusing to overwrite')
   old=self.master or {};self.progress.update(busy=True,value=0,text='Reading CSV')
   try:
    def progress(v,t):self.progress.update(value=v,text=t)
    rows,products,has=read_full(path,progress)
    if not rows or not has or not any(len(r)>12 and dt(r[12]) for r in rows):raise ValueError('Original CSV with products and Channel Created At required')
    progress(75,'Merging history');rows,products=merge_full(old,rows,products,has)
    progress(85,'Encrypting and indexing');n=self.publish(rows,products,old.get('users',{}),old.get('validity',5),True,output);progress(100,f'{n:,} shipment records imported');return n
   except Exception as e:self.progress['text']='Import failed: '+str(e);raise
   finally:self.progress['busy']=False
 def set_folders(self,master='',events=''):
  self.require();self.account['folder']=master;self.account['events_folder']=events;self.save()
 def event_folder(self):
  a=self.account;return Path(a['events_folder']) if a.get('events_folder') else Path(a['folder'])/'events'/a['name'] if a.get('folder') else None
 def sync(self):
  self.require()
  with self.lock:
   f=Path(self.account['folder']) if self.account.get('folder') else None;dest=self.event_folder()
   try:
    if f:
     if not f.is_dir():raise OSError('Drive folder unavailable')
     p=f/'master.enc';local=self.cache.read_bytes() if self.cache.exists() else None;remote=p.read_bytes() if p.exists() else None
     if remote and remote!=local:
      m=verified(self.key(),self.pub(),remote)
      if not self.master or m['version']>self.master['version']:self.load(remote)
      elif self.account['role']=='admin' and m['version']<self.master['version']:atomic(p,local)
      elif m['version']==self.master['version']:raise ValueError('Conflicting master versions')
     elif not remote and local and self.account['role']=='admin':atomic(p,local)
    if dest:
     for p in (self.home/'outbox').glob('*.enc'):atomic(dest/p.name,p.read_bytes());p.unlink()
    if f and self.account['role']=='admin':
     for p in (f/'events').glob('*/*.enc'):
      if re.fullmatch(r'[0-9a-f]{32}\.enc',p.name) and not (self.home/'history'/p.name).exists():atomic(self.home/'inbox'/p.name,p.read_bytes())
    self.cleared.update(e['awb'] for e in self.events() if e.get('action')=='VALID' and e.get('awb'));self.sync_note='Folder transfer complete; Drive cloud sync may be pending' if f else 'Local only'
   except Exception as e:self.sync_note='Sync unavailable: '+str(e)
   return self.sync_note
 def events(self):
  if not self.master:return []
  records={}
  for folder in ('history','inbox','outbox'):
   for p in (self.home/folder).glob('*.enc'):
    try:
     b=p.read_bytes();h=hashlib.sha256(b).digest();e=self.event_cache.get(h)
     if e is None:
      raw=json.loads(zlib.decompress(unseal(self.key(),b[64:])));u=raw['user'];pk=self.pub() if u=='admin' else public(self.master['users'][u]['pub']);e=verified(self.key(),pk,b);self.event_cache[h]=e
     records[e['event_id']]=e
     if self.account['role']=='admin' and folder=='inbox':atomic(self.home/'history'/p.name,b);p.unlink()
    except Exception:continue
  return list(records.values())
 def scan(self,q):
  self.require()
  with self.lock:
   if not self.conn:raise ValueError('No authorized master data')
   if not q.strip():raise ValueError('Empty barcode')
   q=q.strip();r=check(self.conn,q);items,total,ambiguous=product_info(self.conn,r.get('oid',''),r.get('awb',''));now=datetime.now();age=now-datetime.fromisoformat(self.master['published']);fresh=now-datetime.fromisoformat(self.master.get('data_updated',self.master['published']))
   if age>timedelta(days=30) or age<timedelta(minutes=-10):r.update(action='HOLD',reason='Offline authorization expired / clock invalid')
   if r['action']=='VALID' and (fresh>timedelta(days=7) or fresh<timedelta(minutes=-10)):r.update(action='HOLD',reason='Master data outdated / clock invalid')
   if r['action']=='VALID' and (not items or ambiguous):r.update(action='HOLD',reason='Product data missing or ambiguous')
   if r['action']=='VALID' and r['awb'] in self.cleared:r.update(action='HOLD',reason='Already cleared in local history')
   r.update(qty=total,query=q,user=self.account['name'],time=now.isoformat(),event_id=uuid.uuid4().hex)
   b=signed(self.key(),private(self.account['priv']),r);atomic(self.home/'outbox'/(r['event_id']+'.enc'),b);atomic(self.home/'history'/(r['event_id']+'.enc'),b)
   if r['action']=='VALID':self.cleared.add(r['awb'])
   return dict(r,items=items)
 def add_user(self,name,password,path):
  self.require(True)
  with self.lock:
   if not self.master:raise ValueError('Import master first')
   name=name.strip().lower();users=dict(self.master['users'])
   if name=='admin' or not re.fullmatch('[a-z0-9_]{3,32}',name) or name in users or len(password)<12:raise ValueError('Invalid username or password (12 characters minimum)')
   sk=Ed25519PrivateKey.generate();up=raw_public(sk.public_key());users[name]=dict(active=True,pub=up);obj=dict(role='user',name=name,key=self.account['key'],admin_pub=self.account['admin_pub'],priv=raw_private(sk),user_pub=up,folder='');password_save(path,password,obj);self.publish(self.master['rows'],self.master['products'],users,self.master['validity']);return name
 def block(self,name):
  self.require(True)
  with self.lock:
   users=dict(self.master['users']);users[name]=dict(users[name],active=False);self.publish(self.master['rows'],self.master['products'],users,self.master['validity'])
 def validity(self,n):
  self.require(True)
  if not 1<=int(n)<=30:raise ValueError('Validity must be 1–30 days')
  with self.lock:self.publish(self.master['rows'],self.master['products'],self.master['users'],int(n))
