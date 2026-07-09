"""
词云生成模块 — jieba 分词 + wordcloud
"""

import re
import sys
from pathlib import Path
from collections import Counter

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from config import (
    CHINESE_FONT_PATHS, JIEBA_CUSTOM_WORDS, EXTRA_STOPWORDS,
    WORDCLOUD_DIR,
)


def _find_chinese_font() -> str | None:
    """自动检测可用的中文字体"""
    for path in CHINESE_FONT_PATHS:
        if Path(path).exists():
            return path
    return None


def _load_stopwords() -> set:
    """加载停用词表"""
    import jieba
    stopwords = set(EXTRA_STOPWORDS)
    # 尝试加载 jieba 内置停用词
    try:
        jieba_stopwords_file = Path(jieba.__file__).parent / "analyse" / "stopwords.txt"
        if jieba_stopwords_file.exists():
            with open(jieba_stopwords_file, "r", encoding="utf-8") as f:
                stopwords.update(line.strip() for line in f if line.strip())
    except Exception:
        pass
    return stopwords


def tokenize_comments(df: pd.DataFrame, text_col: str = "content",
                      sentiment_filter: str = None) -> Counter:
    """
    对评论进行分词并返回词频统计。

    参数:
        df: 评论DataFrame
        text_col: 评论文本列名
        sentiment_filter: None(全部) / "positive" / "negative" / "neutral"

    返回:
        Counter: 词 → 频率
    """
    import jieba

    # 添加自定义词典
    for word in JIEBA_CUSTOM_WORDS:
        jieba.add_word(word, freq=100)

    stopwords = _load_stopwords()

    # 筛选
    if sentiment_filter:
        texts = df[df["sentiment_label"] == sentiment_filter][text_col]
    else:
        texts = df[text_col]

    # 分词统计
    word_counter = Counter()
    for text in texts:
        if pd.isna(text):
            continue
        text = str(text).strip()
        # 去除URL、特殊字符
        text = re.sub(r'http\S+', '', text)
        text = re.sub(r'[^一-鿿\w]', '', text)
        if len(text) < 2:
            continue
        words = jieba.lcut(text)
        for w in words:
            w = w.strip()
            if len(w) >= 2 and w not in stopwords:
                word_counter[w] += 1

    return word_counter


def generate_wordcloud(word_counter: Counter, output_path: str = None,
                       width: int = 800, height: int = 600,
                       max_words: int = 200, title: str = None) -> Path | None:
    """
    生成词云图

    参数:
        word_counter: Counter 词频统计
        output_path: 输出路径，None则自动生成
        width, height: 图片尺寸
        max_words: 最大词数
        title: 标题

    返回:
        保存路径，失败返回 None
    """
    font_path = _find_chinese_font()
    if font_path is None:
        print("[词云] 未找到中文字体，将生成柱状图替代")
        return None

    try:
        from wordcloud import WordCloud
        import matplotlib.pyplot as plt

        wc = WordCloud(
            font_path=font_path,
            width=width,
            height=height,
            max_words=max_words,
            background_color="white",
            colormap="viridis",
            collocations=False,
        )
        wc.generate_from_frequencies(dict(word_counter))

        fig, ax = plt.subplots(figsize=(width / 100, height / 100), dpi=100)
        ax.imshow(wc, interpolation="bilinear")
        ax.axis("off")
        if title:
            ax.set_title(title, fontsize=18, fontproperties="SimHei" if font_path else None, pad=20)

        fig.tight_layout(pad=0)
        if output_path is None:
            output_path = str(WORDCLOUD_DIR / "wordcloud_all.png")

        fig.savefig(output_path, dpi=150, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        print(f"[词云] 已保存至: {output_path}")
        return Path(output_path)

    except ImportError as e:
        print(f"[词云] wordcloud库不可用: {e}，将生成词频柱状图替代")
        return None
    except Exception as e:
        print(f"[词云] 生成失败: {e}")
        return None


def generate_word_freq_bar(word_counter: Counter, output_path: str = None,
                           top_n: int = 30, title: str = "高频词 TOP30") -> Path:
    """
    词频柱状图 — wordcloud的备选方案
    """
    import matplotlib.pyplot as plt
    import matplotlib
    font_path = _find_chinese_font()
    if font_path:
        from matplotlib.font_manager import FontProperties
        fp = FontProperties(fname=font_path)
    else:
        fp = None

    top_words = word_counter.most_common(top_n)
    words, freqs = zip(*top_words) if top_words else ([], [])

    fig, ax = plt.subplots(figsize=(12, 8))
    colors = plt.cm.viridis([i / len(words) for i in range(len(words))]) if words else []
    ax.barh(range(len(words)), freqs, color=colors)
    ax.set_yticks(range(len(words)))
    ax.set_yticklabels(words, fontproperties=fp)
    ax.invert_yaxis()
    ax.set_xlabel("词频", fontproperties=fp)
    ax.set_title(title, fontproperties=fp, fontsize=16)
    fig.tight_layout()

    if output_path is None:
        output_path = str(WORDCLOUD_DIR / "word_freq_bar.png")

    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"[词频图] 已保存至: {output_path}")
    return Path(output_path)


def generate_all_word_artifacts(df: pd.DataFrame) -> dict:
    """
    生成所有词云/词频图：全量、正面、负面各一张。

    返回:
        { "all": path, "positive": path, "negative": path, "freq_bar_all": path }
    """
    results = {}

    # 全量
    counter_all = tokenize_comments(df)
    print(f"[分词] 全量词数: {len(counter_all)}")
    if counter_all:
        wc_path = generate_wordcloud(counter_all, title="万岁山武侠城 — 全量评论词云")
        if wc_path:
            results["all"] = wc_path
        bar_path = generate_word_freq_bar(counter_all, top_n=30,
                                          title="万岁山武侠城 — 高频词 TOP30")
        results["freq_bar_all"] = bar_path
        # 保存词频CSV
        freq_df = pd.DataFrame(counter_all.most_common(100), columns=["word", "frequency"])
        freq_path = WORDCLOUD_DIR / "word_frequency.csv"
        freq_df.to_csv(freq_path, index=False, encoding="utf-8-sig")
        results["freq_csv"] = freq_path

    # 正面
    counter_pos = tokenize_comments(df, sentiment_filter="positive")
    if counter_pos:
        wc_path = generate_wordcloud(counter_pos, title="万岁山武侠城 — 正面评论词云")
        if wc_path:
            results["positive"] = wc_path
        results["freq_bar_positive"] = generate_word_freq_bar(
            counter_pos, top_n=30,
            title="正面评论高频词 TOP30"
        )

    # 负面
    counter_neg = tokenize_comments(df, sentiment_filter="negative")
    if counter_neg:
        wc_path = generate_wordcloud(counter_neg, title="万岁山武侠城 — 负面评论词云")
        if wc_path:
            results["negative"] = wc_path
        results["freq_bar_negative"] = generate_word_freq_bar(
            counter_neg, top_n=30,
            title="负面评论高频词 TOP30"
        )

    return results
