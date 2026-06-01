"""
通知模块 - 通过 Telegram Bot 推送消息
"""
import requests
from loguru import logger

from .config import config


def get_telegram_config() -> tuple:
    """获取 Telegram 配置"""
    tg = config.get("telegram", {})
    bot_token = tg.get("bot_token", "")
    chat_id = tg.get("chat_id", "")
    return bot_token, chat_id


def send_telegram_message(text: str, parse_mode: str = "Markdown") -> bool:
    """
    发送 Telegram 消息
    :param text: 消息内容 (支持 Markdown 格式)
    :param parse_mode: 解析模式: Markdown / HTML / None
    :return: 是否发送成功
    """
    bot_token, chat_id = get_telegram_config()

    if not bot_token or not chat_id:
        logger.error("❌ Telegram 配置不完整！请检查 bot_token 和 chat_id")
        return False

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": True,
    }

    try:
        response = requests.post(url, json=payload, timeout=15)
        if response.status_code == 200:
            logger.info("✅ Telegram 消息发送成功")
            return True
        else:
            logger.error(f"❌ Telegram 发送失败: {response.status_code} {response.text}")
            return False
    except requests.exceptions.Timeout:
        logger.error("❌ Telegram 请求超时")
        return False
    except Exception as e:
        logger.error(f"❌ Telegram 发送异常: {e}")
        return False


def build_alert_message(data: dict, percentiles: dict, ai_result: dict | None) -> str:
    """
    构建推送消息
    :param data: 资产数据
    :param percentiles: 百分位数据
    :param ai_result: AI分析结果 (可选)
    """
    name = data.get("name", "未知")
    code = data.get("code", "")
    asset_type = "📈" if data.get("asset_type") == "stock" else "🏦"
    type_label = "个股" if data.get("asset_type") == "stock" else "ETF"

    price = data.get("price", "N/A")
    change = data.get("change_pct", 0)
    change_icon = "🔺" if change and change > 0 else "🔻" if change and change < 0 else "➖"

    lines = [
        f"{asset_type} *{name} ({code})* {type_label}",
        f"━━━━━━━━━━━━━━━━",
        f"{change_icon} 价格: *{price}*  涨跌: {change}%",
    ]

    if data.get("pe_ttm") is not None:
        lines.append(f"📊 PE: *{data['pe_ttm']}*")

    if data.get("pb") is not None:
        lines.append(f"📊 PB: *{data['pb']}*")

    pe_pctl = percentiles.get("pe_percentile")
    div_pctl = percentiles.get("dividend_yield_percentile")

    if pe_pctl is not None:
        lines.append(f"📉 PE历史分位: *{pe_pctl}%*")
    if div_pctl is not None:
        lines.append(f"💰 股息率历史分位: *{div_pctl}%*")

    if ai_result:
        lines.extend([
            "",
            f"🤖 *AI 分析*",
            f"评分: {'🟢' if ai_result.get('score', 5) >= 7 else '🟡' if ai_result.get('score', 5) >= 5 else '🔴'} {ai_result.get('score', '?')}/10",
            f"信号: *{_signal_emoji(ai_result.get('signal'))}*",
            f"分析: {ai_result.get('analysis', '')}",
        ])

    lines.extend([
        "",
        f"⏰ {data.get('date', '')}",
        f"━━━━━━━━━━━━━━━━",
    ])

    return "\n".join(lines)


def _signal_emoji(signal: str) -> str:
    """信号转图标"""
    emojis = {
        "buy": "🟢 买入关注",
        "watch": "🟡 持续观望",
        "none": "⚪ 无明显机会",
    }
    return emojis.get(signal, signal or "未知")


def notify_alert(data: dict, percentiles: dict, ai_result: dict | None = None) -> bool:
    """
    发送预警通知
    :return: 是否成功
    """
    message = build_alert_message(data, percentiles, ai_result)
    return send_telegram_message(message)


def send_daily_summary(results: list[dict]) -> bool:
    """
    发送每日汇总
    :param results: 所有资产的分析结果列表
    """
    now_date = results[0].get("date", "") if results else ""

    lines = [
        f"📋 *每日行情汇总*",
        f"📅 {now_date}",
        f"━━━━━━━━━━━━━━━━",
        "",
    ]

    for r in results:
        data = r.get("data", {})
        pctl = r.get("percentiles", {})
        ai = r.get("ai_result")

        name = data.get("name", "?")
        code = data.get("code", "")
        price = data.get("price", "?")
        change = data.get("change_pct", 0)
        icon = "🔺" if change and change > 0 else "🔻" if change and change < 0 else "➖"

        lines.append(f"*{name}* ({code})")
        lines.append(f"{icon} {price}元 ({change:+.2f}%)")

        pe_p = pctl.get("pe_percentile")
        if pe_p is not None:
            lines.append(f"  PE: {pe_p}%分位")
        div_p = pctl.get("dividend_yield_percentile")
        if div_p is not None:
            lines.append(f"  股息率: {div_p}%分位")

        if ai:
            score = ai.get("score", "?")
            signal = ai.get("signal", "?")
            lines.append(f"  AI评分: {score}/10  信号: {signal}")

        lines.append("")

    return send_telegram_message("\n".join(lines))


if __name__ == "__main__":
    # 测试消息发送
    test_data = {
        "code": "000001",
        "name": "平安银行",
        "asset_type": "stock",
        "date": "2026-05-23",
        "price": 11.52,
        "change_pct": -2.15,
        "pe_ttm": 5.8,
        "pb": 0.62,
    }
    test_percentiles = {
        "pe_percentile": 8.5,
        "dividend_yield_percentile": 82.3,
    }
    test_ai = {
        "score": 8,
        "signal": "buy",
        "analysis": "当前PE处于历史极低分位，股息率处于高位，具有较好的安全边际，建议关注。",
    }

    print(build_alert_message(test_data, test_percentiles, test_ai))
