# Builds channels/persian.m3u: every Persian-language channel, sorted into Persian groups, dead links removed.
# Sources: iptv-org (languages/fas, countries/ir, countries/af, countries/tj), Free-TV (Iran), every IRIB national and
#          provincial channel on Telewebion (NATIONAL / PROVINCIAL below) + youtube.txt (live YouTube channels).
# Run:  python -I channels\build_persian.py            (tests every link; takes a few minutes)
#       python -I channels\build_persian.py --no-test  (only rebuilds)
import concurrent.futures, os, re, subprocess, shutil, sys, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = ["languages/fas.m3u", "countries/ir.m3u", "countries/af.m3u", "countries/tj.m3u"]
BASE = "https://iptv-org.github.io/iptv/"
UA = "VLC/3.0.20 LibVLC/3.0.20"

# group order shown in the apps; the apps keep the same list
GROUPS = ["خبری", "سراسری ایران", "استانی ایران", "سرگرمی", "فیلم و سریال", "موسیقی", "کودک و نوجوان", "ورزشی", "مستند و آموزشی", "مذهبی", "سایر شبکه‌های ایران", "افغانستان و تاجیکستان", "عمومی"]
IRAN_OTHER = "سایر شبکه‌های ایران"

# IRIB channels on Telewebion (https://ncdn.telewebion.ir/<name>/live/playlist.m3u8): Persian name and group.
# Each one is tried even when no list has it; the ones that do not answer are left out.
TW = "https://ncdn.telewebion.ir/%s/live/playlist.m3u8"
NATIONAL = {"tv1": "شبکه یک", "tv2": "شبکه دو", "tv3": "شبکه سه", "tv4": "شبکه چهار", "irinn": "شبکه خبر", "irinn2": "شبکه خبر ۲",
            "amouzesh": "شبکه آموزش", "quran": "شبکه قرآن", "mostanad": "شبکه مستند", "namayesh": "شبکه نمایش", "ofogh": "شبکه افق",
            "varzesh": "شبکه ورزش", "pooya": "شبکه پویا و نهال", "salamat": "شبکه سلامت", "nasim": "شبکه نسیم", "omid": "شبکه امید",
            "hdtest": "شبکه تماشا", "faratar": "شبکه فراتر (UHD)", "iribu": "شبکه UHD", "sepehr": "شبکه سپهر", "ifilm": "آی‌فیلم"}
# province - channel (the channel name is left out when it is the province's own name)
PROVINCIAL = {"tehran": "تهران", "alborz": "البرز", "esfahan": "اصفهان", "sahand": "آذربایجان شرقی - سهند", "azarbayjangharbi": "آذربایجان غربی",
              "sabalan": "اردبیل - سبلان", "ilam": "ایلام", "bushehr": "بوشهر", "jahanbin": "چهارمحال و بختیاری - جهان‌بین", "khavaran": "خراسان جنوبی - خاوران",
              "khorasanrazavi": "خراسان رضوی", "atrak": "خراسان شمالی - اترک", "khoozestan": "خوزستان", "eshragh": "زنجان - اشراق", "semnan": "سمنان",
              "hamoon": "سیستان و بلوچستان - هامون", "fars": "فارس", "qazvin": "قزوین", "noor": "قم - نور", "kordestan": "کردستان", "kerman": "کرمان",
              "zagros": "کرمانشاه - زاگرس", "dena": "کهگیلویه و بویراحمد - دنا", "baran": "گیلان - باران", "aflak": "لرستان - افلاک",
              "tabarestan": "مازندران - تبرستان", "aftab": "مرکزی - آفتاب", "khalijefars": "هرمزگان - خلیج فارس", "sina": "همدان - سینا",
              "taban": "یزد - تابان", "kish": "کیش", "mahabad": "مهاباد", "abadan": "آبادان", "sarbedaran": "سبزوار - سربداران"}
FREE_TV = "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlists/playlist_iran.m3u8"
# other names of the IRIB channels in iptv-org / Free-TV (names of their Telewebion links are learned while building)
ALIASES = {"tv1": ["IRIB TV1", "IRIB 1", "IRIB TV 1"], "tv2": ["IRIB TV2", "IRIB 2"], "tv3": ["IRIB TV3", "IRIB 3"], "tv4": ["IRIB TV4", "IRIB 4"],
           "tehran": ["IRIB TV5", "IRIB TV5/Tehran TV", "Tehran TV"], "irinn": ["IRINN", "IRIB News"], "amouzesh": ["IRIB Amoozesh"],
           "quran": ["IRIB Quran", "Quran TV"], "mostanad": ["IRIB Mostanad", "IRIB Documentary"], "namayesh": ["IRIB Namayesh"],
           "ofogh": ["IRIB Ofogh", "Ofogh TV"], "varzesh": ["IRIB Varzesh", "IRIB Sport"], "pooya": ["IRIB Pooya & Nahal", "IRIB Pooya"],
           "salamat": ["IRIB Salamat", "Salamat TV"], "nasim": ["IRIB Nasim"], "omid": ["IRIB Omid"], "hdtest": ["IRIB Tamasha", "Tamasha"],
           "iribu": ["IRIB UHD-HDR", "IRIB UHD"], "ifilm": ["iFilm", "iFilm Persian"], "sepehr": ["IRIB Sepehr"]}
NOT_PERSIAN_NAMES = ("arabic", "english", "al-alam", "press tv", "iranpress", "french")

def tw_slug(url):
    m = re.match(r"https?://ncdn\.telewebion\.ir/([^/]+)/live/", url)
    return m.group(1) if m else None
CAT = {"news": "خبری", "business": "خبری", "entertainment": "سرگرمی", "comedy": "سرگرمی", "family": "سرگرمی", "lifestyle": "سرگرمی",
       "movies": "فیلم و سریال", "series": "فیلم و سریال", "music": "موسیقی", "classic": "موسیقی", "kids": "کودک و نوجوان", "animation": "کودک و نوجوان",
       "sports": "ورزشی", "documentary": "مستند و آموزشی", "education": "مستند و آموزشی", "culture": "مستند و آموزشی", "science": "مستند و آموزشی",
       "travel": "مستند و آموزشی", "religious": "مذهبی"}

# Afghanistan (Dari) and Tajikistan (Tajik) lists are taken whole, except these channels in other languages
NOT_PERSIAN = {"ShamshadTV.af@SD", "LemarTV.af@SD", "HewadTV.af@SD", "MaawjTV.af@SD", "SharqRadioTV.af@SD", "TMT.tj@SD"}

def get(url, n=None, timeout=25):
    r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout)
    return r.status, r.read(n) if n else r.read()

def group_of(cats, tvg, src):
    for c in cats.lower().split(";"):
        if c.strip() in CAT: return CAT[c.strip()]
    cc = tvg.split("@")[0].rsplit(".", 1)[-1].lower() if "." in tvg else ""
    if cc in ("af", "tj") or src in ("countries/af.m3u", "countries/tj.m3u"): return "افغانستان و تاجیکستان"
    if cc == "ir": return IRAN_OTHER
    return "عمومی"

def key(name):  # the apps use the same key (Channels.same)
    return re.sub(r"[^a-z0-9\u0600-\u06ff]", "", re.sub(r"\(.*?\)|\[.*?\]", "", name.lower()))

def parse(text, src):
    out, cur = [], None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("#EXTINF"):
            a = dict(re.findall(r'([a-zA-Z0-9-]+)="([^"]*)"', s))
            name = re.sub(r'([a-zA-Z0-9-]+)="[^"]*"', "", s).split(",", 1)[-1].strip()
            cur = {"name": name, "tvg": a.get("tvg-id", ""), "logo": a.get("tvg-logo", ""), "cats": a.get("group-title", ""), "opts": [], "src": src}
        elif s.startswith("#EXTVLCOPT") and cur: cur["opts"].append(s)
        elif s and not s.startswith("#") and cur:
            cur["url"] = s; out.append(cur); cur = None
    return out

def alive(ch):
    if "youtube.com" in ch["url"]:
        # a channel's /live link leads to a video only while it is broadcasting; that is enough here,
        # even when YouTube then asks this computer to sign in ("not a bot") before playing it
        yt = shutil.which("yt-dlp")
        if not yt: return True
        node = shutil.which("node"); rt = ["--js-runtimes", "node:" + node] if node else []
        try:
            p = subprocess.run([yt, "--ignore-config", "--no-warnings", "--print", "is_live"] + rt + [ch["url"]], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
            o = p.stdout + p.stderr
            return "True" in p.stdout or bool(re.search(r"\[youtube\] [\w-]{11}: (Sign in|.*not a bot)", o))
        except Exception: return False
    try:
        st, b = get(ch["url"], 4096, timeout=12)
        if st != 200 or not b: return False
        return b.lstrip().startswith(b"#EXTM3U") or b[:1] == b"\x47" or b"ftyp" in b[:16] or len(b) > 1000
    except Exception:
        return False

def opener(url, n=None, timeout=12):
    """Body and final address (after redirects)."""
    r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout)
    return r.read(n) if n else r.read(), r.geturl()

def score(ch):
    """None when the link does not play; otherwise a number, lower = better link (plays on phones too, higher picture).
    HLS is followed down to one real video segment: a list that answers but sends no video is a dead link."""
    u = ch["url"]; low = u.lower()
    if "youtube.com" in low or "youtu.be" in low: return 500 if alive(ch) else None  # works, but YouTube may ask for sign-in
    try:
        b, final = opener(u, 200000)
        t = b.decode("utf-8", "replace")
        if not t.lstrip().startswith("#EXTM3U"):
            if ".mpd" in low or "<MPD" in t[:500]: return 800  # DASH: Windows (VLC) plays it, Android's player does not
            return 300 if (b[:1] == b"\x47" or len(b) > 1000) else None
        height, media = 0, final
        if "#EXT-X-STREAM-INF" in t:
            best, nxt, bw, h = -1, False, 0, 0
            for line in t.splitlines():
                line = line.strip()
                if line.startswith("#EXT-X-STREAM-INF"):
                    m = re.search(r"BANDWIDTH=(\d+)", line); bw = int(m.group(1)) if m else 0
                    m = re.search(r"RESOLUTION=\d+x(\d+)", line); h = int(m.group(1)) if m else 0; nxt = True
                elif line and not line.startswith("#") and nxt:
                    if bw > best: best, height, media = bw, h, urllib.parse.urljoin(final, line)
                    nxt = False
            body, final = opener(media, 8000000)  # whole list: long ones (1000+ segments) must not be cut mid-line
            t = body.decode("utf-8", "replace")
        segs = [l.strip() for l in t.splitlines() if l.strip() and not l.startswith("#") and not l.startswith("EXT")]
        if not segs: return None
        seg = urllib.parse.urljoin(final, segs[-1])
        if seg.lower().split("?")[0].endswith(".m3u8"): return 200  # one more level: answers, take it
        data, _ = opener(seg, 2048, timeout=15)
        if len(data) < 188: return None
        return 100 - min(height, 2160) // 30  # 1080p = 64, 576p = 81, unknown = 100
    except Exception:
        return None

def main():
    sys.stdout.reconfigure(encoding="utf-8")
    test = "--no-test" not in sys.argv
    chans, seen, dead = [], set(), []
    for src in SRC:
        try: text = get(BASE + src)[1].decode("utf-8", "replace")
        except Exception as e: print("skip", src, e); continue
        for c in parse(text, src):
            if src == "countries/ir.m3u" and c["tvg"] not in fas_ids: continue  # Iran's Arabic, English and French channels
            if c["tvg"] in NOT_PERSIAN: continue
            if c["url"] in seen: continue
            seen.add(c["url"]); c["group"] = group_of(c["cats"], c["tvg"], src); chans.append(c)
        if src == "languages/fas.m3u": fas_ids.update(c["tvg"] for c in chans if c["tvg"])
    for line in open(os.path.join(HERE, "youtube.txt"), encoding="utf-8"):
        p = [x.strip() for x in line.split("|")]
        if len(p) == 3 and not p[0].startswith("#") and p[2] not in seen:
            seen.add(p[2]); chans.append({"name": p[0], "group": p[1], "url": p[2], "tvg": "", "logo": "", "opts": [], "src": "youtube"})
    # links.txt: extra links found by hand (e.g. a channel's HLS link that phones play, next to its DASH or YouTube link)
    ref = {}
    for c in chans: ref.setdefault(key(c["name"]), c)
    for line in open(os.path.join(HERE, "links.txt"), encoding="utf-8-sig"):
        p = [x.strip() for x in line.split("|")]
        if len(p) != 2 or p[0].startswith("#") or p[1] in seen: continue
        r = ref.get(key(p[0]), {}); seen.add(p[1])
        chans.append({"name": r.get("name", p[0]), "group": r.get("group", "خبری"), "url": p[1], "tvg": r.get("tvg", ""), "logo": r.get("logo", ""), "opts": [], "src": "links"})
    # Free-TV's Iran list: other links for the national channels (only its Persian ones)
    try:
        for c in parse(get(FREE_TV)[1].decode("utf-8", "replace"), "free-tv"):
            if c["url"] in seen or any(w in c["name"].lower() for w in NOT_PERSIAN_NAMES): continue
            seen.add(c["url"]); c["group"] = "فیلم و سریال" if "ifilm" in c["name"].lower() else IRAN_OTHER; chans.append(c)
    except Exception as e: print("skip Free-TV", e)
    # IRIB channels: Persian names, national / provincial groups; every known one is tried, also when no list has it
    english = set()  # the English names they had: the apps must not add those back from iptv-org
    have = {tw_slug(c["url"]) for c in chans}
    for s in list(NATIONAL) + list(PROVINCIAL):
        if s not in have: seen.add(TW % s); chans.append({"name": s, "tvg": "", "logo": "", "opts": [], "url": TW % s, "src": "telewebion"})
    slug_of = {key(n): s for s, ns in ALIASES.items() for n in ns}  # English name of an IRIB channel -> its Telewebion name
    for c in chans:
        s = tw_slug(c["url"])
        if s in NATIONAL or s in PROVINCIAL:
            if c["src"] != "telewebion": slug_of.setdefault(key(c["name"]), s)
            english.add(key(c["name"]))
            c["name"], c["group"] = (NATIONAL[s], "سراسری ایران") if s in NATIONAL else (PROVINCIAL[s], "استانی ایران")
    for c in chans:  # the same channel on another server (Free-TV's "IRINN", iptv-org's "IRIB 2 (1082p)"): a backup link of it
        s = slug_of.get(key(c["name"]))
        if s and not tw_slug(c["url"]):
            english.add(key(c["name"]))
            c["name"], c["group"] = (NATIONAL[s], "سراسری ایران") if s in NATIONAL else (PROVINCIAL[s], "استانی ایران")
    print(len(chans), "channels found")
    if test:
        with concurrent.futures.ThreadPoolExecutor(24) as ex: sc = list(ex.map(score, chans))
        for c, s in zip(chans, sc): c["score"] = s
        dead = [c["name"] for c in chans if c["score"] is None]
        chans = [c for c in chans if c["score"] is not None]
        dead = [n for n in dead if key(n) not in {key(c["name"]) for c in chans}]  # another link of the same channel works
        print(len(chans), "work,", len(dead), "removed:", ", ".join(dead))
    else:
        for c in chans: c["score"] = 100
    # one entry per channel: its best link, the other working links kept as backups (zigo-alt) that the apps try when it fails.
    # "X YouTube" is the same channel as "X": its YouTube link becomes a backup of X.
    groups = {}
    for c in chans:
        k = re.sub(r"youtube$", "", key(c["name"])) or c["url"]
        groups.setdefault(k, []).append(c)
    best = []
    for k, cs in groups.items():
        cs.sort(key=lambda c: c["score"])
        top = cs[0]
        if top["src"] == "youtube" and len(cs) > 1: top = dict(top, name=re.sub(r"\s*YouTube$", "", top["name"]))
        top["alts"] = [c["url"] for c in cs[1:] if c["url"] != top["url"]][:4]
        named = [c for c in cs if c["src"] != "youtube"]  # the name and group of the list entry, not "X YouTube"
        if named: top = dict(top, name=named[0]["name"], group=named[0]["group"], logo=top["logo"] or named[0]["logo"], tvg=top["tvg"] or named[0]["tvg"])
        best.append(top)
    for c in best: c["name"] = re.sub(r"\s*\(\d{3,4}p\)", "", c["name"]).strip() or c["name"]  # "BBC Persian (1080p)" -> "BBC Persian": the app shows the picture size
    chans = sorted(best, key=lambda c: (GROUPS.index(c["group"]), c["name"].lower()))
    names = {key(c["name"]) for c in chans}
    skip = ({key(n) for n in dead} | english) - names - {""}
    lines = ["#EXTM3U"]
    if skip: lines.append("#ZIGO-REMOVED:" + ",".join(sorted(skip)))  # the apps do not take these back from iptv-org (dead, or here under a Persian name)
    for c in chans:
        logo = ' tvg-logo="%s"' % c["logo"] if c["logo"] else ""
        alt = ' zigo-alt="%s"' % "|".join(c["alts"]) if c.get("alts") else ""  # backup links, tried by the apps when this one fails
        lines.append('#EXTINF:-1 tvg-id="%s"%s group-title="فارسی - %s"%s,%s' % (c["tvg"], logo, c["group"], alt, c["name"]))
        lines += c["opts"]; lines.append(c["url"])
    with open(os.path.join(HERE, "persian.m3u"), "w", encoding="utf-8", newline="\n") as f: f.write("\n".join(lines) + "\n")
    for g in GROUPS: print("%4d  %s" % (sum(1 for c in chans if c["group"] == g), g))
    print(len(chans), "channels written to persian.m3u")

fas_ids = set()
if __name__ == "__main__": main()
