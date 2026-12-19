"""Input-channel routing and per-participant credentials; no secrets in reports."""
from dataclasses import dataclass, field
import re
import secrets
import time
from .limits import TOKEN_TTL_SECONDS


@dataclass(frozen=True)
class Channel:
    app_id: str
    channel: str
    source_uid: str
    browser_uid: str
    observer_uid: str
    string_uids: bool = False
    browser_token: str = field(default='',repr=False)
    observer_token: str = field(default='',repr=False)


def uid(value, string_uids=False):
    if not isinstance(value,str) or not value or len(value.encode())>128:
        raise ValueError('Publisher UID must be a nonempty string')
    if not string_uids and (not value.isascii() or not value.isdecimal() or not 1<=int(value)<=4294967295):
        raise ValueError('Numeric UID must be between 1 and 4294967295')
    return value if string_uids else str(int(value))


def rtc_token(app_id,certificate,channel,user,string_uids=False,ttl=TOKEN_TTL_SECONDS,publisher=True):
    if not certificate:return ''  # Certificate-disabled Agora projects use no token.
    from agora_token_builder import RtcTokenBuilder
    build=RtcTokenBuilder.buildTokenWithAccount if string_uids else RtcTokenBuilder.buildTokenWithUid
    return build(app_id,certificate,channel,user if string_uids else int(user),1 if publisher else 2,int(time.time())+ttl)


def select_channel(data,settings,source):
    raw=data.get('input',{})
    if not isinstance(raw,dict):raise ValueError('Input settings must be an object')
    app=raw.get('app_id') or settings.app_id
    if not isinstance(app,str) or not re.fullmatch(r'[a-fA-F0-9]{32}',app):
        raise ValueError('A valid Agora app ID is required')
    app=app.lower()
    name=raw.get('channel') or ('live-dub-input-'+secrets.token_hex(6) if source=='camera' else '')
    if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9 !#$%&()+\-:;<=>.?@\[\]^_{|}~,*/]{1,64}',name):
        raise ValueError('An Agora channel name (1–64 ASCII characters) is required')
    kind=raw.get('uid_type','number')
    if kind not in ('number','string'):raise ValueError('UID type must be number or string')
    string_uids=kind=='string'
    publisher=uid(raw.get('source_uid','1001'),string_uids)
    browser=uid(raw.get('browser_uid',publisher if source=='camera' else '1004'),string_uids)
    observer=uid(raw.get('observer_uid','1003'),string_uids)
    if observer==publisher or observer==browser or (source=='channel' and browser==publisher):
        raise ValueError('Observer, viewer and source UIDs must be distinct')
    if source=='camera' and browser!=publisher:
        raise ValueError('Camera browser UID must equal its publisher UID')
    tokens=[]
    for key,user in [('browser_token',browser),('observer_token',observer)]:
        value=raw.get(key,'')
        if not isinstance(value,str) or len(value)>8192:raise ValueError('Invalid Agora token')
        if not value and app==settings.app_id.lower():
            value=rtc_token(app,settings.certificate,name,user,string_uids,publisher=source=='camera' and key=='browser_token')
        tokens.append(value)
    return Channel(app,name,publisher,browser,observer,string_uids,*tokens)
