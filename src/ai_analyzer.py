"""
AI 分析模块 - 调用大模型分析股票/ETF估值
"""
import json
from openai import OpenAI
from loguru import logger

from .config import config


def get_ai_client():
    """获取 AI 客户端"""
    ai_config = config.get("ai", {})
    provider = ai_config.get("provider", "deepseek")
    api_key = ai_config.get("api_key", "")

    if not api_key:
        logger.error("❌ AI API Key 未配置！")
        return None

    base_urls = {
        "deepseek": "https://api.deepseek.com",
        "openai": "https://api.openai.com/v1",
    }

    base_url = base_urls.get(provider, base_urls["deepseek"])

    return OpenAI(api_key=api_key, base_url=base_url)


def build_analysis_prompt(data: dict, percentiles: dict) -> str:
    """
    构建 AI 分析提示词
    :param data: 资产数据 (来自 data_fetcher)
    :param percentiles: 百分位数据
    """
    asset_type_label = "股票" if data.get("asset_type") == "stock" else "ETF"

    # 基础信息
    lines = [
        f"你是一位专业且保守的价值投资分析师。请分析以下{asset_type_label}的估值情况。",
        "",
        f"📋 {asset_type_label}名称: {data.get('name', '未知')}",
        f"📋 代码: {data.get('code', '未知')}",
        f"📋 日期: {data.get('date', '未知')}",
        "",
        "📊 当前行情数据:",
        f"  - 当前价格: {data.get('price', 'N/A')}",
        f"  - 涨跌幅: {data.get('change_pct', 'N/A')}%",
        f"  - 今开: {data.get('open_price', 'N/A')}",
        f"  - 最高: {data.get('high_price', 'N/A')}",
        f"  - 最低: {data.get('low_price', 'N/A')}",
        f"  - 昨收: {data.get('pre_close', 'N/A')}",
        f"  - 换手率: {data.get('turnover_rate', 'N/A')}%",
    ]

    # 只有个股才有 PE/PB
    if data.get("asset_type") == "stock":
        lines.extend([
            f"  - 市盈率(PE-TTM): {data.get('pe_ttm', 'N/A')}",
            f"  - 市净率(PB): {data.get('pb', 'N/A')}",
        ])

    # 百分位数据
    lines.extend([
        "",
        "📈 历史百分位分析 (近5年):",
    ])

    pe_percentile = percentiles.get("pe_percentile")
    pb_percentile = percentiles.get("pb_percentile")
    div_percentile = percentiles.get("dividend_yield_percentile")

    if data.get("asset_type") == "stock":
        pe_desc = _describe_percentile(pe_percentile, "pe")
        pb_desc = _describe_percentile(pb_percentile, "pb")
        div_desc = _describe_percentile(div_percentile, "dividend")

        lines.append(f"  - PE处于历史 {pe_percentile}% 分位 → {pe_desc}" if pe_percentile is not None else "  - PE数据不足")
        lines.append(f"  - PB处于历史 {pb_percentile}% 分位 → {pb_desc}" if pb_percentile is not None else "  - PB数据不足")
        lines.append(f"  - 股息率处于历史 {div_percentile}% 分位 → {div_desc}" if div_percentile is not None else "  - 股息率数据不足")
    else:
        div_desc = _describe_percentile(div_percentile, "dividend")
        lines.append(f"  - 股息率处于历史 {div_percentile}% 分位 → {div_desc}" if div_percentile is not None else "  - 股息率数据不足")
        lines.append("  - (ETF不适用PE/PB分析)")

    # 分析要求
    lines.extend([
        "",
        "请基于以上数据提供分析，严格按照以下 JSON 格式返回结果，不要包含其他内容：",
        "",
        """{
    "analysis": "用中文给出2-3句分析总结，包括当前估值水平判断和操作建议",
    "score": <1-10的整数，1分=极高风险/极度高估，10分=极低风险/极度低估>,
    "signal": "buy" | "watch" | "none",
    "reason": "简述评分和信号的核心理由"
}""",
        "",
        "评分标准:",
        "  - 8-10分: 显著低估，值得关注买入机会",
        "  - 5-7分: 估值合理，观望",
        "  - 1-4分: 高估或高风险",
        "signal 说明:",
        "  - buy: 出现明显低估买入机会",
        "  - watch: 值得关注但尚未到买入时机",
        "  - none: 无明显机会",
    ])

    return "\n".join(lines)


def _describe_percentile(percentile: float | None, metric_type: str) -> str:
    """描述百分位的含义"""
    if percentile is None:
        return "数据不足"

    if metric_type in ("pe", "pb"):
        # PE/PB: 百分位越低越好 (低估)
        if percentile <= 10:
            return "⚠️ 极低！历史底部区域，显著低估"
        elif percentile <= 20:
            return "✅ 较低，处于历史低估区间"
        elif percentile <= 40:
            return "📊 偏低，估值合理偏低"
        elif percentile <= 60:
            return "📊 中等，估值处于历史中枢"
        elif percentile <= 80:
            return "⚠️ 偏高，估值合理偏高"
        else:
            return "🔴 很高！处于历史高位"
    else:
        # 股息率: 百分位越高越好 (高股息)
        if percentile >= 90:
            return "💰💰 极高！历史高位，高股息机会"
        elif percentile >= 80:
            return "💰 较高，股息率具有吸引力"
        elif percentile >= 60:
            return "📊 中等偏高，股息率尚可"
        elif percentile >= 40:
            return "📊 中等，股息率一般"
        elif percentile >= 20:
            return "⚠️ 偏低，股息率不具有吸引力"
        else:
            return "🔴 很低！股息率处于历史低位"


def analyze_asset(data: dict, percentiles: dict) -> dict | None:
    """
    调用 AI 分析单个资产
    :return: {"analysis": str, "score": int, "signal": str, "reason": str} 或 None
    """
    ai_config = config.get("ai", {})
    if not ai_config.get("enable_ai", True):
        logger.info("🤖 AI分析已禁用，跳过")
        return None

    client = get_ai_client()
    if not client:
        return None

    prompt = build_analysis_prompt(data, percentiles)
    model = ai_config.get("model", "deepseek-chat")

    try:
        logger.info(f"🤖 正在调用 AI 分析 [{data.get('code')}] ...")
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": "你是一位专业、保守的价值投资分析师，擅长通过历史估值百分位判断投资机会。请严格按照要求的JSON格式返回结果。",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,  # 低温度确保结果一致性
            max_tokens=500,
        )

        content = response.choices[0].message.content.strip()

        # 解析 JSON (兼容可能带 ```json 包裹的情况)
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0].strip()
        elif "```" in content:
            content = content.split("```")[1].split("```")[0].strip()

        result = json.loads(content)

        logger.info(f"✅ AI分析完成 [{data.get('code')}]: 评分={result.get('score')}, "
                     f"信号={result.get('signal')}")
        return result

    except json.JSONDecodeError as e:
        logger.error(f"❌ AI返回JSON解析失败: {e}")
        logger.debug(f"AI原始返回: {content}")
        return None
    except Exception as e:
        logger.error(f"❌ AI调用失败: {e}")
        return None


if __name__ == "__main__":
    # 测试
    test_data = {
        "code": "000001",
        "name": "平安银行",
        "asset_type": "stock",
        "price": 10.50,
        "change_pct": -1.5,
        "pe_ttm": 5.2,
        "pb": 0.6,
    }
    test_percentiles = {
        "pe_percentile": 8.5,
        "pb_percentile": 5.2,
        "dividend_yield_percentile": 85.0,
    }

    result = analyze_asset(test_data, test_percentiles)
    if result:
        print(json.dumps(result, ensure_ascii=False, indent=2))
