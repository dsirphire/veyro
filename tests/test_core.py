from core import *
import unittest
class Test(unittest.TestCase):
 def row(self,id,awb,status,assigned='2026-12-01 12:00:00',picked='',delivered='',shipped=''):
  return [id,awb,status,assigned,'','',picked,delivered,'DTDC',shipped,'','']
 def test_expired_clone(self):
  c=db([self.row('123','A','CANCELED'),self.row('123-C','B','PICKUP EXCEPTION')]);r=check(c,'A',datetime(2026,12,17));self.assertEqual((r['action'],r['oid']),('EXPIRED','123-C'))
 def test_delivered(self):
  c=db([self.row('123','A','DELIVERED'),self.row('123-C','B','PICKUP EXCEPTION')]);self.assertEqual(check(c,'B')['action'],'BLOCK')
 def test_reconcile(self):
  c=db([self.row('123','A','CANCELED'),self.row('123-C','B','IN TRANSIT')]);p,h=reconcile(c,[{'family':'123','oid':'123','awb':'A','action':'EXPIRED'}]);self.assertEqual(len(p),0);self.assertEqual(h[0]['resolved_oid'],'123-C')
 def test_analytics(self):
  c=db([self.row('123','A','DELIVERED',picked='2026-12-01',delivered='2026-12-03'),self.row('123-C','B','DELIVERED',picked='2026-12-02',delivered='2026-12-04')]);r,t=analytics(c,'2026-12-01','2026-12-04');self.assertEqual(sum(x[1] for x in r),1);self.assertEqual(sum(x[3] for x in r),1)
 def test_products(self):
  c=db([self.row('123','A','PICKUP SCHEDULED')],[['123','A','sku','ms','Cover','3',1],['123','A','sku2','ms2','Glass','2',1]]);self.assertEqual(product_info(c,'123','A')[1:],(5,False))
 def test_encryption(self):
  k=os.urandom(32);s=Ed25519PrivateKey.generate();b=signed(k,s,{'x':1});self.assertEqual(verified(k,s.public_key(),b),{'x':1});self.assertRaises(Exception,verified,k,s.public_key(),b[:-1]+bytes([b[-1]^1]))
if __name__=='__main__':unittest.main()
