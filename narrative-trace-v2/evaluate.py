import json
from pathlib import Path
from itertools import combinations
from ntrace.io import load_posts
from ntrace.model import select, PLATFORMS
from ntrace.analysis import analyze
root=Path(__file__).parent
truth=json.loads((root/'data/ground_truth.json').read_text()); posts=select(load_posts((root/'data/synthetic_demo.json').read_text()),truth['topic'],truth['start'],truth['end'],PLATFORMS)
res=analyze(posts)
positive={tuple(sorted(p)) for p in truth['positive_pairs']}; predicted={tuple(sorted((e['account_a'],e['account_b']))) for e in res['account_edges'] if e['status']=='repeated pattern'}
universe=set(combinations(sorted({p.account for p in posts}),2)); tp=len(predicted&positive); fp=len(predicted-positive); fn=len(positive-predicted); tn=len(universe-(predicted|positive)); precision=tp/(tp+fp) if tp+fp else 0; recall=tp/(tp+fn) if tp+fn else 0
out={'dataset':'synthetic only, not real-world accuracy','posts':len(posts),'accounts':len({p.account for p in posts}),'account_pairs':len(universe),'tp':tp,'fp':fp,'fn':fn,'tn':tn,'precision':precision,'recall':recall,'f1':2*precision*recall/(precision+recall) if precision+recall else 0,'accuracy':(tp+tn)/len(universe),'false_positives':sorted(predicted-positive),'false_negatives':sorted(positive-predicted),'settings':res['settings']}
print(json.dumps(out,indent=2)); (root/'docs/evaluation.json').write_text(json.dumps(out,indent=2))
