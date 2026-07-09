"""
端到端分析管道 — 一键运行模块2+3+报告生成
运行: python run_analysis.py
"""

import os, sys
from pathlib import Path
import pandas as pd
import numpy as np

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PROJECT_ROOT = Path(__file__).parent
os.chdir(PROJECT_ROOT)
sys.path.insert(0, str(PROJECT_ROOT))

from config import DATA_PROCESSED

# ================================================
# Load data
# ================================================
print("=" * 60)
print("Step 1: Loading data...")
print("=" * 60)

comments_path = DATA_PROCESSED / "all_comments_master.csv"
content_path = DATA_PROCESSED / "all_content_master.csv"

if not comments_path.exists() or not content_path.exists():
    print("\n" + "!" * 60)
    print(" 错误: 未找到采集数据！")
    print("!" * 60)
    print("\n 请先运行数据采集步骤获取真实数据：")
    print("\n   方案一 (推荐): 运行 Jupyter Notebook")
    print("     - notebooks/02_scraping_douyin.ipynb   (抖音)")
    print("     - notebooks/03_scraping_xhs.ipynb       (小红书)")
    print("\n   方案二: 使用命令行脚本")
    print("     python -m src.scrapers.douyin_scraper")
    print("     python -m src.scrapers.xhs_scraper")
    print("\n 采集完成后再运行本分析管道。")
    print("=" * 60)
    sys.exit(1)

df_comments = pd.read_csv(comments_path, encoding="utf-8-sig")
df_content = pd.read_csv(content_path, encoding="utf-8-sig")

print(f"Comments: {len(df_comments)}, Content: {len(df_content)}")

# ================================================
# Step 2: Sentiment Analysis (SnowNLP)
# ================================================
print("\n" + "=" * 60)
print("Step 2: Sentiment Analysis (SnowNLP)...")
print("=" * 60)

from src.analysis.sentiment_analyzer import analyze_sentiment, get_sentiment_stats, save_results

df_labeled = analyze_sentiment(df_comments, engine="snownlp")
stats = get_sentiment_stats(df_labeled)
print(f"\nSentiment Results:")
print(f"  Positive (want to go): {stats['positive_count']} ({stats['positive_pct']}%)")
print(f"  Negative (don't want): {stats['negative_count']} ({stats['negative_pct']}%)")
print(f"  Neutral: {stats['neutral_count']} ({stats['neutral_pct']}%)")

save_results(df_labeled)

# ================================================
# Step 3: Word Cloud / Freq Analysis
# ================================================
print("\n" + "=" * 60)
print("Step 3: Word Frequency Analysis...")
print("=" * 60)

from src.analysis.wordcloud_gen import generate_all_word_artifacts, tokenize_comments

wordcloud_results = generate_all_word_artifacts(df_labeled)

# Print top keywords
for label_filter, label_name in [("positive", "Positive"), ("negative", "Negative"), (None, "All")]:
    counter = tokenize_comments(df_labeled, sentiment_filter=label_filter)
    if counter:
        top = counter.most_common(10)
        print(f"\n{label_name} keywords TOP10:")
        for w, f in top:
            print(f"  {w}: {f}")

# ================================================
# Step 4: Content Classification
# ================================================
print("\n" + "=" * 60)
print("Step 4: Content Classification...")
print("=" * 60)

if "content_type" not in df_content.columns:
    from src.analysis.content_classifier import classify_content_df
    df_content = classify_content_df(df_content, text_col="title")

# ================================================
# Step 5: Engagement Analysis
# ================================================
print("\n" + "=" * 60)
print("Step 5: Engagement Analysis...")
print("=" * 60)

from src.analysis.engagement_analyzer import (
    compute_engagement_score, analyze_by_content_type,
    analyze_by_appeal_type, generate_engagement_insights, find_top_content
)

df_content = compute_engagement_score(df_content)
ct_stats = analyze_by_content_type(df_content)
at_stats = analyze_by_appeal_type(df_content)
insights = generate_engagement_insights(df_content)

top10 = find_top_content(df_content, n=10, by="likes")

# Blogger heat analysis
if "blogger_name" in df_content.columns and "blogger_followers" in df_content.columns:
    blogger = df_content.groupby("blogger_name").agg(
        video_count=("content_id", "count"),
        followers=("blogger_followers", "first"),
        avg_likes=("likes", "mean"),
        total_likes=("likes", "sum"),
    ).sort_values("avg_likes", ascending=False)
    blogger["heat_ratio"] = (blogger["avg_likes"] / blogger["followers"] * 100).round(2)
    print(f"\nBlogger Heat TOP10:")
    for name, row in blogger.head(10).iterrows():
        print(f"  {name}: avg_likes={row['avg_likes']:,.0f}, heat_ratio={row['heat_ratio']}%")

# ================================================
# Step 6: Charts
# ================================================
print("\n" + "=" * 60)
print("Step 6: Generating Charts...")
print("=" * 60)

from src.visualization.charts import generate_all_charts

chart_paths = generate_all_charts(df_labeled, df_content, stats)
print(f"\nCharts generated: {len(chart_paths)}")

# ================================================
# Step 7: Final Report
# ================================================
print("\n" + "=" * 60)
print("Step 7: Building Final Excel Report...")
print("=" * 60)

from src.visualization.report_builder import build_report

report_path = build_report(df_content, df_labeled, stats, insights, chart_paths)

# ================================================
# Summary
# ================================================
print("\n" + "=" * 60)
print("ANALYSIS COMPLETE!")
print("=" * 60)
print(f"\nOutput files:")
print(f"  Report: {report_path}")
print(f"  Charts: outputs/charts/")
print(f"  Wordclouds: outputs/wordclouds/")
print(f"  Sentiment data: data/processed/sentiment_results.csv")
print(f"\nKey Findings:")
print(f"  1. Sentiment: {stats['positive_pct']}% positive (want to go)")
print(f"  2. Top content type: {insights['top_content_type']}")
print(f"  3. Top appeal: {insights['top_appeal_type']}")
print(f"\n" + insights.get('insights_text', ''))
