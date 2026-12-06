import csv, io, json, zipfile
from pathlib import Path
from datetime import datetime, timezone
from .model import Post

def load_posts(raw):
    data=json.loads(raw)
    if isinstance(data,dict): data=data['posts']
    if not isinstance(data,list): raise ValueError('Expected JSON array or object with posts array.')
    return [Post.from_dict(x) for x in data]

def report(posts, result, metadata, reviews=None):
    return {'schema_version':'2.0','generated_at':datetime.now(timezone.utc).isoformat(),'investigation':metadata,'posts':[p.to_dict()|{'narrative_id':result['post_narratives'].get(p.key)} for p in posts],**result,'reviews':reviews or {},'caveats':['Earliest observed in dataset is not definitive origin.','Coordination signals are not proof of common ownership or malicious intent.','Claim status needs independent evidence; no automated truth verdict.','Media references do not imply analysis of image/video content.']}

def safe_cell(v):
    if isinstance(v,(list,dict)): v=json.dumps(v,ensure_ascii=False)
    if v is None: return ''
    if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@','\t','\r','\n')): return "'"+v
    return v

def csv_bytes(rows):
    out=io.StringIO(); keys=list(dict.fromkeys(k for r in rows for k in r))
    if keys:
        w=csv.DictWriter(out,fieldnames=keys); w.writeheader(); w.writerows({k:safe_cell(v) for k,v in r.items()} for r in rows)
    return out.getvalue().encode('utf-8-sig')

def export_zip(rep):
    f=io.BytesIO()
    with zipfile.ZipFile(f,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('report.json',json.dumps(rep,ensure_ascii=False,indent=2))
        from .html_report import render
        z.writestr('report.html',render(rep))
        for name in ('posts','narratives','groups','account_edges','propagation'):
            z.writestr(name+'.csv',csv_bytes(rep[name]))
        z.writestr('reviews.csv',csv_bytes([{'narrative_id':k,**v} for k,v in rep['reviews'].items()]))
    return f.getvalue()
