import json, io, zipfile, unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock
import requests
from ntrace.model import Post, select, canonical_url, bounds, matches
from ntrace.analysis import analyze, stance
from ntrace.io import load_posts, report, export_zip, csv_bytes
from ntrace.collectors import x_posts, x_get, AccessError

ROOT=Path(__file__).resolve().parents[1]

def demo(): return select(load_posts((ROOT/'data/synthetic_demo.json').read_text()),'Acme Bank','2026-11-01','2026-11-07',['x','telegram'])

class TestPipeline(unittest.TestCase):
    def test_topic_boundaries(self):
        self.assertTrue(matches('Acme   Bank is open','Acme Bank')); self.assertTrue(matches('#AcmeBankCollapse',' #AcmeBankCollapse ')); self.assertFalse(matches('Acme Banking','Acme Bank'))
    def test_dates_dedupe(self):
        p=demo()[0]; self.assertEqual(len(select([p,p],'Acme Bank','2026-11-01','2026-11-01',['telegram'])),1)
        self.assertFalse(select([p],'Acme Bank','2026-11-02','2026-11-02',['telegram']))
        with self.assertRaises(ValueError): bounds('2026-11-03','2026-11-01')
    def test_empty(self): self.assertEqual(analyze([])['narratives'],[])
    def test_demo_groups(self):
        res=analyze(demo()); groups=[set(g['accounts']) for g in res['groups']]; self.assertIn({'telegram:bulletin-alpha','x:bulletin-beta','telegram:bulletin-gamma'},groups); self.assertIn({'telegram:wire-two','x:wire-one'},groups); self.assertNotIn({'telegram:delayed-two','x:delayed-one'},groups)
        self.assertEqual(sum(n['count'] for n in res['narratives']),23)
    def test_stance(self): self.assertNotEqual(stance('Acme Bank denies bankruptcy'),stance('Acme Bank is bankrupt'))
    def test_propagation(self):
        res=analyze(demo()); self.assertTrue(any(e['source_platform']=='telegram' and e['target_platform']=='x' and e['kind']=='explicit reference' for e in res['propagation'])); p={r.key:r for r in demo()}
        for n in res['narratives']:
            self.assertEqual(n['earliest_observed'],min(n['post_keys'],key=lambda k:(p[k].timestamp,k)))
        for e in res['propagation']: self.assertGreaterEqual(e['seconds'],0)
    def test_url(self): self.assertEqual(canonical_url('http://example.com/story?utm_source=x&b=2&a=1#top'),'https://example.com/story?a=1&b=2')
    def test_export(self):
        posts=demo(); rep=report(posts,analyze(posts),{'mode':'synthetic'}); self.assertEqual(len(rep['posts']),23)
        with zipfile.ZipFile(io.BytesIO(export_zip(rep))) as z: self.assertIn('propagation.csv',z.namelist()); self.assertEqual(len(json.loads(z.read('report.json'))['posts']),23)
        self.assertIn("'=SUM",csv_bytes([{'text':'=SUM(A1)'}]).decode('utf-8-sig'))
    def test_authorization(self):
        with self.assertRaises(AccessError): x_posts('Acme','2026-11-01','2026-11-07','token')
    def test_x_pagination_and_metadata(self):
        def response(pid,token=None):
            r=Mock(status_code=200); r.json.return_value={'data':[{'id':pid,'text':'Acme Bank','author_id':'u1','created_at':'2026-11-01T10:00:00Z','public_metrics':{'like_count':5},'attachments':{'media_keys':['m1']}}],'includes':{'users':[{'id':'u1','username':'org'}],'media':[{'media_key':'m1','type':'photo','url':'https://example.invalid/photo'}]},'meta':{'next_token':token} if token else {}}; return r
        s=Mock(); s.get.side_effect=[response('1','cursor'),response('2')]; posts,notes=x_posts('Acme Bank','2026-11-01','2026-11-07','mock',20,True,True,s); self.assertEqual(len(posts),2); self.assertEqual(posts[0].engagement['likes'],5); self.assertEqual(posts[0].media[0]['type'],'photo'); self.assertEqual(s.get.call_count,2)
    def test_rate_limit_retry(self):
        s=Mock(); ok=Mock(status_code=200); ok.json.return_value={'data':[]}; s.get.side_effect=[Mock(status_code=429,headers={'Retry-After':'1'}),ok]; sleep=Mock(); self.assertEqual(x_get(s,'recent','mock',{},sleep),{'data':[]}); sleep.assert_called_once_with(1.0)
    def test_long_wait_stops(self):
        s=Mock(); s.get.return_value=Mock(status_code=429,headers={'Retry-After':'120'}); sleep=Mock()
        with self.assertRaises(AccessError): x_get(s,'recent','mock',{},sleep)
        sleep.assert_not_called()
    def test_403_no_retry(self):
        s=Mock(); s.get.return_value=Mock(status_code=403); sleep=Mock()
        with self.assertRaises(AccessError): x_get(s,'all','mock',{},sleep)
        self.assertEqual(s.get.call_count,1)

if __name__=='__main__': unittest.main()
