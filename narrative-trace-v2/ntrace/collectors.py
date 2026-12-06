"""Official API access only; no bypasses, no private content, bounded retries."""
import time, re
from datetime import datetime, timedelta, timezone
import requests
from .model import Post, bounds, dt, stamp, urls

class AccessError(Exception): pass

def x_get(session, endpoint, token, params, sleep=time.sleep):
    for attempt in range(3):
        try:
            r=session.get('https://api.x.com/2/tweets/search/'+endpoint, headers={'Authorization':'Bearer '+token},params=params,timeout=25)
        except requests.RequestException:
            if attempt==2: raise AccessError('X network request failed after retries.') from None
            sleep(2**attempt); continue
        if r.status_code==200: return r.json()
        if r.status_code in (401,403,402): raise AccessError(f'X HTTP {r.status_code}: check token, approved use, billing and endpoint entitlement.')
        if r.status_code==429 or r.status_code>=500:
            try: delay=max(1,float(r.headers.get('Retry-After',2**attempt)))
            except ValueError: delay=2**attempt
            if r.status_code==429 and r.headers.get('x-rate-limit-reset'):
                try: delay=max(delay,float(r.headers['x-rate-limit-reset'])-time.time())
                except ValueError: pass
            if attempt==2 or delay>30: raise AccessError(f'X HTTP {r.status_code}: retry later (server wait {delay:.0f}s); no bypass attempted.')
            sleep(delay); continue
        raise AccessError(f'X HTTP {r.status_code}: invalid request or unavailable service.')

def x_posts(topic,start,end,token,limit=250,archive=False,approved=False,session=None):
    if not approved: raise AccessError('Written authorization for this intelligence use is required.')
    if not token: raise AccessError('Enter an X app Bearer token.')
    a,b=bounds(start,end); now=datetime.now(timezone.utc)
    b=min(b, now-timedelta(seconds=30))
    if not archive and a<now-timedelta(days=7): raise AccessError('Recent search covers the last seven days. Select full archive if entitled, or narrow the date range.')
    if a>=b: raise AccessError('No elapsed time in selected date range.')
    if not 1<=limit<=2000: raise ValueError('Limit must be 1–2000.')
    query='"'+topic.replace('"',' ').replace('\\',' ').strip()+'"'
    params={'query':query,'start_time':stamp(a),'end_time':stamp(b),'max_results':min(100,max(10,limit)), 'tweet.fields':'id,text,author_id,created_at,public_metrics,entities,attachments,referenced_tweets','expansions':'author_id,attachments.media_keys','user.fields':'id,name,username,created_at','media.fields':'media_key,type,url,preview_image_url,variants'}
    rows=[]; notes=[]; seen_tokens=set(); sess=session or requests.Session()
    try:
        while len(rows)<limit:
            try: page=x_get(sess,'all' if archive else 'recent',token,params)
            except AccessError as e:
                if not rows: raise
                notes.append('Partial X results: '+str(e)); break
            inc=page.get('includes',{}); users={u['id']:u for u in inc.get('users',[])}; media={m['media_key']:m for m in inc.get('media',[])}
            if page.get('errors'): notes.append('X returned partial expansion errors; some metadata may be missing.')
            for t in page.get('data',[]):
                if not t.get('author_id') or not t.get('created_at'): continue
                u=users.get(t['author_id'],{}); pm=t.get('public_metrics',{}); pid=t['id']
                pmedia=[]
                for k in t.get('attachments',{}).get('media_keys',[]):
                    m=media.get(k,{}); variants=[v for v in m.get('variants',[]) if v.get('content_type')=='video/mp4' and v.get('url')]
                    video=max(variants,key=lambda v:v.get('bit_rate',0))['url'] if variants else None
                    pmedia.append({'type':m.get('type','unknown'),'url':m.get('url') or video,'preview_url':m.get('preview_image_url'),'source_post_url':f'https://x.com/i/web/status/{pid}'})
                ext=[e.get('expanded_url') or e.get('url') for e in t.get('entities',{}).get('urls',[]) if e.get('expanded_url') or e.get('url')]
                text=t.get('text',''); rows.append(Post('x',pid,t['author_id'],u.get('username',t['author_id']),text,stamp(t['created_at']),f'https://x.com/i/web/status/{pid}',pmedia,{'likes':pm.get('like_count'),'replies':pm.get('reply_count'),'reposts':pm.get('retweet_count'),'quotes':pm.get('quote_count'),'views':pm.get('impression_count')},u.get('created_at'),urls(text,ext),[{'type':r['type'],'target':'x:'+r['id']} for r in t.get('referenced_tweets',[])],stamp(now)))
                if len(rows)>=limit: break
            nxt=page.get('meta',{}).get('next_token')
            if not nxt: break
            if nxt in seen_tokens: notes.append('Repeated pagination cursor; stopped.'); break
            seen_tokens.add(nxt); params['next_token']=nxt
        if len(rows)>=limit: notes.append('X result cap reached; dataset may be incomplete.')
    finally:
        if session is None: sess.close()
    return rows,notes

async def telegram_posts(topic,start,end,api_id,api_hash,session_path,channels,limit=250,approved=False):
    if not approved: raise AccessError('Telegram collection and analysis permission required.')
    if not api_id or not api_hash: raise AccessError('Enter Telegram API ID and hash.')
    if not channels: raise AccessError('Configure at least one authorized public channel username.')
    if not 1<=limit<=2000: raise ValueError('Limit must be 1–2000.')
    from telethon import TelegramClient, errors, types
    a,b=bounds(start,end); rows=[]; notes=[]
    client=TelegramClient(str(session_path),int(api_id),api_hash,flood_sleep_threshold=0,request_retries=1,connection_retries=1,timeout=20)
    try:
        await client.connect()
        if not await client.is_user_authorized(): raise AccessError('Telegram session not authorized. Run python telegram_login.py locally first.')
        for raw in dict.fromkeys(channels):
            name=raw.strip().removeprefix('https://t.me/').lstrip('@').rstrip('/')
            if not re.fullmatch(r'[A-Za-z0-9_]{5,32}',name): notes.append('Skipped invalid public channel username.'); continue
            try:
                entity=await client.get_entity(name)
                if not isinstance(entity,types.Channel) or not entity.broadcast or not entity.username: notes.append(f'Skipped @{name}: not a public broadcast channel.'); continue
                async for m in client.iter_messages(entity,search=topic,offset_date=b,limit=limit-len(rows),wait_time=1):
                    if not m.date or dt(m.date)<a: break
                    if dt(m.date)>=b: continue
                    text=m.message or ''; post_url=f'https://t.me/{entity.username}/{m.id}'
                    media=[]
                    if m.photo: media.append({'type':'photo','url':None,'source_post_url':post_url})
                    elif m.video: media.append({'type':'video','url':None,'source_post_url':post_url})
                    elif m.document: media.append({'type':'document','url':None,'source_post_url':post_url})
                    ext=[]
                    for e in m.entities or []:
                        if isinstance(e,types.MessageEntityTextUrl): ext.append(e.url)
                    refs=[]; f=m.fwd_from
                    if f and isinstance(f.from_id,types.PeerChannel) and f.channel_post: refs.append({'type':'forward','target':f'telegram:{f.from_id.channel_id}/{f.channel_post}'})
                    reactions=sum(x.count for x in m.reactions.results) if m.reactions else None
                    rows.append(Post('telegram',f'{entity.id}/{m.id}',str(entity.id),entity.username,text,stamp(m.date),post_url,media,{'views':m.views,'forwards':m.forwards,'replies':m.replies.replies if m.replies else None,'reactions':reactions},None,urls(text,ext),refs,stamp(datetime.now(timezone.utc))))
                    if len(rows)>=limit: break
            except errors.FloodWaitError as e:
                notes.append(f'Telegram FloodWait {e.seconds}s; stopped collection. Retry only after the indicated wait.'); break
            except (errors.RPCError,ValueError,TimeoutError) as e:
                notes.append(f'@{name}: collection unavailable ({type(e).__name__}).'); continue
            if len(rows)>=limit: notes.append('Telegram result cap reached; later channels may not have been searched.'); break
    finally: await client.disconnect()
    return rows,notes
