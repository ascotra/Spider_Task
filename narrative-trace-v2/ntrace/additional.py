"""Bounded, read-only official API connectors for authorized organizational data.
Never follow provider-supplied next URLs; use cursors on fixed HTTPS hosts.
"""
import re
import time
from datetime import datetime, timezone
import requests
from .collectors import AccessError
from .model import Post, bounds, dt, stamp, matches, urls


def get_json(session, url, params, platform, headers=None, sleep=time.sleep):
    for attempt in range(3):
        try:
            r = session.get(url, params=params, headers=headers or {}, timeout=25, allow_redirects=False)
        except requests.RequestException:
            if attempt == 2: raise AccessError(f'{platform}: network failure after retries.') from None
            sleep(2**attempt); continue
        try: body = r.json()
        except ValueError: body = {}
        if not isinstance(body, dict): body = {}
        error = body.get('error') or {}
        if not isinstance(error, dict): error = {}
        if r.status_code == 200 and not error: return body
        code = error.get('code'); subcode = error.get('error_subcode')
        reasons = [e.get('reason') for e in error.get('errors',[]) if isinstance(e,dict)]
        if r.status_code == 403 and any(x in reasons for x in ('quotaExceeded','dailyLimitExceeded','rateLimitExceeded','userRateLimitExceeded')):
            raise AccessError(f'{platform}: API quota/rate limit exhausted; check Cloud Console.')
        if r.status_code == 429 or r.status_code >= 500:
            try: delay = max(1,float(r.headers.get('Retry-After',2**attempt)))
            except (ValueError,TypeError): delay = 2**attempt
            if attempt == 2 or delay > 30: raise AccessError(f'{platform}: HTTP {r.status_code}; retry later.')
            sleep(delay); continue
        # Never expose raw provider errors, which can include tokens or request URLs.
        if code in (4,17,32,613): raise AccessError(f'{platform}: Meta rate limit; retry later.')
        suffix = f'; API code {code}' if isinstance(code,int) else ''
        if isinstance(subcode,int): suffix += f'/{subcode}'
        raise AccessError(f'{platform}: HTTP {r.status_code}{suffix}; check credentials, permissions, account scope and API version.')


def validate(token, limit, approved):
    if not approved: raise AccessError('Explicit authorization for collection, analysis and export is required.')
    if not token or not token.strip(): raise AccessError('Missing API credential.')
    if not 1 <= limit <= 2000: raise ValueError('Limit must be 1–2000.')


def count(value):
    try: return int(value) if value is not None else None
    except (ValueError,TypeError): return None


def summary_count(row, field):
    value = row.get(field) or {}
    return count((value.get('summary') or {}).get('total_count')) if isinstance(value,dict) else None


def public_url(value):
    return value if isinstance(value,str) and value.startswith('https://') else None


def meta_posts(platform, topic, start, end, token, account_id, limit=200, approved=False, version='v27.0', session=None, max_pages=20):
    validate(token,limit,approved)
    if platform not in ('facebook','instagram'): raise ValueError('Invalid Meta platform.')
    if not re.fullmatch(r'\d{3,30}',str(account_id)): raise AccessError('Enter a numeric authorized Page / Instagram professional account ID.')
    if not re.fullmatch(r'v\d{1,2}\.\d',version): raise AccessError('Invalid Graph API version (example: v27.0).')
    if not 1<=max_pages<=100: raise ValueError('Invalid page scan budget.')
    a,b=bounds(start,end); sess=session or requests.Session(); rows=[]; notes=[]; seen=set(); seen_posts=set(); now=stamp(datetime.now(timezone.utc))
    base=f'https://graph.facebook.com/{version}/{account_id}/'; headers={'Authorization':'Bearer '+token.strip()}
    is_fb=platform=='facebook'; edge='published_posts' if is_fb else 'media'
    fields=('id,message,created_time,permalink_url,full_picture,shares,reactions.limit(0).summary(true),comments.limit(0).summary(true)' if is_fb else 'id,caption,media_type,media_url,thumbnail_url,permalink,timestamp,username,like_count,comments_count,children{id,media_type,media_url,thumbnail_url}')
    params={'fields':fields,'limit':min(100,max(10,limit))}
    if is_fb: params.update(since=int(a.timestamp()),until=int(b.timestamp()))
    try:
        for page_no in range(max_pages):
            try: page=get_json(sess,base+edge,params,platform,headers)
            except AccessError as exc:
                if not rows: raise
                notes.append(f'Partial {platform} results: {exc}'); break
            for item in page.get('data',[]):
                pid=str(item.get('id') or ''); ts=item.get('created_time' if is_fb else 'timestamp')
                link=public_url(item.get('permalink_url' if is_fb else 'permalink'))
                text=item.get('message' if is_fb else 'caption') or ''
                if not pid or not ts or not link or pid in seen_posts: continue
                if not a<=dt(ts)<b or not matches(text,topic): continue
                seen_posts.add(pid)
                if is_fb:
                    media=[{'type':'preview','preview_url':public_url(item['full_picture']),'source_post_url':link}] if public_url(item.get('full_picture')) else []
                    engagement={'reactions':summary_count(item,'reactions'),'comments':summary_count(item,'comments'),'shares':count((item.get('shares') or {}).get('count'))}
                else:
                    assets=(item.get('children') or {}).get('data') or [item]
                    media=[{'type':str(m.get('media_type','unknown')).lower(),'url':public_url(m.get('media_url')),'preview_url':public_url(m.get('thumbnail_url')),'source_post_url':link} for m in assets]
                    engagement={'likes':count(item.get('like_count')),'comments':count(item.get('comments_count'))}
                rows.append(Post(platform,pid,str(account_id),item.get('username') or str(account_id),text,stamp(ts),link,media,engagement,links=urls(text),collected_at=now))
                if len(rows)>=limit: break
            if len(rows)>=limit: notes.append(f'{platform}: matching post cap reached.'); break
            paging=page.get('paging') or {}; cursor=(paging.get('cursors') or {}).get('after')
            if not paging.get('next'): break
            if not cursor or cursor in seen: notes.append(f'{platform}: missing/repeated cursor; stopped.'); break
            seen.add(cursor); params['after']=cursor
        else: notes.append(f'{platform}: scan budget ({max_pages} pages) exhausted; older matches may be missed.')
    finally:
        if session is None: sess.close()
    return rows,notes


def youtube_posts(topic,start,end,key,limit=200,approved=False,session=None,max_pages=40):
    validate(key,limit,approved)
    if not 1<=max_pages<=100: raise ValueError('Invalid page scan budget.')
    a,b=bounds(start,end); b=min(b,datetime.now(timezone.utc))
    if a>=b: raise AccessError('No elapsed time in selected date range.')
    sess=session or requests.Session(); rows=[]; notes=[]; seen=set(); seen_ids=set(); now=stamp(datetime.now(timezone.utc))
    base='https://www.googleapis.com/youtube/v3/'
    params={'part':'snippet','type':'video','q':topic,'publishedAfter':stamp(a),'publishedBefore':stamp(b),'order':'date','maxResults':min(50,limit),'key':key.strip()}
    try:
        for page_no in range(max_pages):
            try:
                page=get_json(sess,base+'search',params,'YouTube')
                ids=list(dict.fromkeys(x.get('id',{}).get('videoId') for x in page.get('items',[]) if isinstance(x.get('id'),dict)))
                ids=[x for x in ids if x and x not in seen_ids][:limit-len(rows)]
                detail=get_json(sess,base+'videos',{'part':'snippet,statistics,status','id':','.join(ids),'key':key.strip()},'YouTube') if ids else {'items':[]}
            except AccessError as exc:
                if not rows: raise
                notes.append(f'Partial YouTube results: {exc}'); break
            seen_ids.update(ids)
            if len(detail.get('items',[]))<len(ids): notes.append('YouTube: some search hits were unavailable at detail retrieval.')
            for v in detail.get('items',[]):
                s=v.get('snippet') or {}; stats=v.get('statistics') or {}; pid=v.get('id'); ts=s.get('publishedAt'); cid=s.get('channelId')
                if not pid or not cid or not ts or not a<=dt(ts)<b or (v.get('status') or {}).get('privacyStatus')!='public': continue
                link='https://www.youtube.com/watch?v='+pid; text='\n'.join(x for x in (s.get('title'),s.get('description')) if x)
                thumbs=s.get('thumbnails') or {}; thumb=next((thumbs[k].get('url') for k in ('maxres','high','medium','default') if k in thumbs),None)
                rows.append(Post('youtube',pid,cid,s.get('channelTitle') or cid,text,stamp(ts),link,[{'type':'video','preview_url':public_url(thumb),'source_post_url':link}],{'views':count(stats.get('viewCount')),'likes':count(stats.get('likeCount')),'comments':count(stats.get('commentCount'))},links=urls(text),collected_at=now))
                if len(rows)>=limit: break
            if len(rows)>=limit: notes.append('YouTube: result cap reached.'); break
            cursor=page.get('nextPageToken')
            if not cursor: break
            if cursor in seen: notes.append('YouTube: repeated cursor; stopped.'); break
            seen.add(cursor); params['pageToken']=cursor; params['maxResults']=min(50,limit-len(rows))
        else: notes.append('YouTube: page budget exhausted; results may be incomplete.')
    finally:
        if session is None: sess.close()
    return rows,notes
