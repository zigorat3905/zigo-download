# Builds channels/persian.m3u: every Persian-language channel, sorted into Persian groups, dead links removed.
# Sources: iptv-org (languages/fas, countries/ir, countries/af, countries/tj), Free-TV (Iran), every IRIB national and
#          provincial channel on Telewebion (NATIONAL / PROVINCIAL below) + youtube.txt (live YouTube channels).
# Run:  python -I channels\build_persian.py            (tests every link; takes a few minutes)
#       python -I channels\build_persian.py --no-test  (only rebuilds)
import concurrent.futures, os, re, subprocess, shutil, sys, urllib.request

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
    for c in chans:
        s = tw_slug(c["url"])
        if s in NATIONAL or s in PROVINCIAL:
            english.add(key(c["name"]))
            c["name"], c["group"] = (NATIONAL[s], "سراسری ایران") if s in NATIONAL else (PROVINCIAL[s], "استانی ایران")
    print(len(chans), "channels found")
    if test:
        with concurrent.futures.ThreadPoolExecutor(24) as ex: ok = list(ex.map(alive, chans))
        dead = [c["name"] for c, o in zip(chans, ok) if not o]
        chans = [c for c, o in zip(chans, ok) if o]
        dead = [n for n in dead if key(n) not in {key(c["name"]) for c in chans}]  # another link of the same channel works
        print(len(chans), "work,", len(dead), "removed:", ", ".join(dead))
    # one entry per channel: the first working link
    best = {}
    for c in chans: best.setdefault(key(c["name"]) or c["url"], c)
    chans = sorted(best.values(), key=lambda c: (GROUPS.index(c["group"]), c["name"].lower()))
    names = {key(c["name"]) for c in chans}
    skip = ({key(n) for n in dead} | english) - names - {""}
    lines = ["#EXTM3U"]
    if skip: lines.append("#ZIGO-REMOVED:" + ",".join(sorted(skip)))  # the apps do not take these back from iptv-org (dead, or here under a Persian name)
    for c in chans:
        logo = ' tvg-logo="%s"' % c["logo"] if c["logo"] else ""
        lines.append('#EXTINF:-1 tvg-id="%s"%s group-title="فارسی - %s",%s' % (c["tvg"], logo, c["group"], c["name"]))
        lines += c["opts"]; lines.append(c["url"])
    with open(os.path.join(HERE, "persian.m3u"), "w", encoding="utf-8", newline="\n") as f: f.write("\n".join(lines) + "\n")
    for g in GROUPS: print("%4d  %s" % (sum(1 for c in chans if c["group"] == g), g))
    print(len(chans), "channels written to persian.m3u")

fas_ids = set()
if __name__ == "__main__": main()
