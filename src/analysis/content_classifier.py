"""
内容分类模块 — 规则匹配 + DeepSeek 辅助分类
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from config import CONTENT_TYPE_KEYWORDS, APPEAL_TYPE_KEYWORDS


def _keyword_match(text: str, keyword_dict: dict[str, list[str]]) -> dict[str, int]:
    """
    对一段文本进行多类别关键词匹配。

    返回: {类别: 命中次数}
    """
    if pd.isna(text) or not str(text).strip():
        return {}

    text_lower = str(text).lower()
    scores = {}
    for category, keywords in keyword_dict.items():
        if category == "其他":
            continue  # "其他"作为兜底，不参与关键词匹配
        count = sum(1 for kw in keywords if kw in text_lower)
        if count > 0:
            scores[category] = count
    return scores


def classify_content_type(text: str, title: str = "") -> str:
    """
    根据标题和描述分类内容类型。

    返回: "NPC表演" | "游客Vlog" | "官方宣传" | "素人随手拍" | "其他"
    """
    combined = f"{title} {text}"
    scores = _keyword_match(combined, CONTENT_TYPE_KEYWORDS)

    if not scores:
        return "其他"

    # 返回命中最多的类别
    return max(scores, key=scores.get)


def classify_appeal_type(text: str, title: str = "") -> str:
    """
    根据标题和描述分类吸睛点。

    返回: "搞笑" | "风景美" | "性价比高" | "猎奇" | "情感共鸣" | "其他"
    """
    combined = f"{title} {text}"
    scores = _keyword_match(combined, APPEAL_TYPE_KEYWORDS)

    if not scores:
        return "其他"

    return max(scores, key=scores.get)


def classify_content_df(df: pd.DataFrame,
                        text_col: str = "title",
                        desc_col: str = None) -> pd.DataFrame:
    """
    对视频/笔记DataFrame进行内容类型和吸睛点分类。

    参数:
        df: 包含标题和描述的DataFrame
        text_col: 标题列名
        desc_col: 描述/摘要列名（可选）

    返回:
        添加了 content_type, appeal_type 列的DataFrame
    """
    df = df.copy()

    for idx, row in df.iterrows():
        title = str(row.get(text_col, ""))
        desc = str(row.get(desc_col, "")) if desc_col else ""
        combined = f"{title} {desc}"
        df.at[idx, "content_type"] = classify_content_type(title, desc)
        df.at[idx, "appeal_type"] = classify_appeal_type(title, desc)

    # 统计分布
    print("[内容分类] 类型分布:")
    for ct, count in df["content_type"].value_counts().items():
        print(f"  {ct}: {count} 条 ({count / len(df) * 100:.1f}%)")

    print("[内容分类] 吸睛点分布:")
    for at, count in df["appeal_type"].value_counts().items():
        print(f"  {at}: {count} 条 ({count / len(df) * 100:.1f}%)")

    return df


def classify_content_with_deepseek(df: pd.DataFrame,
                                   api_key: str = None) -> pd.DataFrame:
    """
    使用 DeepSeek API 对模糊案例进行辅助分类。

    用于规则分类结果不确定（得分接近）或无匹配的情况。
    """
    if api_key is None:
        from config import DEEPSEEK_API_KEY
        api_key = DEEPSEEK_API_KEY

    if not api_key or api_key == "your_deepseek_api_key_here":
        print("[DeepSeek分类] API Key未配置，跳过")
        return df

    from openai import OpenAI
    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")

    # 只对"其他"类或规则分类置信度低的进行API分类
    ambiguous_mask = (df["content_type"] == "其他") | (df["appeal_type"] == "其他")

    for idx in df[ambiguous_mask].index:
        row = df.loc[idx]
        title = str(row.get("title", ""))
        content_types = "、".join([k for k in CONTENT_TYPE_KEYWORDS.keys() if k != "其他"])
        appeal_types = "、".join([k for k in APPEAL_TYPE_KEYWORDS.keys() if k != "其他"])

        prompt = f"""请判断以下视频/笔记标题属于什么类型：

标题："{title}"

请选择：
- 内容类型（选一个）：{content_types}
- 吸睛点（选一个）：{appeal_types}

请只输出JSON: {{"content_type": "...", "appeal_type": "..."}}"""

        try:
            response = client.chat.completions.create(
                model="deepseek-chat",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=200,
                temperature=0.0,
                response_format={"type": "json_object"},
            )
            result = __import__("json").loads(response.choices[0].message.content)
            if "content_type" in result:
                df.at[idx, "content_type"] = result["content_type"]
            if "appeal_type" in result:
                df.at[idx, "appeal_type"] = result["appeal_type"]
        except Exception as e:
            print(f"  [DeepSeek分类] {title[:30]}... 失败: {e}")

    return df
