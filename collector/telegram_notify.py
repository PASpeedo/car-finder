#!/usr/bin/env python3
"""Send no-cost Telegram alerts from Craigslist email candidates.

Set TELEGRAM_BOT_TOKEN in GitHub Actions secrets. Send /start to the bot;
a unique private conversation is detected automatically.
"""
import hashlib, hmac, json, os, re, sys
from datetime import datetime, timezone
from pathlib import Path
from urllib import request, parse, error
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from rules import listing_key, OTHER_MODEL, NINE11, WANTED

STATE=Path("telegram_state.json")
FEED=Path("deals.json")
P911=re.compile(r"\b(?:porsche|porshe|porche)\b.{0,45}\b(?:(?:911|930|964|993)[a-z]{0,3}|carrera|targa|turbo)\b|\b(?:911|930|964|993)[a-z]{0,3}\b.{0,45}\b(?:porsche|porshe|porche)\b", re.I)
URGENT=re.compile(r"must sell|need gone|moving|relocating|estate sale|quick sale|no time to finish|\bobo\b",re.I)
RISK=re.compile(r"no title|lost title|salvage|flood|wire transfer|deposit to hold",re.I)

def read(path,default):
    try:
        v=json.loads(path.read_text())
        return v if isinstance(v,type(default)) else default
    except (FileNotFoundError,ValueError):return default

def save(path,value):
    path.write_text(json.dumps(value,indent=2,ensure_ascii=False)+"\n")

def telegram(token,method,data):
    payload=parse.urlencode(data).encode()
    req=request.Request("https://api.telegram.org/bot"+token+"/"+method,data=payload,
        headers={"Content-Type":"application/x-www-form-urlencoded"})
    try:
        with request.urlopen(req, timeout=20) as resp: ans=json.load(resp)
    except (error.HTTPError,error.URLError,TimeoutError,ValueError):
        # Never expose exception URLs: they contain the bot token.
        raise RuntimeError("Telegram request failed: check bot token or connectivity") from None
    if not ans.get("ok"):raise RuntimeError("Telegram rejected request")
    return ans["result"]

def chat_fingerprint(token,chat):
    return hmac.new(token.encode(),chat.encode(),hashlib.sha256).hexdigest()

def protect_chat(token,chat):
    """Encrypt the private Telegram chat ID before writing public GitHub state.

    Uses a fresh random nonce and a token-keyed HMAC stream (chat ID < 32 bytes).
    The separately stored keyed fingerprint authenticates decrypted values.
    """
    nonce=os.urandom(16)
    raw=chat.encode()
    if len(raw)>32:raise RuntimeError("Unexpected Telegram chat ID length")
    pad=hmac.new(token.encode(),b"speedy-chat-v1:"+nonce,hashlib.sha256).digest()
    return (nonce+bytes(a^b for a,b in zip(raw,pad))).hex()

def recover_chat(token,state):
    cipher=state.get("chat_cipher_hex")
    fingerprint=state.get("chat_fingerprint")
    if not cipher or not fingerprint:return None
    try:
        blob=bytes.fromhex(cipher)
        if not 17<=len(blob)<=48:return None
        nonce,encoded=blob[:16],blob[16:]
        pad=hmac.new(token.encode(),b"speedy-chat-v1:"+nonce,hashlib.sha256).digest()
        chat=bytes(a^b for a,b in zip(encoded,pad)).decode("ascii")
        if not re.fullmatch(r"-?\d+",chat):return None
        if not hmac.compare_digest(chat_fingerprint(token,chat),fingerprint):return None
        return chat
    except (ValueError,UnicodeDecodeError,TypeError):
        return None

def chat_for(token,state):
    override=os.getenv("TELEGRAM_CHAT_ID","").strip()
    if not override:
        remembered=recover_chat(token,state)
        if remembered:
            print("Telegram: securely restored saved private destination.")
            return remembered
    if override:
        if not re.fullmatch(r"-?\d+",override):raise RuntimeError("Chat ID must be numeric")
        return override
    identity=telegram(token,"getMe",{})
    username=str(identity.get("username",""))
    print("Telegram authenticated bot:", "@"+username if username else "(unknown)")
    webhook=telegram(token,"getWebhookInfo",{})
    if webhook.get("url"):
        print("Telegram diagnostic: webhook configured; getUpdates cannot receive chat messages.")
        return None
    updates=telegram(token,"getUpdates",{"limit":100,"timeout":0})
    print("Telegram diagnostic: pending updates",len(updates))
    ids=set()
    for u in updates:
        m=u.get("message",{})
        c=m.get("chat",{})
        if c.get("type")=="private" and isinstance(c.get("id"),int) and not m.get("from",{}).get("is_bot"):
            ids.add(str(c["id"]))
    if len(ids)==1:return next(iter(ids))
    print("Telegram setup pending: send /start to your bot." if not ids else
          "Multiple Telegram chats detected; set TELEGRAM_CHAT_ID explicitly.")
    return None

def qualifies(x):
    """Alert on any likely private-party 1965-1997 911 at or under $35k.

    Urgency wording and the /cto/ URL path are bonus signals, not gates:
    newer Craigslist links carry no category, and most good cars never
    say "must sell". Unknown year/price still alerts, labeled as unknown.
    """
    if x.get("status")!="review" or x.get("seller_type")=="dealer":return False
    title=str(x.get("title") or "")
    if not P911.search(title) or RISK.search(title) or WANTED.search(title):return False
    if OTHER_MODEL.search(title) and not NINE11.search(title):return False
    # Fresh only: a car from an old email is probably sold or deleted already.
    try:
        age=datetime.now(timezone.utc)-datetime.fromisoformat(str(x.get("email_date")))
        if age.total_seconds()>3*86400:return False
    except (TypeError,ValueError):return False
    year,price=x.get("year"),x.get("price")
    try:
        if year is not None and not 1965<=int(year)<=1997:return False
        if price is not None and not 0<int(price)<=35000:return False
    except (TypeError,ValueError):return False
    return True

def main():
    token=os.getenv("TELEGRAM_BOT_TOKEN","").strip()
    if not token:
        raise RuntimeError("Telegram bot token is missing; notifications cannot run")
    state=read(STATE,{"chat_fingerprint":"","welcome":False,"notified":[]})
    chat=chat_for(token,state)
    if not chat:raise RuntimeError("Telegram destination unavailable; notifications cannot run")
    fingerprint=chat_fingerprint(token,chat)
    if state.get("chat_fingerprint") and state["chat_fingerprint"]!=fingerprint:
        raise RuntimeError("Telegram destination changed; review telegram_state.json.")
    if not state.get("chat_fingerprint"):
        state={"chat_fingerprint":fingerprint,"welcome":False,"notified":[]}
    if not recover_chat(token,state):
        state["chat_cipher_hex"]=protect_chat(token,chat)
        save(STATE,state)
        print("Telegram: securely saved private chat destination for future scheduled runs.")
    if not state.get("welcome"):
        telegram(token,"sendMessage",{"chat_id":chat,"text":"🏁 Speedy connected! Craigslist candidate notifications are active. Listings are not independently verified."})
        state["welcome"]=True
        save(STATE,state)
        print("Telegram connection confirmed.")
    # GitHub's free scheduler occasionally skips runs. Avoid alarming the owner
    # about routine delays: alert only after 6+ hours, at most once per 24h.
    scan_status=read(Path("collector_status.json"),{})
    gap=scan_status.get("gap_minutes_since_previous")
    current_scan=scan_status.get("last_checked_utc")
    previous_warning=state.get("last_gap_warning_utc")
    try:
        warned_at=datetime.fromisoformat(previous_warning.replace("Z","+00:00")) if previous_warning else None
    except (ValueError,TypeError,AttributeError):
        warned_at=None
    now=datetime.now(timezone.utc)
    cooldown_ok=not warned_at or (now-warned_at).total_seconds()>=86400
    if isinstance(gap,(int,float)) and gap>=360 and current_scan and cooldown_ok:
        telegram(token,"sendMessage",{
            "chat_id":chat,
            "text":"ℹ️ Speedy update: GitHub delayed a scheduled scan by about "+str(round(gap/60,1))+
                   " hours. Scanning has resumed. I'll send at most one scheduling notice per day. Deal alerts are unaffected by this notice."
        })
        state["last_gap_warning_utc"]=now.isoformat()
        state["last_gap_warned_scan"]=current_scan
        save(STATE,state)
        print("Telegram: reported substantial scheduler interruption (hours)",round(gap/60,1))
    sent={listing_key(u) for u in state.get("notified",[])}
    pending,seen=[],set()
    for x in read(FEED,[]):
        if not (isinstance(x,dict) and x.get("url")):continue
        k=listing_key(x["url"])
        if k in sent or k in seen or not qualifies(x):continue
        seen.add(k);pending.append(x)
    pending.sort(key=lambda x:x.get("first_seen",""))
    for x in pending[:4]:
        price="$"+format(int(x["price"]),",") if x.get("price") is not None else "Not shown in email"
        message="\n".join([
            "🏁 Possible 911. Not appraised, not verified.",
            str(x.get("title","Porsche"))[:150],
            "Asking: "+price,
            "Check first: "+(", ".join(f for f in x.get("flags",[]) if f!="seller identity unverified") or "nothing flagged in the email"),
            "Seller: unverified private party",
            str(x["url"])
        ])
        telegram(token,"sendMessage",{"chat_id":chat,"text":message,"disable_web_page_preview":"true"})
        sent.add(listing_key(x["url"]))
        state["notified"]=list(sent)[-3000:]
        save(STATE,state)
    print("Telegram:",len(pending),"eligible unsent candidates;",min(4,len(pending)),"new alerts delivered.")
    return 0

if __name__=="__main__":
    try:sys.exit(main())
    except RuntimeError as e:
        print(str(e),file=sys.stderr)
        sys.exit(1)
