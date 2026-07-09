"""
万岁山武侠城 社交媒体数据分析 — 集中配置文件
"""

import os
from pathlib import Path

# ==============================================
# 路径设置
# ==============================================
PROJECT_ROOT = Path(__file__).parent
DATA_DIR = PROJECT_ROOT / "data"
DATA_RAW = DATA_DIR / "raw"
DATA_PROCESSED = DATA_DIR / "processed"
CHECKPOINT_DIR = DATA_DIR / "checkpoints"
OUTPUT_DIR = PROJECT_ROOT / "outputs"
CHART_DIR = OUTPUT_DIR / "charts"
WORDCLOUD_DIR = OUTPUT_DIR / "wordclouds"
REPORT_DIR = OUTPUT_DIR / "reports"

# 确保目录存在
for d in [DATA_DIR, DATA_RAW, DATA_PROCESSED,
          CHECKPOINT_DIR, CHART_DIR, WORDCLOUD_DIR, REPORT_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# ==============================================
# 搜索与采集参数
# ==============================================
SEARCH_KEYWORD = "万岁山武侠城"
PLATFORMS = ["douyin", "xiaohongshu"]

# 采集目标
TARGET_VIDEOS_MIN = 15
TARGET_COMMENTS_PER_VIDEO = 30
TARGET_TOTAL_COMMENTS = 3000

# 采集控制
MAX_RETRIES = 3
RETRY_BACKOFF_BASE = 2  # 指数退避基数（秒）
REQUEST_DELAY_MIN = 1    # 最小请求间隔（秒）
REQUEST_DELAY_MAX = 2    # 最大请求间隔（秒）
CHECKPOINT_INTERVAL = 3  # 每N条保存一次断点
SCROLL_PAUSE_MIN = 1     # 评论滚动间隔下限
SCROLL_PAUSE_MAX = 2     # 评论滚动间隔上限

# ==============================================
# 情感分析参数
# ==============================================
# DeepSeek API
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-chat"
DEEPSEEK_MAX_TOKENS = 2000
DEEPSEEK_TEMPERATURE = 0.1
DEEPSEEK_BATCH_SIZE = 10      # 每批处理的评论数
DEEPSEEK_MAX_RPM = 60         # 每分钟最大请求数

# SnowNLP 阈值
SNOWNLP_POSITIVE_THRESHOLD = 0.6
SNOWNLP_NEGATIVE_THRESHOLD = 0.4

# ==============================================
# 词云参数
# ==============================================
# Windows 中文字体路径
CHINESE_FONT_PATHS = [
    "C:/Windows/Fonts/simhei.ttf",        # 黑体
    "C:/Windows/Fonts/msyh.ttc",          # 微软雅黑
    "C:/Windows/Fonts/simsun.ttc",        # 宋体
    "C:/Windows/Fonts/STKAITI.ttf",       # 华文楷体
]

# jieba 自定义词典
JIEBA_CUSTOM_WORDS = [
    "万岁山", "武侠城", "王婆说媒", "万岁山武侠城",
    "NPC表演", "NPC互动", "打卡", "网红", "景区",
    "王婆", "武侠", "穿越", "沉浸式", "演出",
    "一日游", "名场面", "避雷", "种草", "排队",
]

# 额外停用词
EXTRA_STOPWORDS = [
    "一个", "可以", "真的", "感觉", "觉得", "就是",
    "这个", "那个", "还是", "不过", "但是", "因为",
    "所以", "如果", "虽然", "而且", "然后", "什么",
    "没有", "不是", "知道", "看到", "应该", "可能",
    "已经", "比较", "大家", "他们", "我们", "你们",
    "自己", "怎么", "为什么", "怎么样", "啥", "吧",
    "吗", "呢", "哦", "啊", "哈", "呀", "呃", "嘛",
    "的", "了", "在", "是", "我", "有", "和", "就",
    "不", "人", "都", "一", "他", "这", "中", "大",
    "说", "看", "去", "也", "很", "要", "会", "可",
    "对", "好", "还", "那", "你", "想", "能", "上",
    "下", "来", "到", "过", "把", "让", "被", "给",
    "被", "从", "与", "或", "及", "等", "更", "最",
]

# ==============================================
# 内容分类关键词
# ==============================================
CONTENT_TYPE_KEYWORDS = {
    "NPC表演": ["NPC", "npc", "王婆", "表演", "互动", "演员", "角色", "装扮",
                "cos", "节目", "演出", "说媒", "即兴", "搞笑NPC"],
    "游客Vlog": ["vlog", "Vlog", "VLOG", "打卡", "一日游", "攻略", "游玩",
                 "游记", "记录", "带爸妈", "带娃", "周末", "旅行", "旅游"],
    "官方宣传": ["官方", "景区", "宣传片", "全景", "航拍", "活动预告", "新节目",
                "官方号", "景区发布", "文旅", "推介"],
    "素人随手拍": ["路过", "随手拍", "偶遇", "随拍", "实拍", "现场", "拍到",
                  "手机拍", "原相机", "无滤镜"],
    "其他": [],  # 兜底分类
}

APPEAL_TYPE_KEYWORDS = {
    "搞笑": ["搞笑", "笑死", "笑疯", "哈哈哈", "名场面", "逗", "欢乐", "幽默",
            "笑点", "好笑", "笑哭", "肚子疼", "乐死", "段子"],
    "风景美": ["风景", "好看", "美", "漂亮", "震撼", "壮观", "夜景", "拍照",
              "出片", "景色", "美景", "绝美", "仙境", "太美了"],
    "性价比高": ["免费", "便宜", "值", "性价比", "划算", "不贵", "物价",
                "门票", "价格", "白菜价", "学生票", "半价"],
    "猎奇": ["好奇", "神奇", "没见过", "特别", "独特", "有意思", "新鲜",
            "稀奇", "创意", "脑洞", "没想到", "居然", "竟然"],
    "情感共鸣": ["感动", "泪目", "温暖", "回忆", "小时候", "怀念", "情怀",
                "武侠梦", "江湖", "热血", "童年", "经典", "记忆"],
    "其他": [],
}

# ==============================================
# 互动评分权重
# ==============================================
ENGAGEMENT_WEIGHTS = {
    "likes": 0.4,
    "comments": 0.3,
    "shares": 0.3,
}
