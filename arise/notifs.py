"""Notification summary. The Android notification listener (Java) appends one line per notification -
only the time and the app package, never the message text - and this module counts them per app."""
import json, os, time

FILE = "arise_notifs.jsonl"
NAMES = {"com.whatsapp": "WhatsApp", "com.google.android.gm": "Gmail", "com.instagram.android": "Instagram",
         "org.telegram.messenger": "Telegram", "com.google.android.youtube": "YouTube", "com.facebook.katana": "Facebook",
         "com.twitter.android": "X", "com.snapchat.android": "Snapchat", "com.google.android.apps.messaging": "Messages",
         "com.android.vending": "Play Store", "com.spotify.music": "Spotify", "com.linkedin.android": "LinkedIn"}


def label(pkg):
    if pkg in NAMES:
        return NAMES[pkg]
    last = pkg.rsplit(".", 1)[-1].replace("_", " ")
    return last[:1].upper() + last[1:]


def counts_today(path, now=None, limit=3):
    """-> (total, [(app label, count)] top `limit`). Missing file = (0, [])."""
    now = now or time.time()
    lt = time.localtime(now)
    midnight = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1)) * 1000
    per = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get("t", 0) >= midnight and d.get("p"):
                    per[d["p"]] = per.get(d["p"], 0) + 1
    except OSError:
        return 0, []
    top = sorted(per.items(), key=lambda kv: -kv[1])[:limit]
    return sum(per.values()), [(label(p), c) for p, c in top]
