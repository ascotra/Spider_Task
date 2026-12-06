"""Deterministic evidence-based narrative and coordination analysis (no external AI)."""
from collections import Counter, defaultdict
from itertools import combinations
from hashlib import sha256
import re, unicodedata
import networkx as nx
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from .model import URL_RE, dt, canonical_url


def normalize(text):
    text=unicodedata.normalize('NFKC', text).casefold()
    text=URL_RE.sub(' ',text)
    return ' '.join(re.findall(r'\w+',text))

def stance(text):
    if re.search(r'\b(false|denies|denied|debunked|not true|no evidence|no bankruptcy|incorrect|untrue|refutes|did not|not insolvent)\b',text,re.I): return 'possible refutation'
    if re.search(r'\b(alleged|allegedly|rumou?r|reportedly|claims?|unconfirmed|according to)\b',text,re.I): return 'reported / attributed'
    return 'unclear / assertion'

def text_matrix(texts, analyzer='char_wb'):
    if not any(texts): return np.zeros((len(texts),len(texts)),dtype=np.float32)
    try:
        v=TfidfVectorizer(analyzer=analyzer,ngram_range=(3,5) if analyzer=='char_wb' else (1,2),dtype=np.float32,sublinear_tf=True).fit_transform(texts)
        return cosine_similarity(v)
    except ValueError: return np.zeros((len(texts),len(texts)),dtype=np.float32)

def narrative_groups(posts, sim, threshold=.38):
    # Complete-link greedy grouping: a new post must match every existing member.
    groups=[]
    for i,p in enumerate(posts):
        s=stance(p.text); choices=[]
        if normalize(p.text):
            for j, g in enumerate(groups):
                if g['stance']!=s: continue
                minimum=min(float(sim[i,k]) for k in g['indices'])
                if minimum>=threshold: choices.append((minimum,j))
        if choices: groups[max(choices)[1]]['indices'].append(i)
        else: groups.append({'indices':[i],'stance':s})
    result=[]; mapping={}
    for g in sorted(groups,key=lambda x:(-len(x['indices']),x['indices'][0])):
        ix=g['indices']; members=[posts[i] for i in ix]; nid=f'N{len(result)+1:03}'
        representative=ix[int(np.argmax(sim[np.ix_(ix,ix)].mean(axis=1)))]
        label=posts[representative].text.replace('\n',' ')[:160] or '[media only / no text]'
        by_day=Counter((dt(p.timestamp).date().isoformat(),p.platform) for p in members)
        earliest={}
        for p in members: earliest.setdefault(p.platform,p.key)
        result.append({'id':nid,'label':label,'stance_hint':g['stance'],'count':len(ix),'post_keys':[p.key for p in members],'by_platform':dict(Counter(p.platform for p in members)), 'volume':[{'date':d,'platform':s,'count':n} for (d,s),n in sorted(by_day.items())], 'earliest_observed':members[0].key,'earliest_by_platform':earliest,'verification':'unverified'})
        mapping.update({p.key:nid for p in members})
    return result,mapping

def coordination(posts, sim, similarity=.82, minutes=5, min_events=2):
    # Candidate account pairs arise from repeated synchronized, similar messages.
    # Events are separated by >30 minutes; repeat copies in a burst count only once.
    pair_events=defaultdict(list); norm=[normalize(p.text) for p in posts]; norm_by_key={p.key:t for p,t in zip(posts,norm)}; timestamps=[dt(p.timestamp) for p in posts]
    for i,p in enumerate(posts):
        for j in range(i+1,len(posts)):
            q=posts[j]; delta=(timestamps[j]-timestamps[i]).total_seconds()
            if delta>minutes*60: break
            if p.account==q.account or min(len(norm[i]),len(norm[j]))<25: continue
            score=1.0 if norm[i]==norm[j] else float(sim[i,j])
            if score<similarity: continue
            key=tuple(sorted((p.account,q.account)))
            shared=sorted(set(p.links)&set(q.links))
            pair_events[key].append({'post_a':p.key,'post_b':q.key,'timestamp':p.timestamp,'seconds_apart':int(delta),'text_similarity':round(score,4),'exact_text':norm[i]==norm[j],'shared_urls':shared})
    edges=[]; graph=nx.Graph()
    for (a,b),events in sorted(pair_events.items()):
        bursts=[]
        for e in events:
            if not bursts or (dt(e['timestamp'])-dt(bursts[-1]['timestamp'])).total_seconds()>1800: bursts.append(e)
        distinct={norm_by_key[e['post_a']] for e in bursts}
        repeated=len(bursts)>=min_events and len(distinct)>=min_events
        # Single burst remains a review lead, not a group edge by default.
        reason=f'{len(events)} matched post pairs; {len(bursts)} separated bursts; {len(distinct)} distinct texts; similarity >= {similarity:.2f}; <= {minutes} min.'
        edge={'account_a':a,'account_b':b,'matched_pairs':len(events),'burst_count':len(bursts),'distinct_texts':len(distinct),'shared_url_count':len({u for e in events for u in e['shared_urls']}),'status':'repeated pattern' if repeated else 'single / insufficient pattern','reason':reason,'evidence':events}
        edges.append(edge)
        if repeated: graph.add_edge(a,b,weight=len(bursts))
    groups=[]
    for nodes in sorted(nx.connected_components(graph),key=lambda c:(-len(c),sorted(c))):
        inside=[e for e in edges if e['status']=='repeated pattern' and e['account_a'] in nodes and e['account_b'] in nodes]
        groups.append({'id':f'C{len(groups)+1:03}','accounts':sorted(nodes),'edges':[[e['account_a'],e['account_b']] for e in inside],'edge_count':len(inside),'reason':'Connected through repeated synchronized text patterns; indirect members may not share a direct link. Legitimate syndication or shared source remains possible.'})
    return groups,edges


def propagation(posts,mapping,sim):
    by_key={p.key:p for p in posts}; by_url={canonical_url(p.post_url):p for p in posts}; edges=[]; seen=set()
    def add(a,b,kind,detail):
        k=(a.key,b.key,kind)
        if a.key!=b.key and dt(a.timestamp)<=dt(b.timestamp) and k not in seen:
            seen.add(k); edges.append({'source':a.key,'target':b.key,'source_platform':a.platform,'target_platform':b.platform,'source_narrative':mapping[a.key],'target_narrative':mapping[b.key],'kind':kind,'detail':detail,'seconds':int((dt(b.timestamp)-dt(a.timestamp)).total_seconds())})
    for j,p in enumerate(posts):
        for ref in p.references:
            if ref.get('target') in by_key: add(by_key[ref['target']],p,'explicit reference',ref.get('type','reference'))
        for link in p.links:
            if link in by_url: add(by_url[link],p,'explicit link',link)
        # Only one nearest earlier cross-platform analogue per post; not a causal edge.
        candidates=[i for i in range(j) if posts[i].platform!=p.platform and mapping[posts[i].key]==mapping[p.key] and (dt(p.timestamp)-dt(posts[i].timestamp)).total_seconds()<=86400 and float(sim[i,j])>=.65]
        if candidates:
            i=max(candidates,key=lambda i:(float(sim[i,j]),i))
            add(posts[i],p,'possible analogue',f'Text similarity {float(sim[i,j]):.2f}; chronological association only')
    return edges

def analyze(posts,narrative_threshold=.38,similarity=.82,minutes=5,min_events=2):
    posts=sorted(posts,key=lambda p:(dt(p.timestamp),p.key))
    if not posts: return {'narratives':[],'groups':[],'account_edges':[],'propagation':[],'post_narratives':{},'settings':{'narrative_threshold':narrative_threshold,'similarity':similarity,'minutes':minutes,'min_events':min_events}}
    if len(posts)>4000: raise ValueError('Analysis capped at 4,000 posts per run.')
    texts=[normalize(p.text) for p in posts]; sim=text_matrix(texts)
    narratives,mapping=narrative_groups(posts,sim,narrative_threshold)
    groups,edges=coordination(posts,sim,similarity,minutes,min_events)
    return {'narratives':narratives,'groups':groups,'account_edges':edges,'propagation':propagation(posts,mapping,sim),'post_narratives':mapping,'settings':{'narrative_threshold':narrative_threshold,'similarity':similarity,'minutes':minutes,'min_events':min_events}}
