import unittest,json,tempfile
from pathlib import Path
from tour_ops import *
from dispatch import Dispatcher
class RecoveryTests(unittest.TestCase):
 def setUp(self):self.d=json.loads((ROOT/'examples/tours.json').read_text())
 def test_baseline(self):
  r=solve(self.d);self.assertEqual(r['impact']['bookings_served'],5);self.assertEqual(r['impact']['guide_changes'],0)
 def test_disruption(self):
  r=solve(self.d,['Hana'],['outdoor']);self.assertEqual(r['impact']['bookings_served'],3);self.assertEqual(set(r['unserved']),{'B101','B102'});self.assertEqual(len(r['conditional_plan']),5);self.assertEqual(len(r['consent_required']),2)
  self.assertTrue(all(a['guide']!='Hana' and 'outdoor' not in a['risk_tags'] for a in r['conditional_plan']))
 def test_consent_is_specific(self):
  self.d['approved_variants']={'B101':['museum']};r=solve(self.d,['Hana'],['outdoor']);self.assertEqual(r['impact']['bookings_served'],4);self.assertEqual(r['unserved'],['B102'])
 def test_all_consent(self):
  self.d['approved_variants']={'B101':['museum'],'B102':['craft']};r=solve(self.d,['Hana'],['outdoor']);self.assertEqual(r['impact']['guests_served'],34);self.assertFalse(r['consent_required'])
 def test_no_language_fallback(self):
  r=solve(self.d,['Mina']);self.assertIn('B103',r['unserved'])
 def test_travel_pair(self):
  a={'guide':'Hana','start':'2027-01-08T10:00:00+09:00','end':'2027-01-08T12:00:00+09:00','end_location':'Shinjuku'}
  b={'guide':'Hana','start':'2027-01-08T12:30:00+09:00','end':'2027-01-08T15:00:00+09:00','start_location':'Ueno'}
  self.assertFalse(feasible_pair(self.d,a,b))
  b['start']='2027-01-08T13:00:00+09:00';self.assertTrue(feasible_pair(self.d,a,b));self.d['travel_minutes']['Shinjuku'].pop('Ueno');self.assertFalse(feasible_pair(self.d,a,b))
 def test_all_absent(self):
  r=solve(self.d,[g['id'] for g in self.d['guides']]);self.assertEqual(r['impact']['bookings_served'],0)
 def test_persisted_workflow(self):
  with tempfile.TemporaryDirectory() as t:
   path=Path(t)/'state.json';s=Dispatcher(path);s.action('recover',{'absent':['Hana'],'blocked':['outdoor']})
   with self.assertRaises(ValueError):s.action('publish',{})
   s.action('consent',{'booking':'B101','variant':'museum','evidence':'synthetic test consent','approved':True});s.action('publish',{'acknowledge':True})
   self.assertEqual(Dispatcher(path).state['published']['plan']['impact']['bookings_served'],4)
   s.action('consent',{'booking':'B101','variant':'museum','approved':False,'evidence':'test withdrawal'});self.assertTrue(s.state['published']['stale'])
if __name__=='__main__':unittest.main()
