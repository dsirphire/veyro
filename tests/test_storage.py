import unittest,tempfile,csv
from storage import Store,Path,datetime,timedelta,reconcile,analytics
from core import COLS,EXTRA,PRODUCT
class Integration(unittest.TestCase):
 def test_workflow(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);a=Store(root/'admin');a.login('admin-password-123',create=True);drive=root/'drive';drive.mkdir();a.set_folders(str(drive));now=datetime.now();old=(now-timedelta(days=10)).isoformat(sep=' ');new=(now-timedelta(days=1)).isoformat(sep=' ')
   def csvfile(name,status='PICKUP EXCEPTION'):
    p=root/name;fields=COLS+EXTRA+PRODUCT
    with p.open('w',newline='',encoding='utf8') as f:
     w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
     for oid,awb,st,date,sku,qty in [('123','A','CANCELED',old,'1','1'),('123-C','B',status,old,'2','2'),('456','','NEW ORDER','','3','1'),('789','C','PICKUP SCHEDULED',new,'4','1')]:
      w.writerow({'Order ID':oid,'AWB Code':awb,'Status':st,'AWB Assigned Date':date,'Channel Created At':old,'Channel SKU':sku,'Master SKU':sku,'Product Name':'Cover '+sku,'Product Quantity':qty,'Order Picked Up Date':new if st=='IN TRANSIT' else ''})
    return p
   a.import_csv(csvfile('first.csv'));a.add_user('operator','user-password-123',root/'user.enroll');a.sync()
   u=Store(root/'user');u.login('user-password-123',root/'user.enroll');u.set_folders(str(drive));u.sync();self.assertEqual(u.scan('A')['oid'],'123-C');self.assertEqual(u.scan('456')['action'],'GENERATE');self.assertEqual(u.scan('789')['action'],'VALID');self.assertEqual(u.scan('789')['action'],'HOLD');u.sync();a.sync();p,h=reconcile(a.conn,a.events());self.assertEqual(len(p),2);self.assertEqual({e['qty'] for e in p},{1,2});a.import_csv(csvfile('second.csv','IN TRANSIT'));p,h=reconcile(a.conn,a.events());self.assertEqual(len(p),1);self.assertEqual(h[0]['resolved_oid'],'123-C');a.block('operator');a.sync();u.sync();self.assertIsNone(u.conn)
 def test_offline_reopen(self):
  with tempfile.TemporaryDirectory() as tmp:
   s=Store(tmp);s.login('admin-password-123',create=True);s.publish([['123','A','PICKUP SCHEDULED',datetime.now().isoformat(),'','','','','Courier','','','',datetime.now().isoformat()]],[['123','A','1','1','Cover','1',1]],{});self.assertEqual(s.scan('A')['action'],'VALID');s.logout();s.login('admin-password-123');self.assertEqual(s.scan('A')['action'],'HOLD')
