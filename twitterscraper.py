#!/usr/bin/env python3
"""
TwitterScraper - Search Twitter for trending topics without API keys
Uses public/guest endpoints + optional cookie-based auth for better results
"""
import requests, json, sys, os, time, re, csv
from datetime import datetime

requests.packages.urllib3.disable_warnings()

VERSION = "1.0.0"
BEARER = "AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs=1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA"
COOKIE_FILE = "~/.twitter_cookies.json"

BANNER = """
╔══════════════════════════════════════════════╗
║        TwitterScraper v%s               ║
║  Search & extract tweets without API keys   ║
╚══════════════════════════════════════════════╝
""" % VERSION

class TwitterScraper:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125.0.0.0 Safari/537.36",
        })
        self.guest_token = None
        self.authenticated = False
        self._load_cookies()
        self._init_guest()
    
    def _load_cookies(self):
        cf = os.path.expanduser(COOKIE_FILE)
        if os.path.exists(cf):
            try:
                with open(cf) as f:
                    ck = json.load(f)
                for c in ck:
                    self.session.cookies.set(c['name'], c['value'], domain=c.get('domain', '.x.com'))
                ct0 = self.session.cookies.get('ct0')
                if ct0:
                    self.session.headers["X-Csrf-Token"] = ct0
                    self.session.headers["Authorization"] = f"Bearer {BEARER}"
                    self.authenticated = True
                    print("[*] Loaded cookies - authenticated mode")
            except: pass
    
    def _init_guest(self):
        if not self.authenticated:
            r = self.session.post("https://api.x.com/1.1/guest/activate.json",
                headers={"Authorization": f"Bearer {BEARER}"})
            if r.status_code == 200:
                self.guest_token = r.json().get("guest_token")
                self.session.headers["X-Guest-Token"] = self.guest_token
                self.session.headers["Authorization"] = f"Bearer {BEARER}"
                print("[*] Guest mode activated")
    
    def search(self, query, count=20, result_type="mixed"):
        """Search tweets. Returns list of tweet dicts."""
        print(f"[*] Searching: {query}")
        
        url = "https://api.x.com/1.1/search/tweets.json"
        params = {
            "q": query,
            "count": min(count, 100),
            "tweet_mode": "extended",
            "result_type": result_type,
            "lang": "en",
        }
        
        r = self.session.get(url, params=params, timeout=15)
        
        if r.status_code == 200:
            data = r.json()
            tweets = []
            for t in data.get("statuses", []):
                tweets.append({
                    "id": t.get("id_str"),
                    "created_at": t.get("created_at"),
                    "user": t.get("user", {}).get("screen_name", ""),
                    "name": t.get("user", {}).get("name", ""),
                    "text": t.get("full_text", t.get("text", "")),
                    "retweets": t.get("retweet_count", 0),
                    "likes": t.get("favorite_count", 0),
                    "replies": t.get("reply_count", 0),
                    "url": f"https://x.com/i/status/{t.get('id_str', '')}",
                })
            return tweets
        elif r.status_code == 401 or r.status_code == 403:
            print("[!] Auth needed for API. Trying web fallback...")
            return self._search_web(query, count)
        else:
            print(f"[-] API error: {r.status_code}")
            return self._search_web(query, count)
    
    def _search_web(self, query, count):
        """Fallback: scrape search results from web (guest accessible)."""
        url = "https://x.com/i/api/graphql/Dd7qTWhMh6dGsJUkrXLCEg/SearchTimeline"
        variables = {
            "rawQuery": query,
            "count": min(count, 20),
            "product": "Top",
            "querySource": "typed_query",
        }
        r = self.session.get(url, params={"variables": json.dumps(variables)})
        
        tweets = []
        if r.status_code == 200:
            try:
                data = r.json()
                entries = (data.get("data", {}).get("search_by_raw_query", {})
                          .get("search_timeline", {}).get("timeline", {})
                          .get("instructions", [{}])[0].get("entries", []))
                for e in entries:
                    content = e.get("content", {}).get("itemContent", {}).get("tweet_results", {}).get("result", {})
                    if content:
                        tweets.append({
                            "id": content.get("rest_id", ""),
                            "user": content.get("core", {}).get("user_results", {}).get("result", {}).get("legacy", {}).get("screen_name", ""),
                            "name": content.get("core", {}).get("user_results", {}).get("result", {}).get("legacy", {}).get("name", ""),
                            "text": content.get("legacy", {}).get("full_text", ""),
                            "retweets": content.get("legacy", {}).get("retweet_count", 0),
                            "likes": content.get("legacy", {}).get("favorite_count", 0),
                        })
            except: pass
        
        if not tweets:
            print("[*] Web scrape returned no results. Try with cookies.")
        
        return tweets
    
    def search_trending(self):
        """Get currently trending topics."""
        r = self.session.get("https://api.x.com/1.1/trends/place.json?id=1", timeout=10)
        if r.status_code == 200:
            trends = []
            for t in r.json()[0].get("trends", []):
                trends.append({
                    "name": t.get("name", ""),
                    "volume": t.get("tweet_volume", 0),
                    "url": t.get("url", ""),
                })
            return trends
        return []
    
    def get_user_tweets(self, username, count=20):
        """Get tweets from a specific user."""
        url = f"https://api.x.com/1.1/statuses/user_timeline.json"
        params = {"screen_name": username, "count": min(count, 200), "tweet_mode": "extended"}
        r = self.session.get(url, params=params, timeout=15)
        if r.status_code == 200:
            return [{
                "id": t.get("id_str"),
                "created_at": t.get("created_at"),
                "text": t.get("full_text", t.get("text", "")),
                "retweets": t.get("retweet_count", 0),
                "likes": t.get("favorite_count", 0),
            } for t in r.json()]
        return []
    
    def export_csv(self, tweets, filename):
        """Export tweets to CSV."""
        if not tweets:
            print("[-] No data to export")
            return
        keys = tweets[0].keys()
        with open(filename, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(tweets)
        print(f"[+] Exported {len(tweets)} tweets to {filename}")

def main():
    print(BANNER)
    
    if len(sys.argv) < 2:
        print("Usage:")
        print("  Search tweets:  python3 twitterscraper.py search \"<query>\" [--count 20]")
        print("  Trending:       python3 twitterscraper.py trending")
        print("  User tweets:    python3 twitterscraper.py user <username> [--count 20]")
        print("  Export CSV:     python3 twitterscraper.py search \"query\" --csv results.csv")
        print("  Hack trends:    python3 twitterscraper.py hack-trends")
        print("\nSet up cookies: place ~/.twitter_cookies.json with auth_token, ct0, twid, etc.")
        sys.exit(1)
    
    scraper = TwitterScraper()
    cmd = sys.argv[1]
    
    if cmd == "search":
        query = sys.argv[2] if len(sys.argv) > 2 else input("Search query: ")
        count = 20
        csv_file = None
        if "--count" in sys.argv:
            count = int(sys.argv[sys.argv.index("--count") + 1])
        if "--csv" in sys.argv:
            csv_file = sys.argv[sys.argv.index("--csv") + 1]
        
        tweets = scraper.search(query, count)
        for t in tweets[:count]:
            print(f"\n[{t.get('user','?')}] {t.get('text','')[:200]}")
            print(f"  ❤ {t.get('likes',0)}  🔄 {t.get('retweets',0)}  {t.get('url','')}")
        
        if csv_file:
            scraper.export_csv(tweets, csv_file)
        
        print(f"\n[+] Total: {len(tweets)} tweets")
    
    elif cmd == "trending":
        trends = scraper.search_trending()
        print("\n🔥 TOP TRENDING ON X:")
        for i, t in enumerate(trends[:20], 1):
            vol = f" ({t['volume']} posts)" if t['volume'] else ""
            print(f"  {i:2d}. {t['name']}{vol}")
    
    elif cmd == "user":
        if len(sys.argv) < 3:
            print("Usage: python3 twitterscraper.py user <username>")
            sys.exit(1)
        username = sys.argv[2]
        count = 20
        if "--count" in sys.argv:
            count = int(sys.argv[sys.argv.index("--count") + 1])
        tweets = scraper.get_user_tweets(username, count)
        for t in tweets[:count]:
            print(f"\n[{t.get('created_at','')}] {t.get('text','')[:200]}")
    
    elif cmd == "hack-trends":
        queries = [
            "CVE exploit", "0day vulnerability", "RCE bugbounty",
            "CISA KEV", "critical vulnerability", "cybersecurity news"
        ]
        all_tweets = []
        for q in queries:
            tweets = scraper.search(q, 5)
            all_tweets.extend(tweets)
            time.sleep(1)
        
        # Deduplicate and sort by engagement
        seen = set()
        unique = []
        for t in all_tweets:
            if t['id'] not in seen:
                seen.add(t['id'])
                unique.append(t)
        unique.sort(key=lambda x: x['likes'] + x['retweets'], reverse=True)
        
        print("\n🔥 TRENDING HACKING ISSUES:")
        print("═" * 60)
        for i, t in enumerate(unique[:15], 1):
            print(f"\n{i:2d}. [{t['user']}]")
            print(f"    {t['text'][:200]}")
            print(f"    ❤ {t['likes']}  🔄 {t['retweets']}  {t.get('url','')}")
        
        with open("hack_trends.json", "w") as f:
            json.dump(unique[:30], f, indent=2)
        print(f"\n[+] Saved to hack_trends.json")

if __name__ == "__main__":
    main()
