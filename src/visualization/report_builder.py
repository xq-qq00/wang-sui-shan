"""
最终报告构建器 — 生成包含8个Sheet的Excel分析报告
"""

import sys
from pathlib import Path
from datetime import datetime

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from config import REPORT_DIR, WORDCLOUD_DIR, CHART_DIR

# ── Excel列宽辅助 ──────────────────────────────────────────

def _auto_col_width(worksheet, df, start_row=0):
    """自动调整列宽"""
    for i, col_name in enumerate(df.columns):
        max_len = max(
            df[col_name].astype(str).str.len().max(),
            len(str(col_name)) * 2  # 中文字符占双倍宽度
        )
        max_len = min(max_len, 60)  # 不超过60字符
        worksheet.set_column(i, i, max_len + 2)


def _write_df_sheet(writer, df, sheet_name: str, with_header_style: bool = True):
    """将DataFrame写入Sheet并格式化"""
    df.to_excel(writer, sheet_name=sheet_name, index=False, startrow=0)

    workbook = writer.book
    worksheet = writer.sheets[sheet_name]
    _auto_col_width(worksheet, df)

    if with_header_style:
        header_fmt = workbook.add_format({
            "bold": True,
            "bg_color": "#2c3e50",
            "font_color": "#ffffff",
            "border": 1,
            "text_wrap": True,
        })
        for col_num, col_name in enumerate(df.columns):
            worksheet.write(0, col_num, col_name, header_fmt)


# ── 主构建函数 ─────────────────────────────────────────────

def build_report(df_content: pd.DataFrame,
                 df_comments: pd.DataFrame,
                 sentiment_stats: dict,
                 engagement_insights: dict,
                 chart_paths: dict = None,
                 output_name: str = None) -> Path:
    """
    生成最终 Excel 分析报告。

    参数:
        df_content:   视频/笔记主数据（含 content_type, appeal_type）
        df_comments:  评论数据（含 sentiment_label）
        sentiment_stats: 情感统计字典
        engagement_insights: 互动分析洞察字典
        chart_paths:  图表路径字典，可选
        output_name:  输出文件名

    返回:
        报告文件路径
    """
    if output_name is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        output_name = f"万岁山武侠城_分析报告_{timestamp}.xlsx"

    output_path = REPORT_DIR / output_name

    writer = pd.ExcelWriter(output_path, engine="xlsxwriter")
    workbook = writer.book

    # ── 通用格式 ──
    title_fmt = workbook.add_format({
        "bold": True, "font_size": 16, "bg_color": "#1a1a2e",
        "font_color": "#e94560", "align": "center", "valign": "vcenter",
    })
    subtitle_fmt = workbook.add_format({
        "bold": True, "font_size": 12, "bg_color": "#16213e",
        "font_color": "#ffffff", "align": "left",
    })
    body_fmt = workbook.add_format({"font_size": 11, "text_wrap": True})
    percent_fmt = workbook.add_format({"num_format": "0.0%", "font_size": 11})
    number_fmt = workbook.add_format({"num_format": "#,##0", "font_size": 11})
    header_fmt = workbook.add_format({
        "bold": True, "bg_color": "#2c3e50", "font_color": "#ffffff",
        "border": 1, "text_wrap": True, "font_size": 11,
    })

    # ============================================================
    # Sheet 1: 总览
    # ============================================================
    overview_data = {
        "指标": [
            "分析时间",
            "总视频/笔记数",
            "总评论数",
            "正面评论占比",
            "负面评论占比",
            "中立评论占比",
            "最受欢迎内容类型",
            "最强吸睛点",
            "平台数",
            "数据来源",
        ],
        "数值": [
            datetime.now().strftime("%Y-%m-%d %H:%M"),
            len(df_content),
            len(df_comments),
            f"{sentiment_stats['positive_pct']}%",
            f"{sentiment_stats['negative_pct']}%",
            f"{sentiment_stats['neutral_pct']}%",
            engagement_insights.get("top_content_type", "—"),
            engagement_insights.get("top_appeal_type", "—"),
            df_content["platform"].nunique() if "platform" in df_content.columns else 2,
            "抖音 + 小红书 公开数据",
        ],
    }
    df_overview = pd.DataFrame(overview_data)
    _write_df_sheet(writer, df_overview, "总览")

    # 在Sheet 1后追加洞察文本
    ws = writer.sheets["总览"]
    insights_text = engagement_insights.get("insights_text", "")
    if insights_text:
        row_offset = len(df_overview) + 3
        ws.write(row_offset, 0, "─" * 50)
        for i, line in enumerate(insights_text.split("\n")):
            ws.write(row_offset + 1 + i, 0, line)

    # ============================================================
    # Sheet 2: 视频/笔记数据
    # ============================================================
    _write_df_sheet(writer, df_content, "视频笔记数据")

    # ============================================================
    # Sheet 3: 评论数据
    # ============================================================
    _write_df_sheet(writer, df_comments, "评论数据")

    # ============================================================
    # Sheet 4: 情感分析
    # ============================================================
    sent_data = {
        "情感倾向": ["正面（想去）", "负面（不想去）", "中立"],
        "数量": [
            sentiment_stats["positive_count"],
            sentiment_stats["negative_count"],
            sentiment_stats["neutral_count"],
        ],
        "占比": [
            sentiment_stats["positive_pct"] / 100,
            sentiment_stats["negative_pct"] / 100,
            sentiment_stats["neutral_pct"] / 100,
        ],
    }
    df_sent = pd.DataFrame(sent_data)
    _write_df_sheet(writer, df_sent, "情感分析")

    # 格式化百分比列
    sent_ws = writer.sheets["情感分析"]
    sent_ws.set_column("C:C", 12, percent_fmt)

    # 添加饼图
    chart_sent = workbook.add_chart({"type": "pie"})
    chart_sent.add_series({
        "name": "情感分布",
        "categories": ["情感分析", 1, 0, 3, 0],  # row1 to row4, col0
        "values": ["情感分析", 1, 1, 3, 1],
        "data_labels": {"percentage": True, "category": True, "separator": "\n"},
    })
    chart_sent.set_title({"name": "评论情感分布"})
    chart_sent.set_size({"width": 500, "height": 400})
    sent_ws.insert_chart("E2", chart_sent)

    # ============================================================
    # Sheet 5: 内容类型分析
    # ============================================================
    if "content_type" in df_content.columns:
        ct_stats = df_content.groupby("content_type").agg(
            数量=("content_id", "count"),
            平均点赞=("likes", "mean"),
            总点赞=("likes", "sum"),
            平均评论=("comments_count", "mean"),
            平均分享=("shares", "mean"),
        ).reset_index()
        ct_stats["平均点赞"] = ct_stats["平均点赞"].apply(lambda x: f"{x:,.0f}")
        ct_stats["总点赞"] = ct_stats["总点赞"].apply(lambda x: f"{x:,.0f}")
        ct_stats["平均评论"] = ct_stats["平均评论"].apply(lambda x: f"{x:,.0f}")
        ct_stats["平均分享"] = ct_stats["平均分享"].apply(lambda x: f"{x:,.0f}")
        ct_stats = ct_stats.sort_values("数量", ascending=False)
        _write_df_sheet(writer, ct_stats, "内容类型分析")

    # ============================================================
    # Sheet 6: 吸引点分析
    # ============================================================
    if "appeal_type" in df_content.columns:
        at_stats = df_content.groupby("appeal_type").agg(
            数量=("content_id", "count"),
            平均点赞=("likes", "mean"),
            总点赞=("likes", "sum"),
            平均评论=("comments_count", "mean"),
            平均分享=("shares", "mean"),
        ).reset_index()
        at_stats["平均点赞"] = at_stats["平均点赞"].apply(lambda x: f"{x:,.0f}")
        at_stats["总点赞"] = at_stats["总点赞"].apply(lambda x: f"{x:,.0f}")
        at_stats["平均评论"] = at_stats["平均评论"].apply(lambda x: f"{x:,.0f}")
        at_stats["平均分享"] = at_stats["平均分享"].apply(lambda x: f"{x:,.0f}")
        at_stats = at_stats.sort_values("数量", ascending=False)
        _write_df_sheet(writer, at_stats, "吸引点分析")

    # ============================================================
    # Sheet 7: 高频词分析
    # ============================================================
    freq_csv = WORDCLOUD_DIR / "word_frequency.csv"
    if freq_csv.exists():
        df_freq = pd.read_csv(freq_csv, encoding="utf-8-sig")
        _write_df_sheet(writer, df_freq, "高频词分析")

        # 添加柱状图
        top20 = df_freq.head(20).copy()
        top20 = top20.iloc[::-1]  # 反转以便水平柱状图

        freq_chart = workbook.add_chart({"type": "bar"})
        freq_chart.add_series({
            "name": "词频",
            "categories": ["高频词分析", 1, 0, min(len(df_freq) + 1, 21), 0],
            "values": ["高频词分析", 1, 1, min(len(df_freq) + 1, 21), 1],
        })
        freq_chart.set_title({"name": "高频词 TOP20"})
        freq_chart.set_size({"width": 700, "height": 500})
        ws_freq = writer.sheets["高频词分析"]
        ws_freq.insert_chart(f"E2", freq_chart)
    else:
        pd.DataFrame({"提示": ["请先运行情感分析和词云分析以生成高频词数据"]}).to_excel(
            writer, sheet_name="高频词分析", index=False)

    # ============================================================
    # Sheet 8: 图表数据
    # ============================================================
    chart_info = pd.DataFrame({
        "图表文件": list(chart_paths.keys()) if chart_paths else [],
        "路径": [str(p) for p in chart_paths.values()] if chart_paths else [],
    })
    _write_df_sheet(writer, chart_info, "图表数据")

    # ── 保存 ──
    writer.close()
    print(f"\n{'='*60}")
    print(f"[OK] Report generated: {output_path}")
    print(f"   Sheets: 8 (Overview, Content, Comments, Sentiment, Type Analysis, Appeal Analysis, Keywords, Charts)")
    print(f"{'='*60}")

    return output_path
