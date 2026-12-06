import unittest
from unittest.mock import Mock
from pathlib import Path
from ntrace.additional import meta_posts, youtube_posts, get_json
from ntrace.collectors import AccessError
from ntrace.model import PLATFORMS, select
from ntrace.io import load_posts, report, export_zip
from ntrace.analysis import analyze

START='2026-11-01'; END='2026-11-07'; T='2026-11-01T10:00:00Z'
def response(body,status=200):
    r=Mock(status_code=status,headers={}); r.json.return_value=body; return r

class AdditionalTests(unittest.TestCase):
    def test_gates(self):
        s=Mock()
        for p in ('facebook','instagram'):
            with self.assertRaises(AccessError): meta_posts(p,'Acme Bank',START,END,'secret','123',session=s)
        with self.assertRaises(AccessError): youtube_posts('Acme Bank',START,END,'secret',session=s)
        s.get.assert_not_called()
    def test_facebook(self):
        s=Mock(); row={'id':'123_1','created_time':T,'message':'Acme Bank story','permalink_url':'https://www.facebook.com/123/posts/1','reactions':{'summary':{'total_count':7}},'shares':{'count':2}}
        s.get.side_effect=[response({'data':[row,dict(row,id='2',message='unrelated')],'paging':{'next':'https://evil.invalid/?token=secret','cursors':{'after':'cursor'}}}),response({'data':[row,dict(row,id='3')]})]
        p,n=meta_posts('facebook','Acme Bank',START,END,'secret','123',approved=True,session=s)
        self.assertEqual(len(p),2); self.assertEqual(p[0].engagement['reactions'],7); self.assertIsNone(p[0].engagement['comments']); self.assertTrue(all(c.args[0].startswith('https://graph.facebook.com/') for c in s.get.call_args_list)); self.assertEqual(s.get.call_args.kwargs['params']['after'],'cursor')
    def test_instagram(self):
        s=Mock(); s.get.return_value=response({'data':[{'id':'1','timestamp':T,'caption':'Acme Bank','permalink':'https://www.instagram.com/p/abc/','username':'org','like_count':4,'media_type':'CAROUSEL_ALBUM','children':{'data':[{'media_type':'IMAGE','media_url':'https://example.invalid/1'},{'media_type':'VIDEO','thumbnail_url':'https://example.invalid/2'}]}}]})
        p,n=meta_posts('instagram','Acme Bank',START,END,'secret','123',approved=True,session=s)
        self.assertEqual(len(p[0].media),2); self.assertEqual(p[0].engagement['likes'],4); self.assertTrue(s.get.call_args.args[0].endswith('/media'))
    def test_youtube(self):
        s=Mock(); item={'id':'abc','snippet':{'title':'Acme Bank','description':'News','publishedAt':T,'channelId':'UCabc','channelTitle':'Org','thumbnails':{'high':{'url':'https://example.invalid/image'}}},'statistics':{'viewCount':'42'},'status':{'privacyStatus':'public'}}
        s.get.side_effect=[response({'items':[{'id':{'videoId':'abc'}},{'id':{'videoId':'private'}}]}),response({'items':[item,dict(item,id='private',status={'privacyStatus':'private'})]})]
        p,n=youtube_posts('Acme Bank',START,END,'secret',approved=True,session=s)
        self.assertEqual(len(p),1); self.assertEqual(p[0].engagement['views'],42); self.assertIsNone(p[0].engagement['likes']); self.assertTrue(s.get.call_args.args[0].endswith('/videos'))
    def test_secret_safe_error(self):
        s=Mock(); s.get.return_value=response({'error':{'code':190,'message':'token=SECRET'}},400)
        with self.assertRaises(AccessError) as cm: get_json(s,'https://graph.facebook.com/v27.0/123/media',{},'Instagram')
        self.assertNotIn('SECRET',str(cm.exception)); self.assertIn('190',str(cm.exception))
    def test_quota(self):
        s=Mock(); s.get.return_value=response({'error':{'errors':[{'reason':'quotaExceeded'}]}},403)
        with self.assertRaisesRegex(AccessError,'quota'): get_json(s,'https://www.googleapis.com/youtube/v3/search',{},'YouTube')
        self.assertEqual(s.get.call_count,1)
    def test_partial(self):
        s=Mock(); s.get.side_effect=[response({'data':[{'id':'1','created_time':T,'message':'Acme Bank','permalink_url':'https://www.facebook.com/123/posts/1'}],'paging':{'next':'x','cursors':{'after':'c'}}}),response({'error':{'code':190}},400)]
        p,n=meta_posts('facebook','Acme Bank',START,END,'secret','123',approved=True,session=s)
        self.assertEqual(len(p),1); self.assertIn('Partial',n[0])
    def test_five_platform_pipeline(self):
        root=Path(__file__).resolve().parents[1]; posts=select(load_posts((root/'data/synthetic_demo.json').read_text()),'Acme Bank',START,END,PLATFORMS)
        self.assertEqual(set(p.platform for p in posts),set(PLATFORMS)); self.assertEqual(len(posts),35)
        r=analyze(posts); self.assertTrue(any(len(g['accounts'])==6 for g in r['groups'])); self.assertTrue(any(e['target_platform']=='youtube' for e in r['propagation'])); self.assertTrue(export_zip(report(posts,r,{'mode':'synthetic'})))
