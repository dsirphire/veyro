import os, json, csv, zlib, base64, hashlib, sqlite3, re, tempfile, time, uuid
from pathlib import Path
from datetime import datetime, timedelta
from functools import lru_cache
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
B=lambda x:base64.b64encode(x).decode()
U=lambda x:base64.b64decode(x)
def atomic(p,b):
 p=Path(p); p.parent.mkdir(parents=True,exist_ok=True)
 fd,t=tempfile.mkstemp(dir=p.parent); os.close(fd)
 try:
  Path(t).write_bytes(b); os.replace(t,p)
 finally:
  if os.path.exists(t):os.unlink(t)
def key(p,s): return Scrypt(salt=s,length=32,n=2**15,r=8,p=1).derive(p.encode())
def seal(k,b):
 n=os.urandom(12); return n+AESGCM(k).encrypt(n,b,None)
def unseal(k,b):return AESGCM(k).decrypt(b[:12],b[12:],None)
def password_save(p,pw,obj):
 s=os.urandom(16); atomic(p,s+seal(key(pw,s),json.dumps(obj).encode()))
def password_open(p,pw):
 b=Path(p).read_bytes();return json.loads(unseal(key(pw,b[:16]),b[16:]))
def signed(k,priv,obj):
 b=seal(k,zlib.compress(json.dumps(obj,separators=(',',':')).encode(),6));return priv.sign(b)+b
def verified(k,pub,b):
 pub.verify(b[:64],b[64:]);return json.loads(zlib.decompress(unseal(k,b[64:])))
def private(s):return Ed25519PrivateKey.from_private_bytes(U(s))
def public(s):return Ed25519PublicKey.from_public_bytes(U(s))
def raw_private(p):return B(p.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption()))
def raw_public(p):return B(p.public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw))
def base(s):return s.strip().upper().split('-')[0]
COLS=['Order ID','AWB Code','Status','AWB Assigned Date','Pickup Generated Date','Pickup Scheduled Date','Order Picked Up Date','Order Delivered Date','Courier Company']
@lru_cache(maxsize=65536)
def dt(s):
 if not s or s.strip().upper() in {"N/A","NA","NULL","NONE"}:return None
 try:return datetime.fromisoformat(s.strip())
 except ValueError:pass
 for f in ('%Y-%m-%d %H:%M:%S','%d-%m-%Y %H:%M:%S','%d-%m-%Y %H:%M','%Y-%m-%d','%d-%m-%Y'):
  try:return datetime.strptime(s.strip(),f)
  except ValueError:pass
 return None
def read_rows(path):
 with open(path,encoding='utf-8-sig',newline='') as f:
  sample=f.read(8192);f.seek(0); delim='|' if '"Order ID"|' in sample or 'Order ID|' in sample else ','
  r=csv.DictReader(f,delimiter=delim)
  if not set(COLS).issubset(r.fieldnames or []):raise ValueError('Required columns missing')
  return list({tuple((row.get(c) or '').strip() for c in COLS) for row in r if (row.get('Order ID') or '').strip()})
def db(rows):
 c=sqlite3.connect(':memory:');c.execute('create table shipments (family text, oid text, awb text, status text, assigned text, generated text, scheduled text, picked text, delivered text, courier text)');c.executemany('insert into shipments values (?,?,?,?,?,?,?,?,?,?)',[(base(r[0]),*r) for r in rows]);c.execute('create index family_idx on shipments(family)');c.execute('create index awb_idx on shipments(awb)');return c
PENDING={'PICKUP EXCEPTION','PICKUP SCHEDULED','OUT FOR PICKUP','PICKUP GENERATED','AWB ASSIGNED','READY TO SHIP','MANIFEST GENERATED','MANIFESTED'}
CANCEL={'CANCELED','CANCELLED'}
def check(c,q,now=None):
 now=now or datetime.now();days=c.execute('select validity from settings').fetchone()[0];q=q.strip(); families={r[0] for r in c.execute('select distinct family from shipments where awb=? and awb<>\'\'',(q,))};families.update(r[0] for r in c.execute('select distinct family from shipments where family=?',(base(q),)))
 if len(families)!=1:return {'action':'REVIEW','reason':'Not found or ambiguous match','family':base(q)}
 family=families.pop(); rows=list(c.execute('select oid,awb,status,assigned,generated,scheduled,picked,delivered,courier,order_created from shipments where family=?',(family,)))
 dates=[dt(r[9]) for r in rows if dt(r[9]) and dt(r[9])<=now]; created=min(dates) if dates else None
 def out(action,reason,r=None):
  d={'action':action,'reason':reason,'family':family,'oid':'','awb':'','assigned':'','expiry':'','age':'','courier':'','order_created':created.isoformat(sep=' ') if created else '', 'order_age':f'{(now-created).days} days old' if created else 'Unavailable', 'age':'Not assigned'}
  if r:
   d.update(oid=r[0],awb=r[1],assigned=r[3],courier=r[8]);a=dt(r[3]);
   if a and a<=now:d.update(expiry=(a+timedelta(days=days)).isoformat(sep=' '),age=f'{(now-a).days} days old')
   elif r[1] or r[3]:d['age']='Unavailable / invalid date'
  return d
 for r in rows:
  if r[2].upper()=='DELIVERED' or (dt(r[7]) and not r[2].upper().startswith('RTO')):return out('BLOCK','Already delivered',r)
 for r in rows:
  s=r[2].upper()
  if s not in PENDING|CANCEL|{'NEW ORDER','RTO DELIVERED'} or dt(r[6]) and s not in CANCEL|{'RTO DELIVERED'}:return out('HOLD','Picked up / transit / unknown status: '+s,r)
 active=[r for r in rows if r[2].upper() in PENDING]
 if len(active)!=1:
  exact=[r for r in rows if q.upper() in {r[0].upper(),r[1].upper()} and q]
  fallback=exact[0] if len(exact)==1 else (rows[0] if len(rows)==1 else None)
  if not active:
   new=[r for r in rows if r[2].upper()=='NEW ORDER' and not r[1]]
   if len(new)==1:return out('GENERATE','Generate label — AWB not assigned',new[0])
  if not active and fallback and fallback[2].upper() in CANCEL:return out('REVIEW','Canceled — no active shipment',fallback)
  return out('REVIEW','Multiple active shipments; verify clones' if active else 'No active shipment; verify status',fallback)
 r=active[0];a=dt(r[3]);
 if not r[1]:return out('GENERATE','Generate label — AWB not assigned',r)
 if not a or a>now or re.search(r'[Ee]\+\d',r[1]):return out('REVIEW','Missing/invalid date or AWB',r)
 if now>=a+timedelta(days=days):return out('EXPIRED','Separate packet; change active label',r)
 if q.upper() not in {r[0].upper(),r[1].upper()}:return out('REVIEW','Active label differs; verify physical AWB',r)
 return out('VALID','Expiring within 24 hours; verify latest status' if a+timedelta(days=days)-now<=timedelta(days=1) else 'Valid by last imported data; verify latest status',r)

# v0.2: shipment rows and product rows are separate.
EXTRA=['Order Shipped Date','RTO Initiated Date','RTO Delivered Date','Channel Created At']
PRODUCT=['Channel SKU','Master SKU','Product Name','Product Quantity']
DONE={'DELIVERED','PICKED UP','SHIPPED','IN TRANSIT','OUT FOR DELIVERY','REACHED AT DESTINATION','OUT FOR DELIVERY ATTEMPTED'}
def read_full(path, progress=None):
 # Only materialize required columns; never construct a 130-column dict per row.
 from collections import Counter
 groups=set(); products=Counter(); total=os.path.getsize(path)
 with open(path,'rb') as raw:
  import io
  with io.TextIOWrapper(raw,encoding='utf-8-sig',newline='') as f:
   sample=f.read(8192);f.seek(0);r=csv.reader(f,delimiter='|' if '"Order ID"|' in sample or 'Order ID|' in sample else ',')
   header=[x.strip() for x in next(r,[])]; lookup={x:i for i,x in enumerate(header)}
   if not set(COLS).issubset(lookup):raise ValueError('Missing shipment columns')
   has_products=set(PRODUCT).issubset(lookup)
   indexes=[lookup.get(k,-1) for k in COLS+EXTRA]; pi=[lookup.get(k,-1) for k in PRODUCT]; oi=lookup['Order ID']
   for n,row in enumerate(r,1):
    if not row:continue
    if len(row)!=len(header):raise ValueError(f'CSV row {n+1}: expected {len(header)} columns, got {len(row)}. Original data retained.')
    if not row[oi].strip():continue
    v=tuple(row[i].strip() if i>=0 else '' for i in indexes);groups.add(v)
    if has_products:
     prod=tuple(row[i].strip() for i in pi)
     if prod[2]:products[(v[0].upper(),v[1],*prod)]+=1
    if progress and n%4096==0:progress(min(70, int(raw.tell()*70/max(total,1))),f'Reading CSV: {n:,} product rows')
 if progress:progress(71,'Preparing unique shipments and product groups')
 return [list(v) for v in groups],[[*k,n] for k,n in products.items()],has_products

def merge_full(old,rows,products,has_products):
 keys={(r[0].upper(),r[1]) for r in rows}; current={r[0].upper() for r in rows if r[1]}
 def keep(r):return (r[0].upper(),r[1]) not in keys and not (not r[1] and r[0].upper() in current)
 return [r for r in old.get('rows',[]) if keep(r)]+rows, ([r for r in old.get('products',[]) if keep(r)]+products) if has_products else [r for r in old.get('products',[]) if keep(r)]

def db(rows,products=(),validity=5):
 # Worker builds this private connection; main thread uses it only after handoff.
 c=sqlite3.connect(':memory:',check_same_thread=False)
 try:
  c.execute('pragma temp_store=memory');c.execute('create table shipments (family text, oid text, awb text, status text, assigned text, generated text, scheduled text, picked text, delivered text, courier text, shipped text,rto text,rto_received text,order_created text)')
  c.executemany('insert into shipments values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',((base(r[0]),*r,*(['']*(13-len(r)))) for r in rows))
  c.execute('create index family_idx on shipments(family)');c.execute('create index awb_idx on shipments(awb)');c.execute('create table settings(validity integer)');c.execute('insert into settings values (?)',(int(validity),))
  c.execute('create table products (oid text,awb text,sku text,master_sku text,name text,qty text,occurrences integer)');c.executemany('insert into products values (?,?,?,?,?,?,?)',products);c.execute('create index product_idx on products(oid,awb)');c.commit();return c
 except Exception:c.close();raise

def product_info(c,oid,awb):
 items=[];total=0; ambiguous=False
 for sku,ms,name,qty,n in c.execute('select sku,master_sku,name,qty,occurrences from products where oid=? and awb=?',(oid.upper(),awb)):
  try:
   q=int(qty); assert q>0
  except (ValueError,AssertionError):ambiguous=True;continue
  # Repeated identical line may be a duplicate export or legitimate separate line.
  if n>1:ambiguous=True
  total+=q*n;items.append((name,q*n))
 return items,total,ambiguous

def pending_action(e):
 action=e.get('action','')
 if action=='EXPIRED':return 'Change label'
 if action=='GENERATE':return 'Generate label'
 # Recover v0.6 scans, but never treat arbitrary REVIEW or canceled-only as safe to reship.
 if action=='REVIEW' and e.get('reason','').lower().startswith('new order') and e.get('oid'):return 'Generate label'
 return ''

def reconcile(c,events):
 pending={};history={}
 for e in sorted(events,key=lambda x:(x.get('time',''),x.get('event_id',''))):
  if pending_action(e) and e.get('family'):
   f=e['family']; first=pending.get(f,e);pending[f]=dict(e,first_seen=first.get('first_seen',first.get('time','')))
 for f,e in list(pending.items()):
  rows=list(c.execute('select oid,awb,status,picked,delivered,shipped from shipments where family=?',(f,)))
  done=next((r for r in rows if r[2].upper() in DONE or (not r[2].upper().startswith('RTO') and r[2].upper() not in CANCEL and any(dt(x) for x in r[3:]))),None)
  if done:history[f]=dict(e,resolved_oid=done[0],actual_status=done[2],required_action=pending_action(e));del pending[f];continue
  r=check(c,f); task=pending_action(r)
  if task:
   items,total,ambiguous=product_info(c,r['oid'],r['awb'])
   pending[f]=dict(e,**{k:r[k] for k in ('oid','awb','assigned','expiry','age','courier','order_age','order_created')},qty=total if items else e.get('qty',0),required_action=task)
  elif r['action']=='VALID' or (r['action']=='REVIEW' and r.get('reason','').startswith('Active label differs')):
   pending[f]=dict(e,required_action='New label available — verify',current_oid=r.get('oid',''),current_awb=r.get('awb',''))
  else:pending[f]=dict(e,required_action='Review — do not reship',current_oid=r.get('oid',''),current_awb=r.get('awb',''))
 return list(pending.values()),list(history.values())

def analytics(c,start,end):
 from collections import defaultdict
 days=defaultdict(lambda:[set(),set(),set()]); transit=set()
 # one first event per original family for each metric; avoid clone inflation
 first={}
 for f,s,p,sh,d in c.execute('select family,status,picked,shipped,delivered from shipments'):
  if s.upper()=='IN TRANSIT':transit.add(f)
  for i,v in enumerate((p,sh,d)):
   a=dt(v)
   if a:
    day=a.date().isoformat();k=(f,i);first[k]=min(day,first.get(k,day))
 for (f,i),day in first.items():
  if start<=day<=end:days[day][i].add(f)
 a=datetime.fromisoformat(start).date();b=datetime.fromisoformat(end).date()
 if b<a or (b-a).days>3660:raise ValueError('Invalid date range (max 10 years)')
 return [(str(a+timedelta(days=i)),*[len(s) for s in days[str(a+timedelta(days=i))]]) for i in range((b-a).days+1)],len(transit)
