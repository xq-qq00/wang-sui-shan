"""
抖音数据采集模块 — API 响应拦截方案 (不依赖CSS选择器)

原理: DrissionPage 监听浏览器发出的 XHR 请求，直接捕获 JSON 响应。
比解析HTML可靠得多，抖音改版也不影响。
"""
import sys, json, time, random, os, re
from pathlib import Path
from datetime import datetime

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from config import (
    SEARCH_KEYWORD, DATA_RAW, CHECKPOINT_DIR,
    REQUEST_DELAY_MIN, REQUEST_DELAY_MAX,
    SCROLL_PAUSE_MIN, SCROLL_PAUSE_MAX,
    CHECKPOINT_INTERVAL,
    TARGET_VIDEOS_MIN, TARGET_COMMENTS_PER_VIDEO,
)

def _sleep(label: str = "", min_s: float = None, max_s: float = None):
    if min_s is None: min_s = REQUEST_DELAY_MIN
    if max_s is None: max_s = REQUEST_DELAY_MAX
    wait = random.uniform(min_s, max_s)
    if label: print(f"  [wait] {label} ({wait:.1f}s)...")
    time.sleep(wait)


def _parse_count(raw) -> int:
    if not raw: return 0
    raw = str(raw).strip()
    try:
        if "亿" in raw: return int(float(raw.replace("亿", "")) * 100000000)
        if "w" in raw.lower() or "万" in raw:
            return int(float(raw.lower().replace("w", "").replace("万", "").strip()) * 10000)
        if "k" in raw.lower(): return int(float(raw.lower().replace("k", "").strip()) * 1000)
        return int(float(raw))
    except: return 0


class DouyinScraper:
    """抖音采集器 — API拦截方案"""

    def __init__(self, headless: bool = False):
        self.headless = headless
        self.page = None
        self.videos = []
        self.comments = []
        self._visited_vids = set()

    # ================================================================
    # 初始化 & 登录 (Cookie 持久化)
    # ================================================================

    def init_browser(self):
        from DrissionPage import ChromiumPage, ChromiumOptions
        co = ChromiumOptions()
        edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
        if Path(edge).exists():
            co.set_browser_path(edge)
            print("[Browser] Using Edge")
        co.set_argument("--disable-blink-features=AutomationControlled")
        co.set_argument("--no-sandbox")
        co.headless(self.headless)
        self.page = ChromiumPage(co)
        print("[Browser] Started")

    def login(self, timeout: int = 180) -> bool:
        """扫码登录 + Cookie 持久化"""
        cookie_file = CHECKPOINT_DIR / "douyin_cookies.json"

        self.page.get("https://www.douyin.com")
        _sleep("Loading", min_s=1, max_s=2)

        # Restore cookies
        if cookie_file.exists():
            try:
                with open(cookie_file, "r", encoding="utf-8") as f:
                    for c in json.load(f):
                        self.page.set.cookies(c)
                self.page.refresh()
                _sleep("Cookie restore", min_s=1, max_s=2)
                print("[Cookies] Restored")
            except Exception as e:
                print(f"[Cookies] Load failed: {e}")

        # Check if logged in
        if self._is_logged_in():
            print("[OK] Already logged in")
            return True

        # Scan QR
        print("\n" + "=" * 50)
        print("[Login] Scan QR code with Douyin APP")
        print("=" * 50)
        self.page.get("https://www.douyin.com")
        _sleep("Loading", min_s=1, max_s=2)

        print("[wait] Waiting for scan", end="", flush=True)
        elapsed = 0
        while elapsed < timeout:
            print(".", end="", flush=True)
            time.sleep(3)
            elapsed += 3
            if self._is_logged_in():
                print("\n[OK] Login success")
                self._save_cookies(cookie_file)
                return True
            if elapsed % 30 == 0:
                print(f"\n   Still waiting... ({timeout - elapsed}s timeout)")

        print(f"\n[WARN] Login timeout ({timeout}s)")
        return False

    def _is_logged_in(self) -> bool:
        try:
            url = self.page.url.lower()
            if "douyin.com/login" in url: return False
            # Check for login-related cookies
            for c in (self.page.get.cookies() or []):
                if c.get("name") in ("passport_csrf_token", "sessionid", "sso_uid_tt", "sid_guard"):
                    return True
            return True  # Default: if no login prompt found, assume logged in
        except:
            return True

    def _save_cookies(self, cookie_file: Path):
        try:
            with open(cookie_file, "w", encoding="utf-8") as f:
                json.dump(self.page.get.cookies(), f, ensure_ascii=False, indent=2)
            print(f"[Save] Cookies -> {cookie_file}")
        except Exception as e:
            print(f"[WARN] Cookie save failed: {e}")

    # ================================================================
    # 核心: API 响应拦截
    # ================================================================

    def _intercept_api(self, url_pattern: str, navigate_url: str,
                       wait_timeout: float = 10) -> dict | None:
        """
        导航到页面，拦截匹配 url_pattern 的 XHR 响应。
        返回解析后的 JSON。
        """
        self.page.listen.start(url_pattern)
        self.page.get(navigate_url)
        try:
            packet = self.page.listen.wait(timeout=wait_timeout)
            if packet and packet.response:
                return packet.response.body
        except Exception as e:
            print(f"  [Intercept] Timeout/Error waiting for {url_pattern}: {e}")
        finally:
            self.page.listen.stop()
        return None

    # ================================================================
    # 搜索视频 (拦截 search API)
    # ================================================================

    def search_videos(self, keyword: str = None, target: int = None) -> list[dict]:
        """拦截搜索 API 响应获取视频列表"""
        if keyword is None: keyword = SEARCH_KEYWORD
        if target is None: target = TARGET_VIDEOS_MIN

        encoded = keyword
        search_url = f"https://www.douyin.com/search/{encoded}?type=video"

        print(f"\n[Search] {keyword} (target: {target})")

        # Intercept the search API
        data = self._intercept_api("search/item/", search_url, wait_timeout=15)

        if not data:
            print("[Search] API interception failed, trying fallback...")
            return self._search_fallback(keyword, target)

        # Debug: print response type and keys
        if isinstance(data, dict):
            print(f"  [API] Response keys: {list(data.keys())[:8]}")
            inner = data.get("data", {})
            if isinstance(inner, dict):
                print(f"  [API] data keys: {list(inner.keys())[:8]}")
        elif isinstance(data, list):
            print(f"  [API] Response is array, length: {len(data)}")

        videos = self._parse_search_response(data)
        print(f"\n[Search] Got {len(videos)} videos from API")
        return videos[:target]

    def _parse_search_response(self, data: dict) -> list[dict]:
        """解析搜索 API 的 JSON 响应"""
        results = []
        items = []

        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            # Try common nested paths
            for path in [
                lambda d: d.get("data", {}).get("data", []),
                lambda d: d.get("data", []),
                lambda d: d.get("aweme_list", []),
                lambda d: d.get("items", []),
            ]:
                try:
                    val = path(data)
                    if isinstance(val, list) and val:
                        items = val
                        break
                except: pass
            if not items:
                # Search entire dict for any list value with >1 items
                for v in data.values():
                    if isinstance(v, list) and len(v) > 1:
                        items = v
                        break

        for item in items:
            try:
                aweme = item.get("aweme_info") or item
                vid = aweme.get("aweme_id") or item.get("aweme_id", "")
                if not vid: continue
                if str(vid) in self._visited_vids: continue

                stats = aweme.get("statistics") or {}
                author = aweme.get("author") or {}
                results.append({
                    "content_id": f"dy_{vid}",
                    "title": (aweme.get("desc") or "")[:200],
                    "blogger_name": author.get("nickname", ""),
                    "blogger_followers": author.get("follower_count", 0),
                    "likes": stats.get("digg_count", 0),
                    "comments_count": stats.get("comment_count", 0),
                    "shares": stats.get("share_count", 0),
                    "video_id": str(vid),
                    "video_url": f"https://www.douyin.com/video/{vid}",
                    "platform": "抖音",
                })
                self._visited_vids.add(str(vid))
            except Exception as e:
                continue
        return results

    def _search_fallback(self, keyword: str, target: int) -> list[dict]:
        """兜底: 从页面 HTML 中提取视频链接"""
        import re as _re
        print("  [Fallback] Extracting video links from page HTML...")
        html = self.page.html or ""
        # Find all /video/XXXXXXXXX patterns
        vids = set(_re.findall(r'/video/(\d{15,20})', html))
        results = []
        for vid in list(vids)[:target]:
            if vid in self._visited_vids: continue
            self._visited_vids.add(vid)
            results.append({
                "content_id": f"dy_{vid}",
                "title": "",
                "blogger_name": "",
                "blogger_followers": 0,
                "likes": 0,
                "comments_count": 0,
                "shares": 0,
                "video_id": vid,
                "video_url": f"https://www.douyin.com/video/{vid}",
                "platform": "抖音",
            })
        print(f"  [Fallback] Got {len(results)} videos from HTML")
        return results

    # ================================================================
    # 采集评论 (拦截 comment API)
    # ================================================================

    def scrape_comments(self, video: dict, max_comments: int = None) -> list[dict]:
        """拦截评论 API 响应获取评论"""
        if max_comments is None: max_comments = TARGET_COMMENTS_PER_VIDEO

        vid = video["video_id"]
        video_url = video["video_url"]

        # The comment API is called when we visit the video page
        data = self._intercept_api("comment/list/", video_url, wait_timeout=12)

        if not data:
            print(f"  [Comment] API not intercepted for {vid}, trying scroll...")
            return self._comment_fallback(video, max_comments)

        comments = self._parse_comment_response(data, video)
        print(f"  [Comments] {len(comments)} from API")

        # Try scrolling for more comments
        if len(comments) < max_comments:
            for i in range(5):
                self.page.scroll.down(300)
                time.sleep(0.8)
                # Try to intercept again
                self.page.listen.start("comment/list/")
                try:
                    packet = self.page.listen.wait(timeout=3)
                    if packet and packet.response:
                        more = self._parse_comment_response(packet.response.body, video)
                        new = [c for c in more if c["content"] not in {x["content"] for x in comments}]
                        comments.extend(new)
                        if len(comments) >= max_comments: break
                except:
                    pass
                finally:
                    self.page.listen.stop()

        return comments[:max_comments]

    def _parse_comment_response(self, data: dict, video: dict) -> list[dict]:
        """解析评论 API JSON"""
        results = []
        items = []

        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            for path in [
                lambda d: d.get("comments", []),
                lambda d: d.get("data", {}).get("comments", []),
                lambda d: d.get("comment_list", []),
            ]:
                try:
                    val = path(data)
                    if isinstance(val, list) and val:
                        items = val
                        break
                except: pass
            if not items:
                for v in data.values():
                    if isinstance(v, list) and len(v) > 0:
                        items = v
                        break

        for item in items:
            try:
                user = item.get("user") or {}
                results.append({
                    "comment_id": f"dy_{video['video_id']}_cmt_{item.get('cid', len(results))}",
                    "parent_content_id": video["content_id"],
                    "username": user.get("nickname", "匿名"),
                    "content": (item.get("text") or "").strip(),
                    "likes": item.get("digg_count", 0),
                    "reply_count": item.get("reply_comment_total", 0),
                    "publish_time": datetime.fromtimestamp(
                        item.get("create_time", 0)
                    ).isoformat() if item.get("create_time") else "",
                })
            except Exception:
                continue
        return results

    def _comment_fallback(self, video: dict, max_comments: int) -> list[dict]:
        """兜底: 滚动页面尝试获取评论"""
        comments = []
        for _ in range(10):
            self.page.scroll.down(300)
            time.sleep(1)
            # Try to find any text content
            eles = self.page.eles("css:span, p, div", timeout=1)
            for e in (eles or []):
                txt = (e.text or "").strip()
                if len(txt) >= 10 and len(txt) <= 500:
                    if txt not in {c["content"] for c in comments}:
                        comments.append({
                            "comment_id": f"dy_{video['video_id']}_cmt_{len(comments):04d}",
                            "parent_content_id": video["content_id"],
                            "username": "",
                            "content": txt,
                            "likes": 0,
                            "reply_count": 0,
                            "publish_time": "",
                        })
                        if len(comments) >= max_comments: break
            if len(comments) >= max_comments: break
        print(f"  [Fallback Comments] {len(comments)}")
        return comments

    # ================================================================
    # 主流程
    # ================================================================

    def run(self, keyword: str = None, target_videos: int = None,
            comments_per_video: int = None):
        if target_videos is None: target_videos = TARGET_VIDEOS_MIN
        if comments_per_video is None: comments_per_video = TARGET_COMMENTS_PER_VIDEO
        if keyword is None: keyword = SEARCH_KEYWORD

        try:
            self.init_browser()
            if not self.login():
                print("[WARN] Login uncertain, continuing anyway...")

            # Search
            video_list = self.search_videos(keyword, target_videos)
            if not video_list:
                print("[ERR] No videos found. Aborting.")
                return [], []

            # Save search results
            with open(DATA_RAW / "douyin_videos.json", "w", encoding="utf-8") as f:
                json.dump(video_list, f, ensure_ascii=False, indent=2)

            # Collect comments for each video
            for i, video in enumerate(video_list):
                print(f"\n{'='*50}")
                print(f"[{i+1}/{len(video_list)}] {video['title'][:50]}...")

                try:
                    video_comments = self.scrape_comments(video, comments_per_video)
                    video["comments_collected"] = len(video_comments)
                    self.videos.append(video)
                    self.comments.extend(video_comments)

                    # Append to JSONL
                    with open(DATA_RAW / "douyin_comments.jsonl", "a", encoding="utf-8") as f:
                        for c in video_comments:
                            f.write(json.dumps(c, ensure_ascii=False) + "\n")

                    if (i + 1) % CHECKPOINT_INTERVAL == 0:
                        self._checkpoint()
                except Exception as e:
                    print(f"  [ERR] {e}")
                    continue

                _sleep("Next video", min_s=REQUEST_DELAY_MIN, max_s=REQUEST_DELAY_MAX)

            # Final save
            self._checkpoint()
            self._final_save()

            print(f"\n{'='*60}")
            print(f"[Done] {len(self.videos)} videos, {len(self.comments)} comments")
            print(f"  Data: {DATA_RAW}")
            print(f"{'='*60}")

        except KeyboardInterrupt:
            print("\n[WARN] Interrupted. Saving progress...")
            self._checkpoint()
        except Exception as e:
            print(f"\n[ERR] {e}")
            self._checkpoint()
            raise
        finally:
            if self.page:
                self.page.quit()
                print("[Browser] Closed")

        return self.videos, self.comments

    def _checkpoint(self):
        import pickle
        ckpt = {"videos": self.videos, "comments": self.comments,
                "visited_vids": list(self._visited_vids),
                "timestamp": datetime.now().isoformat()}
        with open(CHECKPOINT_DIR / "douyin_checkpoint.pkl", "wb") as f:
            pickle.dump(ckpt, f)
        print(f"  [Save] Checkpoint ({len(self.videos)}v, {len(self.comments)}c)")

    def _final_save(self):
        import pandas as pd
        # Videos
        if self.videos:
            with open(DATA_RAW / "douyin_videos.json", "w", encoding="utf-8") as f:
                json.dump(self.videos, f, ensure_ascii=False, indent=2)
            pd.DataFrame(self.videos).to_csv(DATA_RAW / "douyin_videos.csv",
                                             index=False, encoding="utf-8-sig")
        # Comments
        if self.comments:
            pd.DataFrame(self.comments).to_csv(DATA_RAW / "douyin_comments.csv",
                                               index=False, encoding="utf-8-sig")
        print(f"\n[Save] Final data -> {DATA_RAW}")


def scrape_douyin(keyword=None, target_videos=None, comments_per_video=None):
    scraper = DouyinScraper(headless=False)
    return scraper.run(keyword, target_videos, comments_per_video)


if __name__ == "__main__":
    scrape_douyin()
