"""Optional candidate fact-check retrieval. Never maps third-party ratings to truth automatically."""
import requests

def search(topic,key):
    r=requests.get('https://factchecktools.googleapis.com/v1alpha1/claims:search',params={'query':topic,'key':key,'pageSize':10},timeout=15)
    if r.status_code!=200: raise ValueError(f'Fact Check API HTTP {r.status_code}; check key and quota.')
    return [{'claim':c.get('text'),'claimant':c.get('claimant'),'publisher':v.get('publisher',{}).get('name'),'rating_as_published':v.get('textualRating'),'url':v.get('url'),'review_date':v.get('reviewDate')} for c in r.json().get('claims',[]) for v in c.get('claimReview',[])]
