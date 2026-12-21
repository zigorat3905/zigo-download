# Builds channels/persian.m3u: every Persian-language channel, sorted into Persian groups, dead links removed.
# Sources: iptv-org (languages/fas, countries/ir, countries/af, countries/tj) + youtube.txt (live YouTube channels).
# Run:  python -I channels\build_persian.py            (tests every link; takes a few minutes)
#       python -I channels\build_persian.py --no-test  (only rebuilds)
import concurrent.futures, os, re, subprocess, shutil, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = ["languages/fas.m3u", "countries/ir.m3u", "countries/af.m3u", "countries/tj.m3u"]
BASE = "https://iptv-org.github.io/iptv/"
UA = "VLC/3.0.20 LibVLC/3.0.20"

# group order shown in the apps; the apps keep the same list
GROUPS = ["خبری", "سرگرمی", "فیلم و سریال", "موسیقی", "کودک و نوجوان", "ورزشی", "مستند و آموزشی", "مذهبی", "شبکه‌های داخل ایران", "افغانستان و تاجیکستان", "عمومی"]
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
    if cc == "ir": return "شبکه‌های داخل ایران"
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
    lines = ["#EXTM3U"]
    if dead: lines.append("#ZIGO-REMOVED:" + ",".join(sorted({key(n) for n in dead if key(n)})))  # the apps do not take these back from iptv-org
    for c in chans:
        logo = ' tvg-logo="%s"' % c["logo"] if c["logo"] else ""
        lines.append('#EXTINF:-1 tvg-id="%s"%s group-title="فارسی - %s",%s' % (c["tvg"], logo, c["group"], c["name"]))
        lines += c["opts"]; lines.append(c["url"])
    with open(os.path.join(HERE, "persian.m3u"), "w", encoding="utf-8", newline="\n") as f: f.write("\n".join(lines) + "\n")
    for g in GROUPS: print("%4d  %s" % (sum(1 for c in chans if c["group"] == g), g))
    print(len(chans), "channels written to persian.m3u")

fas_ids = set()
if __name__ == "__main__": main()
