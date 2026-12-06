"""Local Streamlit dashboard. Run: streamlit run app.py"""
import asyncio, os, json
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
import pandas as pd
import networkx as nx
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv
from ntrace.model import select, bounds, dt, PLATFORMS, PLATFORM_LABELS
from ntrace.collectors import x_posts, telegram_posts, AccessError
from ntrace.additional import meta_posts, youtube_posts
from ntrace.analysis import analyze
from ntrace.io import load_posts, report, csv_bytes, export_zip
from ntrace.factcheck import search as fact_search
from ntrace.html_report import render

ROOT=Path(__file__).parent
load_dotenv(ROOT/'.env')
st.set_page_config(page_title='Narrative Trace | SOCMINT',page_icon='🔎',layout='wide')
st.title('NARRATIVE TRACE 2.0')
st.caption('SOCMINT · Cross-platform narrative analysis · Evidence-backed coordination review')
st.info('Coordination is not proof of malicious intent. Earliest observed is not definitive origin. Use only non-sensitive organizational/event topics and explicitly authorized public data; no private chats or individual targeting.')
mode=st.sidebar.radio('Data source',['Synthetic demo','Authorized JSON import','Authorized live APIs'])
with st.sidebar:
    st.header('Investigation')
    today=datetime.now(timezone.utc).date()
    demo=mode=='Synthetic demo'
    topic=st.text_input('Topic / hashtag',value='Acme Bank' if demo else '',key='topic_'+mode,max_chars=200)
    start=st.date_input('Start date (UTC)',value=date(2026,11,1) if demo else today-timedelta(days=2),key='start_'+mode)
    end=st.date_input('End date (UTC, inclusive)',value=date(2026,11,7) if demo else today,key='end_'+mode)
    platforms=st.multiselect('Platforms',list(PLATFORMS),default=list(PLATFORMS) if demo else ['x','telegram'],format_func=PLATFORM_LABELS.get)
    with st.expander('Analysis settings'):
        nt=st.slider('Narrative text similarity',.15,.85,.38,.01)
        ct=st.slider('Coordination text similarity',.50,1.,.82,.01)
        window=st.slider('Synchronization window (minutes)',1,30,5)
        repeats=st.slider('Minimum distinct repeated bursts',2,5,2)
        st.caption('Bursts must be separated by more than 30 minutes. Thresholds are heuristic, not probabilities.')
    upload=None; permitted=False; x_ok=False; tg_ok=False; x_token=''; tg_hash=''; tg_id=''; channels=[]; archive=False; session_path='.local/telegram'; limit=250; fb_token=fb_id=ig_token=ig_id=yt_key=""; fb_ok=ig_ok=yt_ok=False; graph_version="v27.0"
    if mode=='Authorized JSON import':
        upload=st.file_uploader('Upload authorized JSON',type=['json'])
        permitted=st.checkbox('I have permission to analyze and export this dataset for this purpose.')
        st.caption('See data/synthetic_demo.json for the schema. Topic matching is literal in import mode.')
    if mode=='Authorized live APIs':
        st.warning('API credentials alone do not authorize CTI/SOCMINT use. Obtain explicit permission from each selected platform or a licensed provider before enabling collection.')
        limit=st.number_input('Maximum posts per platform',min_value=10,max_value=2000,value=200,step=10)
        if 'x' in platforms:
            x_token=st.text_input('X Bearer token',value=os.getenv('X_BEARER_TOKEN',''),type='password')
            archive=st.checkbox('Full-archive search (requires entitlement)')
            x_ok=st.checkbox('X has explicitly approved this intelligence use in writing, including analysis/export within the selected scope.')
        if 'telegram' in platforms:
            tg_id=st.text_input('Telegram API ID',value=os.getenv('TG_API_ID',''))
            tg_hash=st.text_input('Telegram API hash',value=os.getenv('TG_API_HASH',''),type='password')
            session_path=st.text_input('Local Telegram session path',value=os.getenv('TG_SESSION_PATH') or '.local/telegram')
            raw_ch=st.text_area('Authorized public broadcast channel usernames (comma or newline separated)',value=os.getenv('TG_CHANNELS',''))
            channels=[s.strip() for s in raw_ch.replace('\n',',').split(',') if s.strip()]
            tg_ok=st.checkbox('Telegram and relevant rights holders have authorized this specific collection, analysis and export.')
            st.caption('First authenticate with python telegram_login.py. No global Telegram search, private groups or personal profiles.')
        if 'facebook' in platforms or 'instagram' in platforms:
            graph_version=st.text_input('Meta Graph API version',value=os.getenv('META_GRAPH_VERSION','v27.0'))
        if 'facebook' in platforms:
            fb_token=st.text_input('Facebook Page access token',value=os.getenv('FB_PAGE_ACCESS_TOKEN',''),type='password')
            fb_id=st.text_input('Facebook Page ID',value=os.getenv('FB_PAGE_ID',''))
            fb_ok=st.checkbox('Facebook Page owner and applicable Meta permissions authorize this collection, analysis and export.')
            st.caption('Only published posts from the specified authorized Page; no Facebook-wide search.')
        if 'instagram' in platforms:
            ig_token=st.text_input('Instagram access token (Facebook Login)',value=os.getenv('IG_ACCESS_TOKEN',''),type='password')
            ig_id=st.text_input('Instagram professional account ID',value=os.getenv('IG_USER_ID',''))
            ig_ok=st.checkbox('Instagram account owner and applicable Meta permissions authorize this collection, analysis and export.')
            st.caption('Only specified linked Business/Creator account media; topic matches captions. No global Instagram search.')
        if 'youtube' in platforms:
            yt_key=st.text_input('YouTube Data API key',value=os.getenv('YOUTUBE_API_KEY',''),type='password')
            yt_ok=st.checkbox('YouTube has authorized this use, including cross-platform aggregation, derived analysis and export.')
            st.caption('Public video title/description search; no comment collection or transcript analysis.')
    run=st.button('Run investigation',type='primary',use_container_width=True)
    if st.button('Clear results and review data',use_container_width=True):
        for k in ['current','reviews','fact_results']:
            st.session_state.pop(k,None)
        st.rerun()

if run:
    try:
        if not topic.strip() or not platforms: raise ValueError('Enter a topic and select at least one platform.')
        if not any(c.isalnum() for c in topic): raise ValueError('Topic must contain a letter or number.')
        bounds(start,end); rows=[]; notes=[]; coverage={}; literal=mode!='Authorized live APIs'
        if demo:
            rows=load_posts((ROOT/'data/synthetic_demo.json').read_text())
            notes.append('Fictional, prebuilt five-platform dataset: 1–7 Nov 2026, Acme Bank; never live social media content.')
        elif mode=='Authorized JSON import':
            if not permitted or not upload: raise ValueError('Provide a JSON file and confirm authorization.')
            if upload.size>25*1024*1024: raise ValueError('Import capped at 25 MB.')
            rows=load_posts(upload.getvalue()); notes.append('Imported dataset; collection completeness and provenance depend on the supplied file.')
        else:
            if 'x' in platforms:
                with st.spinner('Collecting authorized X search results…'):
                    try:
                        data,msg=x_posts(topic,start,end,x_token,int(limit),archive,x_ok); rows.extend(data); notes.extend(msg); coverage['x']={'retrieved':len(data),'status':'partial / warnings' if msg else 'search completed'}
                    except Exception as e:
                        notes.append('X: '+(str(e) if isinstance(e,AccessError) else type(e).__name__)); coverage['x']={'retrieved':0,'status':'failed'}
            if 'telegram' in platforms:
                with st.spinner('Collecting authorized Telegram channel results…'):
                    try:
                        data,msg=asyncio.run(telegram_posts(topic,start,end,tg_id,tg_hash,session_path,channels,int(limit),tg_ok)); rows.extend(data); notes.extend(msg); coverage['telegram']={'retrieved':len(data),'status':'partial / warnings' if msg else 'search completed'}
                    except Exception as e:
                        notes.append('Telegram: '+(str(e) if isinstance(e,AccessError) else type(e).__name__)); coverage['telegram']={'retrieved':0,'status':'failed'}
            for plat,token,account,ok in [('facebook',fb_token,fb_id,fb_ok),('instagram',ig_token,ig_id,ig_ok)]:
                if plat in platforms:
                    with st.spinner(f'Collecting authorized {PLATFORM_LABELS[plat]} records…'):
                        try:
                            data,msg=meta_posts(plat,topic,start,end,token,account,int(limit),ok,graph_version); rows.extend(data); notes.extend(msg); coverage[plat]={'retrieved':len(data),'status':'partial / warnings' if msg else 'scoped scan completed'}
                        except Exception as e:
                            notes.append(plat+': '+(str(e) if isinstance(e,AccessError) else type(e).__name__)); coverage[plat]={'retrieved':0,'status':'failed'}
            if 'youtube' in platforms:
                with st.spinner('Collecting authorized YouTube video metadata…'):
                    try:
                        data,msg=youtube_posts(topic,start,end,yt_key,int(limit),yt_ok); rows.extend(data); notes.extend(msg); coverage['youtube']={'retrieved':len(data),'status':'partial / warnings' if msg else 'search completed'}
                    except Exception as e:
                        notes.append('YouTube: '+(str(e) if isinstance(e,AccessError) else type(e).__name__)); coverage['youtube']={'retrieved':0,'status':'failed'}
            notes.append('Coverage is not exhaustive. Facebook and Instagram are scoped scans with literal local topic matching; X, Telegram and YouTube use provider search semantics. Engagement metrics are not directly comparable across platforms.')
        posts=select(rows,topic,start,end,platforms,literal=literal)
        if len(posts)>4000: raise ValueError('Over 4,000 matching posts; narrow your dates or dataset.')
        for plat in platforms:
            coverage.setdefault(plat,{'status':'synthetic' if demo else 'imported','retrieved':sum(p.platform==plat for p in rows)})
            coverage[plat]['analyzed']=sum(p.platform==plat for p in posts)
        with st.spinner('Clustering narratives and extracting evidence…'):
            result=analyze(posts,nt,ct,window,repeats)
        metadata={'mode':mode,'topic':topic,'start_date_utc':str(start),'end_date_utc_inclusive':str(end),'platforms':platforms,'coverage':coverage,'collection_notes':notes,'facebook_page_scope':fb_id if mode=='Authorized live APIs' and 'facebook' in platforms else None,'instagram_account_scope':ig_id if mode=='Authorized live APIs' and 'instagram' in platforms else None,'telegram_channel_scope':channels if mode=='Authorized live APIs' else None,'x_search_endpoint':('full archive' if archive else 'recent') if mode=='Authorized live APIs' and 'x' in platforms else None}
        st.session_state.current=(posts,result,metadata); st.session_state.reviews={}; st.session_state.pop('fact_results',None)
        # Review widgets must not carry values into a new investigation.
        for k in list(st.session_state):
            if k.startswith('review_') or k in ('raw_filter','raw_pick','narr_pick','edge_pick','match_pick','orig_pick'): del st.session_state[k]
    except Exception as e:
        st.error(str(e) if isinstance(e,(ValueError,AccessError,KeyError)) else f'Investigation failed: {type(e).__name__}')
        st.caption('If displayed, earlier results remain labeled with their original investigation.')

if 'current' not in st.session_state:
    st.markdown('### Start here')
    st.write('Select Synthetic demo and Run investigation for a working, credential-free demonstration. For live use, configure approved API access for each selected platform and a Telegram session if needed. See README.md for setup.')
    st.stop()
posts,res,meta=st.session_state.current
reviews=st.session_state.reviews
st.subheader(meta['topic'])
st.caption(f"{meta['mode']} | {meta['start_date_utc']} to {meta['end_date_utc_inclusive']} UTC | {', '.join(meta['platforms'])}")
for n in meta['collection_notes']: st.warning(n)
with st.expander('Collection coverage and analysis thresholds',expanded=False):
    st.json(meta['coverage']); st.json(res['settings'])
if not posts: st.warning('No matching posts were analyzed. This is not evidence that the topic or coordination is absent. Check coverage and restrictions.')
cols=st.columns(5)
for c,(title,num) in zip(cols,[('Posts',len(posts)),('Accounts / channels',len({p.account for p in posts})),('Narratives',len(res['narratives'])),('Coordination groups',len(res['groups'])),('Reviewed claims',len(reviews))]): c.metric(title,num)
by_key={p.key:p for p in posts}
by_account={p.account:p.account_name for p in posts}

def show_post(key):
    p=by_key.get(key)
    if not p: return
    st.text(f'{p.timestamp} | {p.platform} | {p.account_name}')
    st.text(p.text)
    if p.post_url.startswith(('https://','http://')): st.link_button('Open original post',p.post_url)
    st.json({'engagement':p.engagement,'media':p.media,'account_created_at':p.account_created_at,'references':p.references})

def graph_view(groups):
    g=nx.Graph()
    for group in groups:
        for n in group['accounts']: g.add_node(n,group=group['id'])
        g.add_edges_from(group['edges'])
    if not g: return
    pos=nx.spring_layout(g,seed=23); ex=[]; ey=[]
    for a,b in g.edges:
        ex += [pos[a][0],pos[b][0],None]; ey += [pos[a][1],pos[b][1],None]
    fig=go.Figure(go.Scatter(x=ex,y=ey,mode='lines',line={'width':1,'color':'#8794a7'},hoverinfo='skip'))
    for group in groups:
        nodes=group['accounts']; fig.add_trace(go.Scatter(x=[pos[n][0] for n in nodes],y=[pos[n][1] for n in nodes],mode='markers+text',text=[by_account.get(n,n) for n in nodes],textposition='top center',name=group['id'],marker={'size':15},hovertext=nodes,hoverinfo='text'))
    fig.update_layout(height=480,xaxis={'visible':False},yaxis={'visible':False},margin={'l':10,'r':10,'t':20,'b':20})
    st.plotly_chart(fig,use_container_width=True)

summary,raw,narr,coord,orig,verify,exp=st.tabs(['Overview','Posts & media','Narratives','Coordination','Origin & spread','Verification','Export'])
with summary:
    if posts:
        volume=pd.DataFrame([{'date':dt(p.timestamp).date(),'platform':p.platform,'posts':1} for p in posts]).groupby(['date','platform'],as_index=False).sum()
        st.plotly_chart(px.bar(volume,x='date',y='posts',color='platform',title='Collected posts by day and platform',barmode='group'),use_container_width=True)
        st.dataframe(pd.DataFrame([{'Narrative':n['id'],'Representative excerpt':n['label'],'Posts':n['count'],'Stance hint':n['stance_hint']} for n in res['narratives']]),hide_index=True,use_container_width=True)
    st.caption('Narratives are lexical clusters, not validated claims. Singletons may represent new or poorly grouped themes.')
with raw:
    if posts:
        filt=st.multiselect('Filter platform',meta['platforms'],default=meta['platforms'],key='raw_filter')
        chosen=[p for p in posts if p.platform in filt]
        st.dataframe(pd.DataFrame([{'key':p.key,'platform':p.platform,'account':p.account_name,'time_utc':p.timestamp,'text':p.text,'link':p.post_url,'media_count':len(p.media),'engagement':json.dumps(p.engagement)} for p in chosen]),hide_index=True,use_container_width=True,column_config={'link':st.column_config.LinkColumn('Original post')})
        if chosen:
            pkey=st.selectbox('Inspect post evidence',[p.key for p in chosen],key='raw_pick'); show_post(pkey)
    st.caption('Photos/videos are represented by API media references or original post links; no binary download, OCR or deepfake analysis.')
with narr:
    if res['narratives']:
        ndf=pd.DataFrame([{'narrative':n['id'],'platform':platform,'posts':count} for n in res['narratives'] for platform,count in n['by_platform'].items()])
        st.plotly_chart(px.bar(ndf,x='narrative',y='posts',color='platform',barmode='group',title='Narrative volume per platform'),use_container_width=True)
        daily=pd.DataFrame([{'narrative':n['id'],**r} for n in res['narratives'] for r in n['volume']]); daily['date']=pd.to_datetime(daily['date']); dates=pd.date_range(meta['start_date_utc'],meta['end_date_utc_inclusive'])
        if len(dates)<=366:
            daily=daily.set_index(['narrative','platform','date']).reindex(pd.MultiIndex.from_product([[n['id'] for n in res['narratives']],meta['platforms'],dates],names=['narrative','platform','date']),fill_value=0).reset_index()
        st.plotly_chart(px.line(daily,x='date',y='count',color='narrative',line_dash='platform',markers=True,title='Daily narrative activity'),use_container_width=True)
        nid=st.selectbox('Inspect narrative',[n['id'] for n in res['narratives']],format_func=lambda v:next(n['id']+' — '+n['label'][:100] for n in res['narratives'] if n['id']==v),key='narr_pick')
        n=next(n for n in res['narratives'] if n['id']==nid); st.write('Representative excerpt:',n['label']); st.write('Stance hint:',n['stance_hint']); st.write('Verification:',reviews.get(nid,{}).get('verdict','Unverified'))
        st.dataframe(pd.DataFrame([{'post':k,'account':by_key[k].account_name,'text':by_key[k].text,'date':by_key[k].timestamp,'link':by_key[k].post_url} for k in n['post_keys']]),hide_index=True,use_container_width=True)
with coord:
    st.caption('Repeated synchronized near-duplicates produce graph edges. Shared URLs are supporting evidence, not proof. Single-burst matches appear in the evidence table but not the network.')
    graph_view(res['groups'])
    if not res['groups']: st.info('No group met the repeated-pattern threshold.')
    if res['groups']:
        st.dataframe(pd.DataFrame([{'group':g['id'],'accounts':', '.join(g['accounts']),'direct_edges':g['edge_count'],'reason':g['reason']} for g in res['groups']]),hide_index=True,use_container_width=True)
    if res['account_edges']:
        st.dataframe(pd.DataFrame([{k:v for k,v in e.items() if k!='evidence'} for e in res['account_edges']]),hide_index=True,use_container_width=True)
        idx=st.selectbox('Inspect account-pair evidence',range(len(res['account_edges'])),format_func=lambda i:res['account_edges'][i]['account_a']+' ↔ '+res['account_edges'][i]['account_b'],key='edge_pick'); edge=res['account_edges'][idx]
        st.write(edge['reason']); st.dataframe(pd.DataFrame(edge['evidence']),hide_index=True,use_container_width=True)
        idx2=st.selectbox('Matched post pair',range(len(edge['evidence'])),format_func=lambda i:f"{edge['evidence'][i]['post_a']} / {edge['evidence'][i]['post_b']}",key='match_pick'); match=edge['evidence'][idx2]
        c1,c2=st.columns(2)
        with c1: show_post(match['post_a'])
        with c2: show_post(match['post_b'])
with orig:
    if res['narratives']:
        nid=st.selectbox('Narrative timeline',[n['id'] for n in res['narratives']],format_func=lambda v:next(n['id']+' — '+n['label'][:100] for n in res['narratives'] if n['id']==v),key='orig_pick'); n=next(n for n in res['narratives'] if n['id']==nid)
        st.markdown('**Earliest observed post in selected dataset**'); show_post(n['earliest_observed'])
        st.write('Earliest per platform:',n['earliest_by_platform'])
        st.dataframe(pd.DataFrame([{'timestamp':by_key[k].timestamp,'platform':by_key[k].platform,'account':by_key[k].account_name,'text':by_key[k].text,'url':by_key[k].post_url} for k in n['post_keys']]),hide_index=True,use_container_width=True)
        evidence=[e for e in res['propagation'] if nid in (e['source_narrative'],e['target_narrative'])]
        if evidence: st.dataframe(pd.DataFrame(evidence),hide_index=True,use_container_width=True)
        else: st.info('No observed propagation references or qualifying cross-platform analogues.')
        st.caption('Explicit references establish a link, not necessarily causality. Possible analogues are similarity-based hypotheses only.')
with verify:
    st.write('Record a specific factual claim and evidence. Candidate fact checks are not automatically treated as truth. Do not send platform content to external services without authorization.')
    if res['narratives']:
        nid=st.selectbox('Narrative to review',[n['id'] for n in res['narratives']],format_func=lambda v:next(n['id']+' — '+n['label'][:100] for n in res['narratives'] if n['id']==v),key='review_pick')
        saved=reviews.get(nid,{})
        with st.form('review_'+nid):
            claim=st.text_area('Specific factual claim (analyst-written)',value=saved.get('claim',''),key='review_claim_'+nid)
            options=['Unverified','Supported','Contradicted','Misleading context','Not a factual claim']
            verdict=st.selectbox('Analyst assessment',options,index=options.index(saved.get('verdict','Unverified')),key='review_verdict_'+nid)
            evidence=st.text_area('Independent evidence URL(s), one per line',value='\n'.join(saved.get('evidence_urls',[])),key='review_evidence_'+nid)
            rationale=st.text_area('Rationale, source date and context',value=saved.get('rationale',''),key='review_rationale_'+nid)
            if st.form_submit_button('Save analyst review'):
                links=[l.strip() for l in evidence.splitlines() if l.strip()]
                if not claim.strip() or (verdict!='Unverified' and not rationale.strip()) or (verdict in ('Supported','Contradicted','Misleading context') and (not links or not all(l.startswith(('https://','http://')) for l in links))): st.error('Enter a claim, rationale for a verdict, and independent evidence URLs for factual assessments.')
                else:
                    reviews[nid]={'claim':claim,'verdict':verdict,'evidence_urls':links,'rationale':rationale,'reviewed_at':datetime.now(timezone.utc).isoformat(),'method':'analyst review'}; st.success('Review saved.')
        if reviews: st.json(reviews)
    with st.expander('Optional Google Fact Check candidate search'):
        key=st.text_input('Fact Check API key',value=os.getenv('FACT_CHECK_API_KEY',''),type='password')
        query=st.text_input('Analyst-written public query',value=meta['topic'])
        if st.button('Search fact checks'):
            if not key or not query.strip(): st.error('Enter key and query.')
            elif meta['mode']=='Synthetic demo': st.info('The fictional demo has no real-world fact-check source; use Unverified.')
            else:
                try: st.session_state.fact_results=fact_search(query,key)
                except Exception as e: st.error(str(e) if isinstance(e,ValueError) else 'Fact Check request failed.')
        if 'fact_results' in st.session_state:
            candidates=st.session_state.fact_results
            if candidates: st.dataframe(pd.DataFrame(candidates),hide_index=True,use_container_width=True)
            else: st.info('No candidate result; the claim remains unverified.')
with exp:
    st.write('Exports contain public source records and evidence. Share only where explicitly permitted; respect deletions and retention obligations.')
    rep=report(posts,res,meta,reviews)
    rep['narratives']=[n|{'verification':reviews.get(n['id'],{}).get('verdict','Unverified')} for n in res['narratives']]
    st.download_button('Download complete JSON',json.dumps(rep,indent=2,ensure_ascii=False),'narrative_trace.json','application/json')
    st.download_button('Download standalone HTML report',render(rep),'narrative_trace.html','text/html')
    st.download_button('Download posts CSV',csv_bytes(rep['posts']),'posts.csv','text/csv')
    st.download_button('Download all reports (ZIP: JSON + CSVs + HTML)',export_zip(rep),'narrative_trace_report.zip','application/zip')
    st.caption('CSV cells beginning with formula characters are escaped to reduce spreadsheet formula injection.')
