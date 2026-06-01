"""
股票/ETF 监控系统 - 主入口
"""
import sys
import json
from pathlib import Path
from datetime import datetime

# 将项目根目录加入 sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from loguru import logger

from src.config import config, load_watchlist, ensure_dirs, PROJECT_ROOT
from src.database import (
    init_database, add_asset, get_all_active_assets,
    deactivate_other_assets,
    save_snapshot, get_historical_data, save_percentile,
    get_latest_percentile, save_analysis_result,
    check_notification_cooldown, log_notification,
)
from src.data_fetcher import (
    fetch_all_assets_data, is_trading_time,
    calculate_all_percentiles, fetch_stock_history, fetch_etf_history,
)
from src.data_fetcher import compute_dividend_yield
# 暂时注释 AI 与通知相关导入，便于本地调试
# from src.ai_analyzer import analyze_asset
# from src.notifier import notify_alert, send_daily_summary
from src.scheduler import run_scheduler


def setup_logging():
    """配置日志"""
    log_dir = PROJECT_ROOT / "logs"
    log_dir.mkdir(exist_ok=True)

    # 移除默认 handler
    logger.remove()

    # 控制台输出
    logger.add(sys.stdout, level="INFO", format="<green>{time:HH:mm:ss}</green> | <level>{level:7}</level> | {message}")

    # 文件输出 (保留7天)
    logger.add(
        log_dir / "app_{time:YYYY-MM-DD}.log",
        level="DEBUG",
        rotation="00:00",
        retention="7 days",
        encoding="utf-8",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level:7} | {message}",
    )

    logger.info("=" * 50)
    logger.info("📈 股票/ETF 监控系统启动")
    logger.info(f"项目目录: {PROJECT_ROOT}")
    logger.info("=" * 50)


def init_project():
    """初始化项目（数据库、资产列表等）"""
    ensure_dirs()
    init_database()

    # 从 watchlist.yaml 加载持仓清单
    watchlist = load_watchlist()
    stock_list = watchlist.get("individual", [])
    etf_list = watchlist.get("etf", [])

    for s in stock_list:
        add_asset(s["code"], s.get("name", ""), "stock")
    for e in etf_list:
        add_asset(e["code"], e.get("name", ""), "etf")

    # 同步：将不再 watchlist 中的资产标记为非激活
    all_codes = [s["code"] for s in stock_list] + [e["code"] for e in etf_list]
    deactivate_other_assets(all_codes)

    logger.info(f"📌 已加载 {len(stock_list)} 只个股 + {len(etf_list)} 只ETF")


def check_and_update_history(years: int = 5):
    """
    检查并更新历史数据（用于百分位计算）
    首次运行或数据不足时拉取历史数据
    :param years: 拉取最近N年数据（首次设为2年，足够计算百分位）
    """
    assets = get_all_active_assets()

    for asset in assets:
        code = asset["code"]
        asset_type = asset["asset_type"]

        # 检查数据库中是否有足够的历史数据
        history = get_historical_data(code)
        if len(history) >= 100:
            logger.debug(f"[{code}] 历史数据已足够 ({len(history)} 条)，跳过")
            continue

        logger.info(f"📥 正在拉取 [{code}] 最近{years}年历史数据...")
        if asset_type == "stock":
            df = fetch_stock_history(code, years=years)
        else:
            df = fetch_etf_history(code, years=years)

        if df.empty:
            logger.warning(f"⚠️ [{code}] 历史数据为空")
            continue

        # 将历史数据存入数据库
        for _, row in df.iterrows():
            try:
                snapshot = {
                    "code": code,
                    "date": str(row.get("日期", row.get("date", ""))),
                    "price": float(row.get("收盘", row.get("close", 0))),
                    "open_price": float(row.get("开盘", row.get("open", 0))),
                    "high_price": float(row.get("最高", row.get("high", 0))),
                    "low_price": float(row.get("最低", row.get("low", 0))),
                    "pre_close": float(row.get("昨收", row.get("pre_close", 0))),
                    "change_pct": None,
                    "volume": float(row.get("成交量", row.get("volume", 0))),
                    "amount": float(row.get("成交额", row.get("amount", 0))),
                    "pe_ttm": float(row.get("市盈率", 0)) if "市盈率" in row else None,
                    "pb": float(row.get("市净率", 0)) if "市净率" in row else None,
                    "dividend_yield": None,
                    "turnover_rate": float(row.get("换手率", 0)) if "换手率" in row else None,
                    "is_realtime": 0,
                }
                # 计算该历史日期对应的股息率（过去365天分红 / 当日价格）
                try:
                    ref_date = snapshot["date"]
                    p = snapshot["price"]
                    if p and p > 0 and asset_type == "stock":
                        dy = compute_dividend_yield(code, p, reference_date=ref_date, lookback_days=365)
                        snapshot["dividend_yield"] = dy
                except Exception as e:
                    logger.debug(f"历史股息率计算失败 [{code} {snapshot.get('date')}]: {e}")

                save_snapshot(snapshot)
            except Exception as e:
                logger.debug(f"保存历史数据行失败: {e}")
                continue

        logger.info(f"✅ [{code}] 历史数据入库完成")


def run_check():
    """
    执行一轮完整的检查流程:
    1. 获取所有资产最新数据
    2. 计算历史百分位
    3. 判断是否满足触发条件
    4. 满足条件则调用AI分析
    5. 发送Telegram通知
    """
    now = datetime.now()
    trading = is_trading_time(now)
    status = "盘🀄" if trading else "盘后"
    logger.info(f"🔄 开始检查 ({status})...")

    assets = get_all_active_assets()
    if not assets:
        logger.warning("⚠️ 没有配置任何监控资产")
        return

    # 确保有历史数据（拉取近5年以便计算股息率百分位）
    check_and_update_history(years=5)

    # 获取所有资产最新数据
    all_data = fetch_all_assets_data(assets)

    if not all_data:
        logger.warning("⚠️ 未获取到任何数据")
        return

    trigger_config = config.get("trigger", {})
    pe_max = trigger_config.get("pe_percentile_max", 20)
    div_min = trigger_config.get("dividend_percentile_min", 80)
    enable_ai = trigger_config.get("enable_ai", True)
    # 强制禁用 AI 分析（调试阶段）
    enable_ai = False
    cooldown = config.get("notification", {}).get("cooldown_hours", 24)

    results = []

    # ---------- 打印价格汇总表（方便比对）----------
    logger.info("")
    logger.info("📋 ╔══════════════════════════════════════════════╗")
    logger.info("📋 ║           当前行情价格汇总                     ║")
    logger.info("📋 ╠══════════════════════════════════════════════╣")
    for d in all_data:
        nm = d.get("name", "?")
        cd = d.get("code", "")
        pr = d.get("price", "N/A")
        ch = d.get("change_pct")
        pe = d.get("pe_ttm")
        div = d.get("dividend_yield")
        ch_str = f"{ch:+.2f}%" if ch is not None else "N/A"
        pe_str = f"PE={pe}" if pe else "——"
        div_str = f"Div={div}%" if div is not None else "Div=—"
        tp = "📈" if d.get("asset_type") == "stock" else "🏦"
        logger.info(f"📋 ║  {tp} {nm:　<8} ({cd})  价格: {str(pr):>8}  {ch_str:>8}  {pe_str}  {div_str}")
    logger.info("📋 ╚══════════════════════════════════════════════╝")
    logger.info("")

    for data in all_data:
        code = data["code"]
        name = data["name"]
        price = data.get("price", "N/A")
        change = data.get("change_pct", "")
        change_str = f" ({change:+.2f}%)" if change is not None else ""
        div_y = data.get("dividend_yield")
        div_info_obj = data.get("dividend_info")
        div_info = f" 股息率: {div_y}%" if div_y is not None else ""
        # 若存在分红明细，构造明细字符串（最近若干条）
        div_detail_str = ""
        if div_info_obj and isinstance(div_info_obj, dict):
            recs = div_info_obj.get("records", [])
            total = div_info_obj.get("total")
            if recs:
                items = []
                for r in recs[-5:]:
                    dstr = r.get("date")
                    try:
                        dstr = pd.to_datetime(dstr).strftime("%Y-%m-%d")
                    except Exception:
                        dstr = str(dstr)
                    items.append(f"{dstr}={r.get('cash')}")
                div_detail_str = f" (总分红: {total} 元, 明细: {', '.join(items)})"
        logger.info(f"--- 分析 [{name} ({code})] --- 当前价: {price}{change_str}{div_info}{div_detail_str}")

        # 保存快照
        save_snapshot(data)

        # 获取历史数据 → 计算百分位
        history = get_historical_data(code)
        percentiles = calculate_all_percentiles(history)
        pe_pctl_disp = percentiles.get('pe_percentile', 'N/A')
        div_pctl_disp = percentiles.get('dividend_yield_percentile', 'N/A')
        logger.info(f"  PE分位: {pe_pctl_disp}% | 股息率: {div_y}% | 股息率分位: {div_pctl_disp}%")

        # 保存百分位
        today = data["date"]
        save_percentile(
            code, today,
            percentiles.get("pe_percentile"),
            percentiles.get("pb_percentile"),
            percentiles.get("dividend_yield_percentile"),
            years=5,
        )

        # 判断是否触发
        triggered = False
        signal_type = None

        pe_pctl = percentiles.get("pe_percentile")
        div_pctl = percentiles.get("dividend_yield_percentile")

        if pe_pctl is not None and pe_pctl <= pe_max:
            triggered = True
            signal_type = "pe_low"

        if div_pctl is not None and div_pctl >= div_min:
            triggered = True
            signal_type = "div_high"

        if not triggered:
            logger.info(f"  ℹ️ 未触发条件，跳过")
            results.append({"data": data, "percentiles": percentiles, "ai_result": None})
            continue

        logger.info(f"  🚨 条件触发! (类型: {signal_type})")

        # 检查冷却期
        if check_notification_cooldown(code, signal_type, cooldown):
            logger.info(f"  ⏳ 冷却期中 ({cooldown}h)，跳过推送")
            results.append({"data": data, "percentiles": percentiles, "ai_result": None})
            continue

        # AI 分析已被临时禁用
        ai_result = None

        # 推送通知被临时禁用（跳过实际发送）
        logger.info("  通知发送已被禁用，跳过推送")
        success = False

        results.append({"data": data, "percentiles": percentiles, "ai_result": ai_result})

    # 每日汇总推送 (收盘后)
    if not trading and config.get("notification", {}).get("daily_summary", False):
        logger.info("📋 每日汇总发送已被禁用，跳过")

    logger.info(f"✅ 本轮检查完成 ({status})")


def main():
    """
    主入口:
    - 交互模式: python main.py → 立即执行一次
    - 调度模式: python main.py --schedule → 启动定时调度
    """
    setup_logging()
    init_project()

    if "--schedule" in sys.argv:
        # 调度模式
        logger.info("⏰ 以调度模式启动")
        run_scheduler(run_check)
    else:
        # 单次执行模式
        logger.info("▶️ 以单次执行模式启动")
        run_check()
        logger.info("✅ 执行完毕")


if __name__ == "__main__":
    main()
