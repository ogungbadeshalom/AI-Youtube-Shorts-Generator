"""
trend_research.py — REAL trending dark-history topic discovery via yt-dlp.

Pulls actual YouTube videos matching dark-history queries, ranks them by
view count (real audience signal, not guesses), and returns the topics
worth making a Short about. Fully keyless + free.

Usage:
    python3 trend_research.py [--query "dark history documentary"] [--top 5]
    python3 trend_research.py --pick     # just print the single best topic
"""
import argparse, subprocess, json, os, re, sys

DEFAULT_QUERIES = [
    "dark history documentary",
    "lost civilization unexplained",
    "unsolved mystery history",
    "dark secrets history",
    "cursed events history",
    "forgotten history story",
]

def yt_search(query, limit=8):
    """Return list of {title, views, url} via yt-dlp flat search."""
    cmd = ["yt-dlp", "--flat-playlist", "--print",
           "%(title)s\t%(view_count)s\t%(url)s",
           f"ytsearch{limit}:{query}"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
    except Exception as e:
        print(f"   ⚠️ yt-dlp error: {e}")
        return []
    out = []
    for line in r.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3:
            title, views, url = parts[0], parts[1], parts[2]
            try:
                v = int(views) if views and views != "NA" else 0
            except:
                v = 0
            out.append({"title": title, "views": v, "url": url})
    return out

def clean_topic(title):
    """Strip documentary/formatting noise to reveal the underlying topic."""
    # remove trailing format labels
    t = re.sub(r"\s*[-|]\s*(Full Documentary|Documentary|Hidden Killers|Timeline).*$", "", title)
    t = re.sub(r"\s*\(Season \d+\)\s*", "", t)
    t = re.sub(r"\s*(Episode \d+)\s*", "", t, flags=re.I)
    return t.strip()

def discover(top=5):
    results = {}
    for q in DEFAULT_QUERIES:
        print(f"🔎 Searching: '{q}'")
        vids = yt_search(q)
        for v in vids:
            if v["views"] == 0:
                continue
            key = clean_topic(v["title"])
            if not key or len(key) < 8:
                continue
            # keep best (highest views) per topic
            if key not in results or v["views"] > results[key]["views"]:
                results[key] = {"views": v["views"], "title": v["title"], "url": v["url"]}
    # sort by views desc
    ranked = sorted(results.items(), key=lambda kv: kv[1]["views"], reverse=True)
    return ranked[:top]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--query", default=None, help="single search query")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--pick", action="store_true", help="print only best topic")
    args = ap.parse_args()

    if args.query:
        vids = yt_search(args.query, limit=15)
        vids = sorted([v for v in vids if v["views"] > 0], key=lambda x: x["views"], reverse=True)
        if args.pick and vids:
            picked = clean_topic(vids[0]["title"])
            print(picked)
        else:
            for v in vids[:args.top]:
                print(f"  {v['views']:>9,}  {v['title'][:70]}")
        return

    ranked = discover(args.top)
    print("\n🏆 Trending dark-history topics (by real view counts):")
    for i, (topic, info) in enumerate(ranked, 1):
        print(f"  {i}. {topic}  [{info['views']:,} views]")
    if args.pick:
        print(ranked[0][0] if ranked else "")

if __name__ == "__main__":
    main()