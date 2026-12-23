import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from booking_quality import audit,FIELDS

ROOT=Path(__file__).resolve().parents[1]

def record(bid='B1',guide='G1',start='2027-01-08T09:00:00+09:00',end='2027-01-08T10:00:00+09:00',guests='2',capacity='6',status='confirmed'):
    return dict(zip(FIELDS,[bid,guide,start,end,guests,capacity,status]))

class TestAudit(unittest.TestCase):
    def run_rows(self,rows,buffer=0):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'input.csv'
            with p.open('w',encoding='utf-8-sig',newline='') as f:
                w=csv.DictWriter(f,fieldnames=[*FIELDS,'customer_name'])
                w.writeheader()
                for row in rows:w.writerow({**row,'customer_name':'private-person'})
            before=p.read_bytes()
            result=audit(p,buffer)
            self.assertEqual(p.read_bytes(),before)
            self.assertNotIn('private-person',json.dumps(result))
            return result
    def test_clean(self):
        r=self.run_rows([record()])
        self.assertEqual(r['clean_records'],1)
        self.assertEqual(r['issues'],[])
    def test_duplicates_and_conflicts(self):
        r=self.run_rows([record(),record(),record('B2'),record('B2',guests='3')])
        self.assertEqual(r['issue_counts']['DUPLICATE_BOOKING'],1)
        self.assertEqual(r['issue_counts']['CONFLICTING_BOOKING_ID'],1)
    def test_capacity_and_timestamps(self):
        r=self.run_rows([record(guests='7'),record('B2',start='2027-01-08T09:00:00'),record('B3',end='2027-01-08T08:00:00+09:00')])
        for k in ['OVER_CAPACITY','INVALID_TIMESTAMP','INVALID_INTERVAL']:self.assertEqual(r['issue_counts'][k],1)
    def test_utc_overlap_and_cancelled(self):
        r=self.run_rows([record(),record('B2',start='2027-01-08T00:30:00Z',end='2027-01-08T01:30:00Z'),record('B3',status='cancelled')])
        self.assertEqual(r['issue_counts']['GUIDE_OVERLAP'],1)
        self.assertEqual(r['error_records'],2)
    def test_buffer_and_adjacent(self):
        rows=[record(),record('B2',start='2027-01-08T10:00:00+09:00',end='2027-01-08T11:00:00+09:00')]
        self.assertEqual(self.run_rows(rows)['issues'],[])
        self.assertEqual(self.run_rows(rows,15)['issue_counts']['TURNAROUND_BUFFER'],1)
    def test_pending_overlap_warning(self):
        r=self.run_rows([record(),record('B2',status='pending')])
        self.assertEqual(r['error_records'],0)
        self.assertEqual(r['warning_only_records'],2)
    def test_unknown_status_and_bad_counts(self):
        r=self.run_rows([record(status='unknown',guests='0',capacity='h')])
        self.assertEqual(r['issue_counts']['INVALID_COUNT'],2)
        self.assertEqual(r['issue_counts']['INVALID_STATUS'],1)
    def test_sample_expected_findings(self):
        r=audit(ROOT/'examples/bookings.csv',15)
        self.assertEqual(r['records'],12)
        self.assertEqual(r['issue_counts'],{'CONFLICTING_BOOKING_ID':1,'DUPLICATE_BOOKING':1,'GUIDE_OVERLAP':1,
            'INVALID_INTERVAL':1,'INVALID_TIMESTAMP':1,'OVER_CAPACITY':1,'TURNAROUND_BUFFER':1})
    def test_cli_refuses_overwrite(self):
        p=ROOT/'examples/bookings.csv'; before=p.read_bytes()
        proc=subprocess.run([sys.executable,str(ROOT/'booking_quality.py'),str(p),'--json',str(p)],capture_output=True)
        self.assertEqual(proc.returncode,2); self.assertEqual(p.read_bytes(),before)
    def test_bad_headers(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'bad.csv';p.write_text('booking_id,booking_id\nB1,B2\n')
            with self.assertRaises(ValueError):audit(p)
    def test_malformed_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'bad.csv';p.write_text(','.join(FIELDS)+'\nB1,G1\n')
            self.assertEqual(audit(p)['issue_counts']['MALFORMED_ROW'],1)

if __name__=='__main__':unittest.main()
