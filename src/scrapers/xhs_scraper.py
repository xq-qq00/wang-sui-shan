"""
小红书数据采集模块 — 双策略采集方案

小红书反爬极其严格，本模块提供两种策略：
  Strategy A: DrissionPage 浏览器自动化采集
  Strategy B: 手动复制 API 数据导入（推荐，最可靠）
"""

import sys
import json
import time
import random
from pathlib import Path
from datetime import datetime

import os
import sys
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from config import (
    SEARCH_KEYWORD, DATA_RAW, CHECKPOINT_DIR,
    REQUEST_DELAY_MIN, REQUEST_DELAY_MAX,
    TARGET_VIDEOS_MIN,
)


def _softer_delay(label: str = "", min_s: float = 5, max_s: float = 12):
    """小红书需要更保守的延迟"""
    wait = random.uniform(min_s, max_s)
    if label:
        print(f"   {label} ({wait:.1f}s)...")
    time.sleep(wait)


class XHSScraper:
    """小红书数据采集器 — 多策略"""

    def __init__(self):
        self.page = None
        self.notes = []
        self.comments = []

    # ── Strategy A: DrissionPage API 拦截 ──

    def init_browser(self):
        """初始化浏览器"""
        try:
            from DrissionPage import ChromiumPage, ChromiumOptions
        except ImportError:
            print(" DrissionPage 未安装。请运行: pip install DrissionPage")
            raise

        co = ChromiumOptions()
        edge_path = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
        if Path(edge_path).exists():
            co.set_browser_path(edge_path)

        co.set_argument("--disable-blink-features=AutomationControlled")
        co.headless(False)  # XHS 必须可见模式

        self.page = ChromiumPage(co)
        print("[浏览器] XHS采集器已启动")

    def login(self, timeout: int = 180) -> bool:
        """登录小红书 — 轮询检测 + Cookie持久化"""
        import json as _json

        cookie_file = CHECKPOINT_DIR / "xhs_cookies.json"

        self.page.get("https://www.xiaohongshu.com/explore")
        _softer_delay("首页加载", min_s=5, max_s=8)

        # ── 尝试恢复 Cookies ──
        if cookie_file.exists():
            try:
                with open(cookie_file, "r", encoding="utf-8") as f:
                    saved = _json.load(f)
                for c in saved:
                    self.page.set.cookies(c)
                self.page.refresh()
                _softer_delay("Cookie恢复后刷新", min_s=3, max_s=5)
                print("[Cookies] 已加载，验证中...")
            except Exception as e:
                print(f"[Cookies] 加载失败: {e}")

        # ── 检测登录状态 ──
        if self._is_logged_in():
            print(" 小红书已登录 (Cookie有效)")
            return True

        # ── 引导扫码 ──
        print("\n" + "=" * 50)
        print(" 需要登录小红书！")
        print("   请用「小红书APP」扫描页面上的二维码")
        print("   扫码成功后会自动继续...")
        print("=" * 50)

        # ── 轮询等待 ──
        print(" 等待扫码登录", end="", flush=True)
        elapsed = 0
        poll_interval = 3

        while elapsed < timeout:
            print(".", end="", flush=True)
            time.sleep(poll_interval)
            elapsed += poll_interval

            if self._is_logged_in():
                print("\n 登录成功！")
                self._save_cookies(cookie_file)
                return True

            if elapsed % 30 == 0:
                print(f"\n    仍在等待... ({timeout - elapsed}秒后超时)")

        print(f"\n 登录超时 ({timeout}秒)")
        return False

    def _is_logged_in(self) -> bool:
        """检测小红书是否已登录"""
        try:
            # 方法1: 不在登录页
            if "login" in self.page.url.lower():
                return False

            # 方法2: 登录弹窗是否还存在
            login_modal = self.page.ele("css:.login-component, .login-container, [class*='login-modal']", timeout=1)
            if login_modal and login_modal.is_displayed():
                return False

            # 方法3: Cookie 中有用户标识
            cookies = self.page.get.cookies()
            for c in cookies:
                if c.get("name") in ("web_session", "a1", "webId", "acw_tc"):
                    return True

            # 方法4: 页面有用户相关元素
            user_indicators = [
                "css:[class*='user']",
                "css:[class*='avatar'] img",
                "css:.side-bar-user",
            ]
            for sel in user_indicators:
                if self.page.ele(sel, timeout=1):
                    return True

            return False
        except Exception:
            return False

    def _save_cookies(self, cookie_file: Path):
        """保存 Cookies"""
        import json as _json
        try:
            cookies = self.page.get.cookies()
            with open(cookie_file, "w", encoding="utf-8") as f:
                _json.dump(cookies, f, ensure_ascii=False, indent=2)
            print(f" Cookies 已保存 -> {cookie_file}")
        except Exception as e:
            print(f" Cookie 保存失败: {e}")

    def search_notes(self, keyword: str = None, target: int = 10) -> list[dict]:
        """
        搜索笔记（拦截API响应获取结构化数据）
        """
        if keyword is None:
            keyword = SEARCH_KEYWORD

        search_url = f"https://www.xiaohongshu.com/search_result?keyword={keyword}&source=web_search_result_notes"
        print(f"\n XHS搜索: {search_url}")
        self.page.get(search_url)
        _softer_delay("搜索页加载", min_s=6, max_s=10)

        notes = []

        # 尝试从页面中提取笔记卡片
        for scroll in range(10):
            # 尝试多种选择器
            cards = self.page.eles("css:section.note-item, div[class*='note-item'], div[class*='feeds-page'] section", timeout=3)

            for card in cards:
                try:
                    # 提取标题
                    title_ele = card.ele("css:a.title, [class*='title'], span[class*='title']", timeout=1)
                    if not title_ele:
                        title_ele = card.ele("css:[class*='note'] span", timeout=1)
                    title = title_ele.text.strip() if title_ele else ""
                    if not title or len(title) < 3:
                        continue

                    # 提取链接
                    link_ele = card.ele("css:a[href*='explore']", timeout=1)
                    if not link_ele:
                        link_ele = card.ele("css:a", timeout=1)
                    note_url = link_ele.attr("href") if link_ele else ""

                    # 提取作者
                    author_ele = card.ele("css:[class*='author'], [class*='name'], [class*='nickname']", timeout=1)
                    author = author_ele.text.strip() if author_ele else ""

                    # 提取点赞
                    like_ele = card.ele("css:[class*='like'] span, [class*='count']", timeout=1)
                    likes = 0
                    if like_ele:
                        likes = self._parse_count(like_ele.text)

                    note = {
                        "content_id": f"xhs_{abs(hash(title)) % 10000:04d}",
                        "title": title,
                        "blogger_name": author,
                        "likes": likes,
                        "note_url": note_url if note_url.startswith("http") else f"https://www.xiaohongshu.com{note_url}",
                        "platform": "小红书",
                    }
                    if note["title"] not in [n["title"] for n in notes]:
                        notes.append(note)
                        print(f"  [{len(notes)}] {title[:45]}... |  {likes:,}")

                    if len(notes) >= target:
                        break
                except Exception as e:
                    continue

            if len(notes) >= target:
                break

            # 滚动
            self.page.scroll.down(random.randint(500, 800))
            _softer_delay("", min_s=3, max_s=6)

        print(f" XHS搜索完成: {len(notes)} 条笔记")

        # 保存
        if notes:
            with open(DATA_RAW / "xhs_notes.json", "w", encoding="utf-8") as f:
                json.dump(notes, f, ensure_ascii=False, indent=2)

        return notes

    def scrape_note_comments(self, note_url: str, max_comments: int = 50) -> list[dict]:
        """
        进入笔记详情页采集评论。
        XHS 评论加载策略更谨慎。
        """
        print(f"\n 进入笔记: {note_url[:60]}...")
        self.page.get(note_url)
        _softer_delay("笔记页加载", min_s=5, max_s=8)

        comments = []
        for _ in range(8):
            comment_eles = self.page.eles("css:[class*='comment-item'], [class*='CommentItem'], div[class*='comment'] > div", timeout=2)

            for ele in comment_eles:
                try:
                    content_ele = ele.ele("css:[class*='content'], [class*='text'], span", timeout=1)
                    if not content_ele:
                        continue
                    content = content_ele.text.strip()
                    if not content or len(content) < 2:
                        continue
                    if any(c["content"] == content for c in comments):
                        continue

                    comments.append({
                        "comment_id": f"xhs_cmt_{len(comments):04d}",
                        "content": content,
                        "username": "",
                        "likes": 0,
                        "publish_time": datetime.now().isoformat(),
                    })

                    if len(comments) >= max_comments:
                        break
                except Exception:
                    continue

            if len(comments) >= max_comments:
                break

            self.page.scroll.down(random.randint(300, 600))
            _softer_delay("", min_s=2, max_s=4)

        print(f"   采集 {len(comments)} 条评论")
        return comments

    def run_strategy_a(self, keyword: str = None, target_notes: int = 10) -> tuple[list, list]:
        """运行策略A：浏览器自动化采集"""
        try:
            self.init_browser()
            self.login()

            notes = self.search_notes(keyword, target_notes)

            all_comments = []
            for i, note in enumerate(notes[:target_notes]):
                if note.get("note_url"):
                    try:
                        note_comments = self.scrape_note_comments(note["note_url"])
                        for c in note_comments:
                            c["parent_content_id"] = note["content_id"]
                        all_comments.extend(note_comments)

                        # 保存
                        with open(DATA_RAW / "xhs_comments.jsonl", "a", encoding="utf-8") as f:
                            for c in note_comments:
                                f.write(json.dumps(c, ensure_ascii=False) + "\n")
                    except Exception as e:
                        print(f"   评论采集失败: {e}")
                        continue

                    _softer_delay("下一条笔记", min_s=5, max_s=10)

            return notes, all_comments
        finally:
            if self.page:
                self.page.quit()

    @staticmethod
    def _parse_count(raw: str) -> int:
        if not raw:
            return 0
        raw = str(raw).strip()
        try:
            if "万" in raw:
                return int(float(raw.replace("万", "")) * 10000)
            if "w" in raw.lower():
                return int(float(raw.lower().replace("w", "")) * 10000)
            return int(float(raw))
        except (ValueError, TypeError):
            return 0


# ── Strategy B: 手动导入 API 数据 ──

def import_from_api_json(json_file: str) -> pd.DataFrame:
    """
    从小红书开发者工具的 API 响应 JSON 导入笔记数据。

    使用方式:
        1. 在小红书网页版打开开发者工具 (F12)
        2. 搜索"万岁山武侠城"
        3. 在 Network 标签中找到 /api/sns/web/v1/search/notes 请求
        4. 复制响应内容保存为 JSON 文件
        5. 调用此函数导入
    """
    with open(json_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    notes = []
    items = data.get("data", {}).get("items", [])
    for item in items:
        note_card = item.get("note_card", {})
        user = item.get("user", {})
        interact = item.get("interact_info", {})

        note = {
            "content_id": item.get("note_id", ""),
            "title": note_card.get("display_title", ""),
            "blogger_name": user.get("nickname", ""),
            "blogger_followers": user.get("follower_count", 0),
            "likes": interact.get("liked_count", 0),
            "comments_count": interact.get("comment_count", 0),
            "shares": interact.get("share_count", 0),
            "collects": interact.get("collected_count", 0),
            "publish_time": datetime.fromtimestamp(
                note_card.get("time", 0) / 1000
            ).isoformat() if note_card.get("time") else "",
            "platform": "小红书",
        }
        notes.append(note)

    df = pd.DataFrame(notes)
    print(f" 从 API JSON 导入 {len(df)} 条笔记")
    return df


# ── 如果自动采集失败，请使用 Strategy B 手动导入 API 数据 ──

# ── 便捷函数 ──

def scrape_xhs(keyword: str = None, target_notes: int = 10):
    """便捷函数：一行启动小红书采集"""
    scraper = XHSScraper()
    return scraper.run_strategy_a(keyword, target_notes)


if __name__ == "__main__":
    print("小红书采集器就绪。")
    print("推荐流程：")
    print("  1. 手动登录小红书网页版")
    print("  2. 搜索'万岁山武侠城'")
    print("  3. F12 → Network → 复制 /api/sns/web/v1/search/notes 响应")
    print("  4. 调用 import_from_api_json('response.json') 导入")
