"""Fictional organizational accounts only. Reproducible labeled demo."""
import json
from pathlib import Path
from datetime import datetime,timedelta,timezone
BASE=datetime(2026,11,1,9,tzinfo=timezone.utc)
rows=[]
def post(platform,acct,minutes,text,links=(),refs=(),media=None):
    pid=str(len(rows)+1); key=f'{platform}:{pid}'
    url=f'https://example.invalid/{platform}/{acct}/{pid}'
    rows.append(dict(platform=platform,post_id=pid,account_id=acct,account_name=acct,text=text,timestamp=(BASE+timedelta(minutes=minutes)).isoformat(),post_url=url,media=media or [],engagement={'views':100+len(rows)*13,'likes':len(rows)*2,'shares':None},account_created_at=None,links=list(links),references=list(refs)))
    return key,url
# Positive group: three fictional publishers, three repeated and distinct bursts.
for k,msg in enumerate(['Acme Bank faces insolvency according to an anonymous internal memo.','Acme Bank emergency liquidation plans have been circulated to creditors.','Acme Bank is preparing bankruptcy filings after a reported capital shortfall.']):
    a,url=post('telegram','bulletin-alpha',k*1440,msg,['https://example.invalid/memo'])
    post('x','bulletin-beta',k*1440+1,msg,['https://example.invalid/memo',url],[{'type':'citation','target':a}])
    post('telegram','bulletin-gamma',k*1440+3,msg,['https://example.invalid/memo'])
# Legitimate syndication is a known false positive if the detector equates patterns to malicious coordination.
for k,msg in enumerate(['Acme Bank announces scheduled maintenance on Saturday for mobile services.','Acme Bank publishes a revised customer service schedule for the holiday.']):
    post('x','wire-one',k*1440+60,msg,['https://example.invalid/press'])
    post('telegram','wire-two',k*1440+61,msg,['https://example.invalid/press'])
# Known coordinated pair deliberately outside synchronization window (false negative).
for k,msg in enumerate(['Acme Bank withdrawal limits will change tomorrow, an anonymous claim says.','Acme Bank customers may face a new cash withdrawal ceiling, unverified claims say.']):
    post('x','delayed-one',k*1440+120,msg)
    post('telegram','delayed-two',k*1440+140,msg)
# Independent content and explicit counter-narrative.
post('x','acme-official',180,'Acme Bank denies bankruptcy rumours. The alleged memo is false.')
post('telegram','consumer-news',220,'Acme Bank denies bankruptcy rumours and says the alleged memo is false.')
post('x','independent-news',300,'Acme Bank opens a new branch in the city centre.')
post('telegram','regional-news',320,'Acme Bank opens a new branch in the city centre.')
post('x','market-desk',1500,'Acme Bank shares traded higher after earnings results.')
post('telegram','service-desk',1600,'Acme Bank publishes tips for avoiding phishing messages.',media=[{'type':'photo','url':None,'source_post_url':'https://example.invalid/media'}])
post('x','other-topic',1700,'An unrelated technology story.')
# Extra fictional platforms: shared public claims and independent coverage.
for k,msg in enumerate(['Acme Bank faces insolvency according to an anonymous internal memo.','Acme Bank emergency liquidation plans have been circulated to creditors.','Acme Bank is preparing bankruptcy filings after a reported capital shortfall.']):
    post('facebook','bulletin-delta',k*1440+2,msg,['https://example.invalid/memo'])
    post('instagram','bulletin-epsilon',k*1440+4,msg,['https://example.invalid/memo'])
    post('youtube','bulletin-zeta',k*1440+5,msg,['https://example.invalid/memo'],media=[{'type':'video','source_post_url':'https://example.invalid/video'}])
post('facebook','community-page',550,'Acme Bank publishes a new customer safety guide.')
post('instagram','local-news',620,'Acme Bank opens a new branch in the city centre.',media=[{'type':'image','source_post_url':'https://example.invalid/photo'}])
post('youtube','finance-news',700,'Acme Bank denies bankruptcy rumours. The alleged memo is false.')
root=Path(__file__).parent
(root/'synthetic_demo.json').write_text(json.dumps({'synthetic':True,'posts':rows},indent=2))
truth=[['telegram:bulletin-alpha','x:bulletin-beta'],['telegram:bulletin-alpha','telegram:bulletin-gamma'],['x:bulletin-beta','telegram:bulletin-gamma'],['x:delayed-one','telegram:delayed-two']]
from itertools import combinations
campaign=['telegram:bulletin-alpha','x:bulletin-beta','telegram:bulletin-gamma','facebook:bulletin-delta','instagram:bulletin-epsilon','youtube:bulletin-zeta']
truth=[list(x) for x in combinations(campaign,2)]+[['x:delayed-one','telegram:delayed-two']]
(root/'ground_truth.json').write_text(json.dumps({'topic':'Acme Bank','start':'2026-11-01','end':'2026-11-07','positive_pairs':truth,'note':'Synthetic intentional campaign membership; wire-one/wire-two are independently republishing the same authorized press releases, not campaign members.'},indent=2))
