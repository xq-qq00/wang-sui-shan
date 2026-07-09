"""
图表生成模块 — 所有 matplotlib/seaborn 可视化
"""

import sys
from pathlib import Path

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")  # 非交互后端
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from config import CHART_DIR

# ---------------------------------------------------------------------------
# 中文字体设置
# ---------------------------------------------------------------------------

def _setup_chinese_font():
    """设置 matplotlib 中文字体"""
    from config import CHINESE_FONT_PATHS as PATHS

    for font_path in PATHS:
        if Path(font_path).exists():
            from matplotlib.font_manager import FontProperties, fontManager
            try:
                # 注册字体
                prop = FontProperties(fname=font_path)
                font_name = prop.get_name()
                # 添加到字体管理器
                fontManager.addfont(font_path)
                # 设置默认字体
                plt.rcParams["font.family"] = font_name
                plt.rcParams["axes.unicode_minus"] = False
                print(f"[图表] 使用字体: {font_path}")
                return font_path
            except Exception as e:
                print(f"[图表] 字体加载失败 {font_path}: {e}")
                continue

    print("[图表] 未找到中文字体，可能显示为方块")
    plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    return None


_setup_chinese_font()

# ----- 颜色方案 -----
COLORS = {
    "positive": "#2ecc71",
    "negative": "#e74c3c",
    "neutral": "#95a5a6",
    "douyin": "#111111",
    "xiaohongshu": "#fe2c55",
    "douyin_light": "#333333",
    "xhs_light": "#ff6b81",
}

CONTENT_TYPE_COLORS = {
    "NPC表演": "#e74c3c",
    "游客Vlog": "#3498db",
    "官方宣传": "#f39c12",
    "素人随手拍": "#9b59b6",
    "其他": "#95a5a6",
}

APPEAL_TYPE_COLORS = {
    "搞笑": "#e74c3c",
    "风景美": "#2ecc71",
    "性价比高": "#f39c12",
    "猎奇": "#3498db",
    "情感共鸣": "#e91e63",
    "其他": "#95a5a6",
}

# ----- 通用样式 -----
plt.rcParams.update({
    "figure.dpi": 120,
    "savefig.dpi": 150,
    "savefig.bbox": "tight",
    "figure.facecolor": "white",
})


# ================================================================
# 图1: 情感分布饼图
# ================================================================

def plot_sentiment_pie(stats: dict, output_path: str = None) -> Path:
    """情感分布饼图"""
    labels = ["正面 (想去)", "负面 (不想去)", "中立"]
    sizes = [stats["positive_count"], stats["negative_count"], stats["neutral_count"]]
    colors_list = [COLORS["positive"], COLORS["negative"], COLORS["neutral"]]
    explode = (0.05, 0.05, 0.0)

    fig, ax = plt.subplots(figsize=(8, 6))
    wedges, texts, autotexts = ax.pie(
        sizes, explode=explode, labels=labels, colors=colors_list,
        autopct="%1.1f%%", startangle=140,
        textprops={"fontsize": 13}
    )
    for at in autotexts:
        at.set_fontsize(12)
        at.set_fontweight("bold")

    ax.set_title(f"万岁山武侠城 — 评论情感分布\n(共 {stats['total']:,} 条评论)", fontsize=15, pad=20)

    if output_path is None:
        output_path = str(CHART_DIR / "sentiment_pie.png")
    fig.savefig(output_path)
    plt.close(fig)
    print(f"[图表] 情感饼图: {output_path}")
    return Path(output_path)


# ================================================================
# 图2: 分平台情感对比
# ================================================================

def plot_sentiment_by_platform(df: pd.DataFrame, output_path: str = None) -> Path:
    """分平台情感对比柱状图"""
    if "platform" not in df.columns or "sentiment_label" not in df.columns:
        raise ValueError("需要 'platform' 和 'sentiment_label' 列")

    platforms = df["platform"].unique()
    sentiments = ["positive", "negative", "neutral"]
    labels = ["正面", "负面", "中立"]

    fig, ax = plt.subplots(figsize=(10, 6))
    x = np.arange(len(sentiments))
    width = 0.35
    colors_list = [COLORS["positive"], COLORS["negative"], COLORS["neutral"]]

    for i, pf in enumerate(platforms):
        pf_df = df[df["platform"] == pf]
        counts = [sum(pf_df["sentiment_label"] == s) for s in sentiments]
        pcts = [c / len(pf_df) * 100 if len(pf_df) > 0 else 0 for c in counts]
        bars = ax.bar(x + i * width, pcts, width,
                      label=f"{pf} ({len(pf_df)}条)",
                      color=[c for c in colors_list], alpha=0.85 if i == 0 else 0.65)
        # 百分比标签
        for bar, pct in zip(bars, pcts):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1,
                    f"{pct:.1f}%", ha="center", va="bottom", fontsize=10)

    ax.set_ylabel("占比 (%)", fontsize=12)
    ax.set_title("分平台评论情感分布对比", fontsize=14, pad=15)
    ax.set_xticks(x + width / 2)
    ax.set_xticklabels(labels, fontsize=12)
    ax.legend(fontsize=11)
    ax.set_ylim(0, max(80, ax.get_ylim()[1] * 1.1))

    if output_path is None:
        output_path = str(CHART_DIR / "sentiment_by_platform.png")
    fig.savefig(output_path)
    plt.close(fig)
    return Path(output_path)


# ================================================================
# 图3: 内容类型分布
# ================================================================

def plot_content_type_distribution(df: pd.DataFrame, output_path: str = None) -> Path:
    """内容类型分布环形图"""
    type_counts = df["content_type"].value_counts()

    fig, ax = plt.subplots(figsize=(8, 8))
    colors = [CONTENT_TYPE_COLORS.get(t, "#95a5a6") for t in type_counts.index]

    wedges, texts, autotexts = ax.pie(
        type_counts.values, labels=type_counts.index, colors=colors,
        autopct="%1.1f%%", startangle=90, pctdistance=0.82,
        wedgeprops={"width": 0.4}
    )
    for t in texts:
        t.set_fontsize(11)
    for at in autotexts:
        at.set_fontsize(10)

    ax.set_title("万岁山武侠城 — 视频内容类型分布", fontsize=14, pad=20)
    ax.legend(wedges, [f"{l} ({v}条)" for l, v in zip(type_counts.index, type_counts.values)],
              title="内容类型", loc="center left", bbox_to_anchor=(1, 0, 0.5, 1))

    if output_path is None:
        output_path = str(CHART_DIR / "content_type_distribution.png")
    fig.savefig(output_path)
    plt.close(fig)
    return Path(output_path)


# ================================================================
# 图4: 内容类型 vs 互动量
# ================================================================

def plot_engagement_by_type(df: pd.DataFrame, dimension: str = "content_type",
                            output_path: str = None) -> Path:
    """按类型展示互动量排行柱状图"""
    if "engagement_score" not in df.columns:
        from src.analysis.engagement_analyzer import compute_engagement_score
        df = compute_engagement_score(df)

    stats = df.groupby(dimension).agg(
        avg_likes=("likes", "mean"),
        avg_comments=("comments_count", "mean"),
        avg_shares=("shares", "mean"),
        avg_engagement=("engagement_score", "mean"),
        count=("content_id", "count")
    ).sort_values("avg_engagement", ascending=True)

    color_map = CONTENT_TYPE_COLORS if dimension == "content_type" else APPEAL_TYPE_COLORS

    fig, axes = plt.subplots(1, 3, figsize=(16, 8), sharey=False)
    fig.suptitle(f"万岁山武侠城 — 按{dimension}互动表现对比", fontsize=15, y=1.02)

    metrics = [
        ("avg_likes", "平均点赞", "#e74c3c"),
        ("avg_comments", "平均评论", "#3498db"),
        ("avg_shares", "平均分享", "#2ecc71"),
    ]

    for ax, (col, title, base_color) in zip(axes, metrics):
        bars = ax.barh(stats.index, stats[col], color=[
            color_map.get(t, "#95a5a6") for t in stats.index
        ], alpha=0.85, edgecolor="white", linewidth=0.5)

        for bar, val in zip(bars, stats[col]):
            if val >= 10000:
                label = f"{val / 10000:.1f}w"
            elif val >= 1000:
                label = f"{val / 1000:.1f}k"
            else:
                label = f"{val:.0f}"
            ax.text(bar.get_width() + max(stats[col]) * 0.02,
                    bar.get_y() + bar.get_height() / 2,
                    label, va="center", fontsize=9)

        ax.set_title(title, fontsize=12)
        ax.set_xlim(0, max(stats[col]) * 1.25)

    fig.tight_layout()

    suffix = "content" if dimension == "content_type" else "appeal"
    if output_path is None:
        output_path = str(CHART_DIR / f"engagement_by_{suffix}.png")
    fig.savefig(output_path)
    plt.close(fig)
    return Path(output_path)


# ================================================================
# 图5: 吸睛点热力图
# ================================================================

def plot_appeal_heatmap(df: pd.DataFrame, output_path: str = None) -> Path:
    """内容类型 × 吸睛点 交叉表热力图"""
    if "content_type" not in df.columns or "appeal_type" not in df.columns:
        raise ValueError("需要 'content_type' 和 'appeal_type' 列")

    cross = pd.crosstab(df["content_type"], df["appeal_type"])

    if cross.empty:
        print("[图表] 交叉表为空，跳过热力图")
        return None

    fig, ax = plt.subplots(figsize=(10, 6))
    im = ax.imshow(cross.values, cmap="YlOrRd", aspect="auto")

    # 标注数值
    for i in range(cross.shape[0]):
        for j in range(cross.shape[1]):
            val = cross.values[i, j]
            ax.text(j, i, str(val), ha="center", va="center",
                    fontsize=11, fontweight="bold",
                    color="white" if val > cross.values.max() / 2 else "black")

    ax.set_xticks(range(cross.shape[1]))
    ax.set_xticklabels(cross.columns, rotation=45, ha="right", fontsize=11)
    ax.set_yticks(range(cross.shape[0]))
    ax.set_yticklabels(cross.index, fontsize=11)
    ax.set_title("万岁山武侠城 — 内容类型 × 吸睛点", fontsize=14, pad=15)

    fig.colorbar(im, ax=ax, shrink=0.8, label="数量")
    fig.tight_layout()

    if output_path is None:
        output_path = str(CHART_DIR / "appeal_heatmap.png")
    fig.savefig(output_path)
    plt.close(fig)
    return Path(output_path)


# ================================================================
# 图6: 博主热度变化（如果有前后对比数据）
# ================================================================

def plot_blogger_heat_gain(df: pd.DataFrame, output_path: str = None) -> Path:
    """博主平均互动量排行 (近似热度变化)"""
    if "blogger_name" not in df.columns:
        print("[图表] 无博主数据，跳过")
        return None

    blogger_stats = df.groupby("blogger_name").agg(
        avg_likes=("likes", "mean"),
        video_count=("content_id", "count"),
        total_likes=("likes", "sum"),
    ).sort_values("avg_likes", ascending=True).tail(15)

    fig, ax = plt.subplots(figsize=(10, 8))
    bars = ax.barh(blogger_stats.index, blogger_stats["avg_likes"],
                   color="#3498db", alpha=0.85)

    for bar, val, cnt in zip(bars, blogger_stats["avg_likes"], blogger_stats["video_count"]):
        if val >= 10000:
            label = f"{val / 10000:.1f}w ({cnt}条)"
        elif val >= 1000:
            label = f"{val / 1000:.1f}k ({cnt}条)"
        else:
            label = f"{val:.0f} ({cnt}条)"
        ax.text(bar.get_width() + max(blogger_stats["avg_likes"]) * 0.02,
                bar.get_y() + bar.get_height() / 2,
                label, va="center", fontsize=9)

    ax.set_title("博主平均点赞量 TOP15", fontsize=14)
    ax.set_xlabel("平均点赞数", fontsize=12)
    ax.set_xlim(0, max(blogger_stats["avg_likes"]) * 1.3)

    if output_path is None:
        output_path = str(CHART_DIR / "blogger_heat.png")
    fig.savefig(output_path)
    plt.close(fig)
    return Path(output_path)


# ================================================================
# 批量生成所有图表
# ================================================================

def generate_all_charts(df_comments: pd.DataFrame,
                        df_content: pd.DataFrame,
                        sentiment_stats: dict) -> dict:
    """
    批量生成所有分析图表。

    参数:
        df_comments: 带情感标签的评论DataFrame
        df_content: 带内容分类的视频/笔记DataFrame
        sentiment_stats: 情感统计摘要

    返回:
        {chart_name: Path} 所有生成图表的路径
    """
    results = {}

    # 图1: 情感饼图
    results["sentiment_pie"] = plot_sentiment_pie(sentiment_stats)

    # 图2: 分平台情感对比
    if "platform" in df_comments.columns:
        try:
            results["sentiment_by_platform"] = plot_sentiment_by_platform(df_comments)
        except Exception as e:
            print(f"[图表] 分平台情感图失败: {e}")

    # 图3: 内容类型分布
    if "content_type" in df_content.columns:
        try:
            results["content_type_dist"] = plot_content_type_distribution(df_content)
        except Exception as e:
            print(f"[图表] 内容类型分布图失败: {e}")

    # 图4: 内容类型互动排行
    if "content_type" in df_content.columns and "likes" in df_content.columns:
        try:
            results["engagement_by_content"] = plot_engagement_by_type(
                df_content, dimension="content_type")
        except Exception as e:
            print(f"[图表] 内容互动图失败: {e}")

    # 图5: 吸睛点互动排行
    if "appeal_type" in df_content.columns and "likes" in df_content.columns:
        try:
            results["engagement_by_appeal"] = plot_engagement_by_type(
                df_content, dimension="appeal_type")
        except Exception as e:
            print(f"[图表] 吸睛点互动图失败: {e}")

    # 图6: 吸睛点热力图
    if "content_type" in df_content.columns and "appeal_type" in df_content.columns:
        try:
            results["appeal_heatmap"] = plot_appeal_heatmap(df_content)
        except Exception as e:
            print(f"[图表] 热力图失败: {e}")

    # 图7: 博主热度排行
    if "blogger_name" in df_content.columns:
        try:
            results["blogger_heat"] = plot_blogger_heat_gain(df_content)
        except Exception as e:
            print(f"[图表] 博主热度图失败: {e}")

    print(f"\n[图表] 共生成 {len(results)} 张图表")
    return results
