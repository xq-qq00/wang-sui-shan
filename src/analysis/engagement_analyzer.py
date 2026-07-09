"""
互动分析模块 — 按内容类型、吸睛点、平台维度统计互动数据
"""

import sys
from pathlib import Path

import pandas as pd
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from config import ENGAGEMENT_WEIGHTS


def normalize_series(series: pd.Series) -> pd.Series:
    """Min-Max 归一化到 [0, 1]"""
    min_val, max_val = series.min(), series.max()
    if max_val == min_val:
        return pd.Series([0.5] * len(series), index=series.index)
    return (series - min_val) / (max_val - min_val)


def compute_engagement_score(df: pd.DataFrame) -> pd.DataFrame:
    """
    计算每条内容的综合互动分。

    engagement_score = w_likes * likes_norm + w_comments * comments_norm + w_shares * shares_norm

    返回带 engagement_score 列的 DataFrame
    """
    df = df.copy()

    # 填充缺失值
    for col in ["likes", "comments_count", "shares"]:
        if col in df.columns:
            df[col] = df[col].fillna(0).astype(float)

    df["likes_norm"] = normalize_series(df.get("likes", pd.Series([0] * len(df))))
    df["comments_norm"] = normalize_series(df.get("comments_count", pd.Series([0] * len(df))))
    df["shares_norm"] = normalize_series(df.get("shares", pd.Series([0] * len(df))))

    df["engagement_score"] = (
        ENGAGEMENT_WEIGHTS["likes"] * df["likes_norm"] +
        ENGAGEMENT_WEIGHTS["comments"] * df["comments_norm"] +
        ENGAGEMENT_WEIGHTS["shares"] * df["shares_norm"]
    )

    return df


def analyze_by_dimension(df: pd.DataFrame, dimension: str) -> pd.DataFrame:
    """
    按某个维度（content_type / appeal_type / platform）分析互动表现。

    返回统计表：每组的 count, avg_likes, avg_comments, avg_shares, avg_engagement_score
    """
    if dimension not in df.columns:
        raise ValueError(f"DataFrame 中没有 '{dimension}' 列")

    if "engagement_score" not in df.columns:
        df = compute_engagement_score(df)

    metrics = {
        "count": ("content_id", "count"),
    }
    if "likes" in df.columns:
        metrics["avg_likes"] = ("likes", "mean")
        metrics["median_likes"] = ("likes", "median")
        metrics["sum_likes"] = ("likes", "sum")
    if "comments_count" in df.columns:
        metrics["avg_comments"] = ("comments_count", "mean")
        metrics["sum_comments"] = ("comments_count", "sum")
    if "shares" in df.columns:
        metrics["avg_shares"] = ("shares", "mean")
        metrics["sum_shares"] = ("shares", "sum")
    metrics["avg_engagement"] = ("engagement_score", "mean")

    stats = df.groupby(dimension).agg(**metrics).reset_index()
    stats = stats.sort_values("avg_engagement", ascending=False)

    # 格式化数字
    for col in stats.columns:
        if col.startswith("avg_") or col.startswith("sum_"):
            stats[col] = stats[col].apply(lambda x: f"{x:,.1f}" if pd.notna(x) else "0")

    return stats


def analyze_by_content_type(df: pd.DataFrame) -> pd.DataFrame:
    """按内容类型分析互动"""
    print("\n[互动分析] 按内容类型:")
    stats = analyze_by_dimension(df, "content_type")
    for _, row in stats.iterrows():
        print(f"  {row['content_type']}: 平均互动分={row['avg_engagement']}, "
              f"平均点赞={row.get('avg_likes', 'N/A')}, 条数={row['count']}")
    return stats


def analyze_by_appeal_type(df: pd.DataFrame) -> pd.DataFrame:
    """按吸睛点分析互动"""
    print("\n[互动分析] 按吸睛点:")
    stats = analyze_by_dimension(df, "appeal_type")
    for _, row in stats.iterrows():
        print(f"  {row['appeal_type']}: 平均互动分={row['avg_engagement']}, "
              f"平均点赞={row.get('avg_likes', 'N/A')}, 条数={row['count']}")
    return stats


def analyze_by_platform(df: pd.DataFrame) -> pd.DataFrame:
    """按平台分析互动"""
    print("\n[互动分析] 按平台:")
    stats = analyze_by_dimension(df, "platform")
    for _, row in stats.iterrows():
        print(f"  {row['platform']}: 平均互动分={row['avg_engagement']}, "
              f"平均点赞={row.get('avg_likes', 'N/A')}, 条数={row['count']}")
    return stats


def find_top_content(df: pd.DataFrame, n: int = 10, by: str = "likes") -> pd.DataFrame:
    """
    找出互动量最高的前N条内容。

    返回排序后的DataFrame子集。
    """
    if by not in df.columns:
        raise ValueError(f"没有 '{by}' 列")

    top = df.nlargest(n, by)[
        ["title", "blogger_name", "platform", "content_type", "appeal_type",
         "likes", "comments_count", "shares", "engagement_score"]
    ].copy()

    print(f"\n[热门内容] TOP {n} (按 {by}):")
    for i, (_, row) in enumerate(top.iterrows(), 1):
        print(f"  {i}. [{row['content_type']}][{row['appeal_type']}] "
              f"{str(row['title'])[:50]}... - 点赞:{row['likes']:,}")

    return top


def get_correlation_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """计算互动指标之间的相关性矩阵"""
    numeric_cols = ["likes", "comments_count", "shares", "engagement_score"]
    available = [c for c in numeric_cols if c in df.columns]
    if len(available) < 2:
        return pd.DataFrame()

    corr = df[available].corr()
    print(f"\n[相关性分析] 互动指标相关性:")
    print(corr.to_string())
    return corr


def generate_engagement_insights(df: pd.DataFrame) -> dict:
    """
    生成互动分析洞察摘要。

    返回 dict: {
        "top_content_type": str,
        "top_appeal_type": str,
        "top_content_avg_likes": float,
        "content_type_ranking": list,
        "appeal_type_ranking": list,
        "platform_comparison": dict,
        "insights_text": str,  # 中文洞察
    }
    """
    if "engagement_score" not in df.columns:
        df = compute_engagement_score(df)

    ct_stats = analyze_by_dimension(df, "content_type")
    at_stats = analyze_by_dimension(df, "appeal_type")

    # 提取排名
    ct_ranking = [(row["content_type"], row["avg_engagement"])
                  for _, row in ct_stats.iterrows()]
    at_ranking = [(row["appeal_type"], row["avg_engagement"])
                  for _, row in at_stats.iterrows()]

    top_ct = ct_ranking[0][0] if ct_ranking else "未知"
    top_at = at_ranking[0][0] if at_ranking else "未知"

    # 生成中文洞察
    total_content = len(df)
    insights_lines = [
        f"在分析的 {total_content} 条视频/笔记中：",
        f"",
        f"1. 内容类型分析：",
    ]
    for ct, eng in ct_ranking:
        insights_lines.append(f"   - {ct}: 平均互动分 {eng}")

    insights_lines.append(f"")
    insights_lines.append(f"2. 吸睛点分析：")
    for at, eng in at_ranking:
        insights_lines.append(f"   - {at}: 平均互动分 {eng}")

    insights_lines.append(f"")
    insights_lines.append(f"3. 结论：")
    insights_lines.append(f"   - 最能吸引互动的内容类型是'{top_ct}'")
    insights_lines.append(f"   - 最能打动用户的吸睛点是'{top_at}'")

    if "platform" in df.columns:
        pf_stats = analyze_by_dimension(df, "platform")
        for _, row in pf_stats.iterrows():
            insights_lines.append(f"   - {row['platform']}平台: 平均互动分 {row['avg_engagement']}")

    return {
        "top_content_type": top_ct,
        "top_appeal_type": top_at,
        "content_type_ranking": ct_ranking,
        "appeal_type_ranking": at_ranking,
        "insights_text": "\n".join(insights_lines),
    }
