"""Canonical public-post schema and UTC query boundaries."""
from dataclasses import dataclass, field, asdict
from datetime import datetime, date, time, timedelta, timezone
import re
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

PLATFORMS = ("x", "telegram", "facebook", "instagram", "youtube")
PLATFORM_LABELS = dict(zip(PLATFORMS, ("X.com", "Telegram", "Facebook", "Instagram", "YouTube")))
UTC = timezone.utc
URL_RE = re.compile(r'https?://[^\s<>"\']+', re.I)

def dt(value):
    d = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    return (d if d.tzinfo else d.replace(tzinfo=UTC)).astimezone(UTC)

def stamp(value):
    return dt(value).isoformat().replace('+00:00','Z')

def bounds(start, end):
    a = datetime.combine(date.fromisoformat(str(start)), time.min, UTC)
    b = datetime.combine(date.fromisoformat(str(end)) + timedelta(days=1), time.min, UTC)
    if a >= b: raise ValueError('Start date must not be after end date.')
    return a, b

def canonical_url(url):
    try:
        u = urlsplit(url.rstrip('.,!?;)]}'))
        if u.scheme not in ('http','https') or not u.hostname: return ''
        q = sorted((k,v) for k,v in parse_qsl(u.query, keep_blank_values=True) if not k.lower().startswith('utm_') and k.lower() not in ('fbclid','gclid'))
        return urlunsplit(('https',u.netloc.lower(),u.path.rstrip('/') or '/',urlencode(q),''))
    except ValueError: return ''

def urls(text, extra=()):
    return sorted({v for s in [*URL_RE.findall(text or ''),*(extra or [])] if (v:=canonical_url(str(s)))})

def matches(text, topic):
    # Literal phrase, case insensitive, with whitespace flexibility.
    pattern = r'(?<!\w)' + r'\s+'.join(re.escape(x) for x in topic.strip().split()) + r'(?!\w)'
    return bool(re.search(pattern,text or '', re.I))

@dataclass
class Post:
    platform: str
    post_id: str
    account_id: str
    account_name: str
    text: str
    timestamp: str
    post_url: str
    media: list = field(default_factory=list)
    engagement: dict = field(default_factory=dict)
    account_created_at: str | None = None
    links: list = field(default_factory=list)
    references: list = field(default_factory=list)
    collected_at: str | None = None
    @property
    def key(self): return f'{self.platform}:{self.post_id}'
    @property
    def account(self): return f'{self.platform}:{self.account_id}'
    def to_dict(self): return asdict(self) | {'key':self.key,'account':self.account}
    @classmethod
    def from_dict(cls, raw):
        names = cls.__dataclass_fields__
        p = cls(**{k:v for k,v in raw.items() if k in names})
        if p.platform not in PLATFORMS: raise ValueError('Invalid platform')
        if not all(isinstance(getattr(p,k),str) and getattr(p,k) for k in ('post_id','account_id','account_name','timestamp','post_url')): raise ValueError('Missing post identifier or URL')
        if not isinstance(p.text,str) or not isinstance(p.media,list) or not isinstance(p.engagement,dict) or not isinstance(p.references,list) or not isinstance(p.links,list): raise ValueError('Invalid post field type')
        p.timestamp=stamp(p.timestamp)
        p.links=urls(p.text,p.links)
        return p

def select(posts, topic, start, end, platforms, literal=True):
    a,b=bounds(start,end)
    unique={}
    for p in posts:
        if p.platform in platforms and a<=dt(p.timestamp)<b and (not literal or matches(p.text,topic)):
            unique[p.key]=p
    return sorted(unique.values(),key=lambda p:(dt(p.timestamp),p.key))
