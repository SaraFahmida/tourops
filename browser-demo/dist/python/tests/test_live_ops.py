import unittest,tempfile
from pathlib import Path
from dispatch import Dispatcher
from live_ops import shifted,live_snapshot

class LiveTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.d=Dispatcher(Path(self.tmp.name)/'state.json')
 def event(self,b,k,t,**kw):
  return self.d.action('event',{'booking':b,'event':k,'at':'2027-01-08T'+t+':00+09:00',**kw})
 def test_checkin_not_absence(self):
  s=self.d.action('clock',{'clock':'2027-01-08T09:30:00+09:00'})
  self.assertTrue(s['draft']['operations']['alerts']);self.assertEqual(s['absent'],[])
 def test_customer_wait_boundary(self):
  with self.assertRaisesRegex(ValueError,'waiting'):self.event('B101','customer_no_show','10:14',evidence='call')
  s=self.event('B101','customer_no_show','10:15',evidence='confirmed after call');self.assertEqual(s['draft']['operations']['metrics']['customer_no_shows'],1);self.assertEqual(s['draft']['impact']['total_bookings'],4)
 def test_late_customer_requires_consent(self):
  s=self.event('B101','customer_delayed','09:30',eta='2027-01-08T10:30:00+09:00')
  self.assertIn('B101',s['draft']['unserved'])
  proposed=next(a for a in s['draft']['consent_required'] if a['booking']=='B101')
  s=self.d.action('consent',{'booking':'B101','variant':proposed['id'],'approved':True,'evidence':'fictional consent'})
  self.assertTrue(any(a['booking']=='B101' for a in s['draft']['assignments']))
 def test_guide_absence_requires_evidence(self):
  with self.assertRaisesRegex(ValueError,'evidence'):self.event('B101','guide_absent','09:00',guide='Hana')
  s=self.event('B101','guide_absent','09:00',guide='Hana',evidence='confirmed sick');self.assertFalse(any(a['booking']=='B101' and a['guide']=='Hana' for a in s['draft']['assignments']))
 def test_overrun_cascade(self):
  self.event('B101','guide_arrived','09:55',guide='Hana');self.event('B101','customer_arrived','09:58');self.event('B101','started','10:00',guide='Hana')
  s=self.event('B101','overrun','11:45',eta='2027-01-08T13:30:00+09:00')
  self.assertIn('B104',s['draft']['operations']['affected']);self.assertTrue(any(a['booking']=='B104' and 'Cascading' in a['message'] for a in s['draft']['operations']['alerts']))
  self.assertFalse(any(a['booking']=='B104' and a['guide']=='Hana' for a in s['draft']['assignments']))
 def test_start_requires_arrivals(self):
  with self.assertRaisesRegex(ValueError,'arrival'):self.event('B101','started','10:00',guide='Hana')
 def test_clock_cannot_reverse(self):
  self.d.action('clock',{'clock':'2027-01-08T09:30:00+09:00'})
  with self.assertRaisesRegex(ValueError,'backwards'):self.d.action('clock',{'clock':'2027-01-08T09:00:00+09:00'})
 def test_fixed_reservation_cannot_shift(self):
  v=self.d.state['data']['bookings'][0]['variants'][0];v['activities'][0]['fixed_reservation']=True
  self.assertIsNone(shifted(v,'2027-01-08T10:30:00+09:00'))
 def test_strategies(self):
  s=self.d.action('clock',{'clock':'2027-01-08T09:00:00+09:00'})
  self.assertEqual({x['mode'] for x in s['draft']['strategies']},{'speed','cost'})
  s=self.d.action('publish',{'strategy':'cost','acknowledge':True});self.assertEqual(s['published']['plan']['mode'],'cost')
if __name__=='__main__':unittest.main()
