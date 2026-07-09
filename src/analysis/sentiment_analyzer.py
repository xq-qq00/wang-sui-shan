"""
情感分析模块 — DeepSeek API + SnowNLP 双引擎
"""

import os
import json
import time
import hashlib
import pandas as pd
from pathlib import Path
from typing import Iterator

import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from config import (
    DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL,
    DEEPSEEK_MAX_TOKENS, DEEPSEEK_TEMPERATURE, DEEPSEEK_BATCH_SIZE,
    SNOWNLP_POSITIVE_THRESHOLD, SNOWNLP_NEGATIVE_THRESHOLD,
    DATA_PROCESSED,
)

# ---------------------------------------------------------------------------
# Engine A: DeepSeek API (primary)
# ---------------------------------------------------------------------------

DEEPSEEK_SYSTEM_PROMPT = """你是一个专业的旅游评论情感分析专家。请分析以下关于"万岁山武侠城"景区的评论。

对每条评论，判断情感倾向:
- positive: 表达想去、喜欢、推荐、点赞、好玩、期待、正面评价等
- negative: 表达不想去、失望、吐槽、避雷、差评、性价比低等
- neutral: 纯提问、客观描述、无明显情感倾向

同时提取最能代表这条评论情感的关键词（1-3个）。

请只输出JSON数组，不要有其他内容:
[{"id": 序号, "sentiment": "positive"|"negative"|"neutral", "confidence": 0.0-1.0, "keywords": ["关键词1", "关键词2"]}, ...]

判断示例:
"太好玩了下次还来" → {"sentiment": "positive", "confidence": 0.95, "keywords": ["好玩", "再来"]}
"人太多了不值得" → {"sentiment": "negative", "confidence": 0.9, "keywords": ["人多", "不值得"]}
"门票多少钱" → {"sentiment": "neutral", "confidence": 0.95, "keywords": ["门票", "价格"]}"""


def _build_comment_batches(df: pd.DataFrame, batch_size: int = DEEPSEEK_BATCH_SIZE) -> Iterator[list[dict]]:
    """将评论DataFrame分批，每批batch_size条"""
    for start in range(0, len(df), batch_size):
        batch = df.iloc[start:start + batch_size]
        yield [{"id": i, "text": row["content"]} for i, (_, row) in enumerate(batch.iterrows(), start=start)]


def _call_deepseek_batch(client, batch: list[dict], retries: int = 3) -> list[dict] | None:
    """调用 DeepSeek API 分析一批评论"""
    user_text = "\n".join(f"评论{item['id'] + 1}: {item['text']}" for item in batch)

    for attempt in range(retries):
        try:
            response = client.chat.completions.create(
                model=DEEPSEEK_MODEL,
                messages=[
                    {"role": "system", "content": DEEPSEEK_SYSTEM_PROMPT},
                    {"role": "user", "content": user_text},
                ],
                max_tokens=DEEPSEEK_MAX_TOKENS,
                temperature=DEEPSEEK_TEMPERATURE,
                response_format={"type": "json_object"},
            )
            content = response.choices[0].message.content
            # 解析 — 可能是直接数组，也可能是包含数组的对象
            data = json.loads(content)
            if isinstance(data, dict):
                # 尝试找到数组值
                for v in data.values():
                    if isinstance(v, list):
                        data = v
                        break
            if isinstance(data, list):
                return data
            print(f"  [警告] API返回格式异常: {content[:200]}")
            return None
        except Exception as e:
            print(f"  [重试 {attempt + 1}/{retries}] API调用失败: {e}")
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
    return None


def analyze_with_deepseek(df: pd.DataFrame, api_key: str = None) -> pd.DataFrame:
    """
    使用 DeepSeek API 分析评论情感。
    返回带 sentiment 列的 DataFrame。
    """
    if api_key is None:
        api_key = DEEPSEEK_API_KEY
    if not api_key or api_key == "your_deepseek_api_key_here":
        print("[DeepSeek] 未配置API Key，跳过。将使用SnowNLP作为后备。")
        return df

    from openai import OpenAI
    client = OpenAI(api_key=api_key, base_url=DEEPSEEK_BASE_URL)

    results = []
    batches = list(_build_comment_batches(df))
    print(f"[DeepSeek] 共 {len(df)} 条评论，分 {len(batches)} 批处理...")

    for bi, batch in enumerate(batches):
        print(f"  处理第 {bi + 1}/{len(batches)} 批 ({len(batch)} 条)...")
        batch_result = _call_deepseek_batch(client, batch)
        if batch_result:
            results.extend(batch_result)
        else:
            # 标记为未分析
            for item in batch:
                results.append({"id": item["id"], "sentiment": "unknown", "confidence": 0.0, "keywords": []})
        # 速率限制
        if bi < len(batches) - 1:
            time.sleep(1.5)

    # 合并结果
    df = df.copy()
    df["sentiment_score"] = [r.get("confidence", 0.0) for r in results]
    df["sentiment_label"] = [r.get("sentiment", "unknown") for r in results]
    df["keywords"] = [",".join(r.get("keywords", [])) for r in results]
    df["analysis_engine"] = "deepseek"

    print(f"[DeepSeek] 分析完成: {sum(df['sentiment_label'] == 'positive')}积极, "
          f"{sum(df['sentiment_label'] == 'negative')}消极, "
          f"{sum(df['sentiment_label'] == 'neutral')}中性")
    return df


# ---------------------------------------------------------------------------
# Engine B: SnowNLP (offline fallback)
# ---------------------------------------------------------------------------

def analyze_with_snownlp(df: pd.DataFrame) -> pd.DataFrame:
    """使用 SnowNLP 离线分析评论情感"""
    from snownlp import SnowNLP

    df = df.copy()

    def _snownlp_sentiment(text: str) -> tuple[float, str]:
        if pd.isna(text) or not str(text).strip():
            return 0.5, "neutral"
        try:
            s = SnowNLP(str(text))
            score = s.sentiments
        except Exception:
            return 0.5, "neutral"

        if score >= SNOWNLP_POSITIVE_THRESHOLD:
            return score, "positive"
        elif score <= SNOWNLP_NEGATIVE_THRESHOLD:
            return score, "negative"
        else:
            return score, "neutral"

    results = df["content"].apply(_snownlp_sentiment)
    df["sentiment_score"] = results.apply(lambda x: x[0])
    df["sentiment_label"] = results.apply(lambda x: x[1])
    df["keywords"] = ""
    df["analysis_engine"] = "snownlp"

    print(f"[SnowNLP] 分析完成: {sum(df['sentiment_label'] == 'positive')}积极, "
          f"{sum(df['sentiment_label'] == 'negative')}消极, "
          f"{sum(df['sentiment_label'] == 'neutral')}中性")
    return df


# ---------------------------------------------------------------------------
# Unified interface
# ---------------------------------------------------------------------------

def analyze_sentiment(df: pd.DataFrame, engine: str = "auto") -> pd.DataFrame:
    """
    统一情感分析入口。

    参数:
        df: 包含 'content' 列的评论DataFrame
        engine: "deepseek" | "snownlp" | "auto" (先尝试DeepSeek，失败则SnowNLP)

    返回:
        添加了 sentiment_label, sentiment_score, keywords, analysis_engine 列的DataFrame
    """
    if engine == "deepseek":
        return analyze_with_deepseek(df)
    elif engine == "snownlp":
        return analyze_with_snownlp(df)
    else:  # auto
        result = analyze_with_deepseek(df)
        # 如果 DeepSeek 没分析成功（api key未设置），回退到 SnowNLP
        if "analysis_engine" not in result.columns:
            print("[自动] DeepSeek不可用，切换到SnowNLP...")
            return analyze_with_snownlp(df)
        # 如果有大量 unknown，用 SnowNLP 补充
        unknown_count = sum(result["sentiment_label"] == "unknown")
        if unknown_count > len(df) * 0.3:
            print(f"[自动] {unknown_count}条未能分析，用SnowNLP补充...")
            snow_result = analyze_with_snownlp(df)
            # 只填补 unknown 行
            mask = result["sentiment_label"] == "unknown"
            result.loc[mask, "sentiment_label"] = snow_result.loc[mask, "sentiment_label"]
            result.loc[mask, "sentiment_score"] = snow_result.loc[mask, "sentiment_score"]
            result.loc[mask, "analysis_engine"] = "snownlp_fallback"
        return result


def save_results(df: pd.DataFrame, path: Path = None) -> Path:
    """保存情感分析结果"""
    if path is None:
        path = DATA_PROCESSED / "sentiment_results.csv"
    df.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"[保存] 情感分析结果已保存至: {path}")
    return path


def get_sentiment_stats(df: pd.DataFrame) -> dict:
    """获取情感分析统计摘要"""
    total = len(df)
    pos = sum(df["sentiment_label"] == "positive")
    neg = sum(df["sentiment_label"] == "negative")
    neu = sum(df["sentiment_label"] == "neutral")

    return {
        "total": total,
        "positive_count": pos,
        "negative_count": neg,
        "neutral_count": neu,
        "positive_pct": round(pos / total * 100, 1) if total > 0 else 0,
        "negative_pct": round(neg / total * 100, 1) if total > 0 else 0,
        "neutral_pct": round(neu / total * 100, 1) if total > 0 else 0,
    }
