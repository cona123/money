"""
数据获取模块 - 获取A股个股和ETF行情数据
支持盘中获取实时价，盘后获取最后收盘价
"""
import os
import time
from datetime import datetime, date, time as dtime
import numpy as np
import pandas as pd
import requests
from curl_cffi import Session as CurlSession
from loguru import logger


# ========== HTTP 会话 ==========
# curl_cffi 用于东方财富 API（需显式设置 proxies={} 绕过系统代理检测）
_curl = CurlSession(proxies={})
_curl.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://quote.eastmoney.com/",
})

# requests 备用
_requests = requests.Session()
_requests.trust_env = False
_requests.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
})


# ========== A股交易时间判断 ==========

MARKET_OPEN_MORNING = dtime(9, 30)
MARKET_CLOSE_MORNING = dtime(11, 30)
MARKET_OPEN_AFTERNOON = dtime(13, 0)
MARKET_CLOSE_AFTERNOON = dtime(15, 0)


def is_trading_time(now: datetime | None = None) -> bool:
    """判断当前是否为A股交易时间（周一~周五 9:30~11:30 或 13:00~15:00）"""
    if now is None:
        now = datetime.now()
    if now.weekday() >= 5:
        return False
    t = now.time()
    return (MARKET_OPEN_MORNING <= t <= MARKET_CLOSE_MORNING) or \
           (MARKET_OPEN_AFTERNOON <= t <= MARKET_CLOSE_AFTERNOON)


def get_latest_trading_date() -> str:
    """获取最近一个交易日"""
    now = datetime.now()
    if is_trading_time(now):
        return now.strftime("%Y-%m-%d")
    cur = now
    for _ in range(7):
        cur -= pd.Timedelta(days=1)
        if cur.weekday() < 5:
            return cur.strftime("%Y-%m-%d")
    return now.strftime("%Y-%m-%d")


def _get_secid(code: str) -> str:
    """
    东方财富 secid: 0=深证, 1=上证
    规则:
      上证: 6xxxxx (A股), 5xxxxx (ETF/基金), 9xxxxx (科创板)
      深证: 0xxxxx (A股), 3xxxxx (创业板), 159xxx (深证ETF), 2xxxxx (B股)
    """
    c = str(code).strip()
    if c.startswith(("6", "9", "5")):
        return f"1.{c}"
    return f"0.{c}"


# ========== 东方财富通用列表接口 ==========

# 东方财富 stock/get API 字段映射
# f43=最新价(/100), f44=最高(/100), f45=最低(/100), f46=今开(/100)
# f47=成交量, f48=成交额, f50=量比(/100)
# f57=代码, f58=名称
# f84=总市值, f85=流通市值, f86=流通股本
# f92=换手率(%), f126=市盈率
# f170=涨跌幅(/100), f171=涨跌额(/100)
# f23=市净率 (需验证), f18=昨收 (需验证)
STOCK_QUERY_FIELDS = "f43,f44,f45,f46,f47,f48,f50,f57,f58,f84,f85,f92,f126,f170,f171,f18,f23"


def _fetch_stock_quote(code: str) -> dict | None:
    """
    获取单只个股实时行情（直接调用东方财富 stock/get API）
    """
    secid = _get_secid(code)
    url = (
        f"https://push2.eastmoney.com/api/qt/stock/get"
        f"?secid={secid}&fields={STOCK_QUERY_FIELDS}"
    )
    try:
        resp = _curl.get(url, timeout=10)
        data = resp.json().get("data", {})
        if not data or not data.get("f57"):
            logger.warning(f"⚠️ 未找到股票 [{code}]")
            return None

        return {
            "代码": str(data.get("f57", code)),
            "名称": data.get("f58", ""),
            "最新价": _div100(data.get("f43")),
            "最高": _div100(data.get("f44")),
            "最低": _div100(data.get("f45")),
            "今开": _div100(data.get("f46")),
            "成交量": data.get("f47"),
            "成交额": data.get("f48"),
            "量比": _div100(data.get("f50")),
            "换手率": data.get("f92"),
            "市盈率-动态": data.get("f126"),
            "总市值": data.get("f84"),
            "流通市值": data.get("f85"),
            "涨跌幅": _div100(data.get("f170")),
            "涨跌额": _div100(data.get("f171")),
            "昨收": _div100(data.get("f18")),
            "市净率": data.get("f23"),
        }
    except Exception as e:
        logger.error(f"❌ 获取股票 [{code}] 行情失败: {e}")
        return None


def _fetch_etf_quote(code: str) -> dict | None:
    """
    获取单只ETF实时行情（ETF的stock/get API价格字段需除以1000）
    """
    secid = _get_secid(code)
    url = (
        f"https://push2.eastmoney.com/api/qt/stock/get"
        f"?secid={secid}&fields={STOCK_QUERY_FIELDS}"
    )
    try:
        resp = _curl.get(url, timeout=10)
        data = resp.json().get("data", {})
        if not data or not data.get("f57"):
            logger.warning(f"⚠️ 未找到ETF [{code}]")
            return None

        return {
            "代码": str(data.get("f57", code)),
            "名称": data.get("f58", ""),
            "最新价": _div1000(data.get("f43")),
            "最高": _div1000(data.get("f44")),
            "最低": _div1000(data.get("f45")),
            "今开": _div1000(data.get("f46")),
            "成交量": data.get("f47"),
            "成交额": data.get("f48"),
            "量比": _div100(data.get("f50")),  # 量比仍然是/100
            "换手率": data.get("f92"),
            "涨跌幅": _div100(data.get("f170")),  # 涨跌幅仍然是/100
            "涨跌额": _div1000(data.get("f171")),
            "昨收": _div1000(data.get("f18")),
            "市净率": None,
        }
    except Exception as e:
        logger.error(f"❌ 获取ETF [{code}] 行情失败: {e}")
        return None


def _div100(val) -> float | None:
    """东方财富价格类字段除以100 (A股个股)"""
    if val is None:
        return None
    try:
        return round(float(val) / 100, 2)
    except (ValueError, TypeError):
        return None


def _div1000(val) -> float | None:
    """东方财富价格类字段除以1000 (场内ETF/基金)"""
    if val is None:
        return None
    try:
        return round(float(val) / 1000, 3)
    except (ValueError, TypeError):
        return None


# ========== 东方财富K线（历史数据）通用接口 ==========

def _fetch_kline_data(secid: str, years: int = 5) -> pd.DataFrame:
    """获取K线数据（个股/ETF通用，带重试）"""
    end = date.today()
    start = end.replace(year=end.year - years)
    url = (
        "https://push2his.eastmoney.com/api/qt/stock/kline/get"
        "?fields1=f1,f2,f3,f4,f5,f6"
        "&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f116"
        "&ut=7eea3edcaed734bea9cbfc24409ed989"
        "&klt=101&fqt=1"
        f"&secid={secid}"
        f"&beg={start.strftime('%Y%m%d')}&end={end.strftime('%Y%m%d')}"
    )
    for attempt in range(2):
        try:
            resp = _curl.get(url, timeout=30)
            data = resp.json()
            if data.get("data") and data["data"].get("klines"):
                rows = []
                for line in data["data"]["klines"]:
                    parts = line.split(",")
                    if len(parts) >= 11:
                        rows.append({
                            "日期": parts[0],
                            "开盘": float(parts[1]),
                            "收盘": float(parts[2]),
                            "最高": float(parts[3]),
                            "最低": float(parts[4]),
                            "成交量": float(parts[5]),
                            "成交额": float(parts[6]),
                            "振幅": float(parts[7]),
                            "涨跌幅": float(parts[8]),
                            "涨跌额": float(parts[9]),
                            "换手率": float(parts[10]),
                        })
                return pd.DataFrame(rows)
            return pd.DataFrame()
        except Exception as e:
            logger.error(f"❌ 获取 [{secid}] 历史数据失败 (尝试 {attempt+1}/2): {e}")
            if attempt == 0:
                time.sleep(3)
                continue
            return pd.DataFrame()


# ========== 个股实时行情 ==========

def fetch_stock_realtime(code: str) -> dict | None:
    """获取单只个股实时行情"""
    return _fetch_stock_quote(code)


def fetch_etf_realtime(code: str) -> dict | None:
    """获取单只ETF实时行情"""
    return _fetch_etf_quote(code)


def fetch_stock_history(symbol: str, years: int = 5) -> pd.DataFrame:
    """获取个股历史日线数据"""
    return _fetch_kline_data(_get_secid(symbol), years)


def fetch_etf_history(symbol: str, years: int = 5) -> pd.DataFrame:
    """获取ETF历史日线数据"""
    return _fetch_kline_data(_get_secid(symbol), years)


# ========== 数据解析 ==========

def _sf(val) -> float | None:
    """安全转浮点，None / NaN / 0 统一返回 None"""
    if val is None:
        return None
    try:
        v = float(val)
        return None if (np.isnan(v) or v == 0) else v
    except (ValueError, TypeError):
        return None


def _parse_quote(raw: dict | None, code: str, asset_type: str) -> dict | None:
    """将单股票/ETF API返回的字典转为统一格式"""
    if not raw:
        return None
    trading = is_trading_time()
    now_str = datetime.now().strftime("%Y-%m-%d")

    result = {
        "code": code,
        "name": raw.get("名称", ""),
        "date": now_str,
        "price": raw.get("最新价"),
        "open_price": raw.get("今开"),
        "high_price": raw.get("最高"),
        "low_price": raw.get("最低"),
        "pre_close": raw.get("昨收"),
        "change_pct": raw.get("涨跌幅"),
        "volume": raw.get("成交量"),
        "amount": raw.get("成交额"),
        "dividend_yield": None,
        "turnover_rate": raw.get("换手率"),
        "is_realtime": 1 if trading else 0,
        "asset_type": asset_type,
    }

    if asset_type == "stock":
        result["pe_ttm"] = raw.get("市盈率-动态")
        result["pb"] = raw.get("市净率")
    else:
        result["pe_ttm"] = None
        result["pb"] = None

    # 仅对个股计算股息率（ETF 的分红计算逻辑较为不同，暂不处理）
    if asset_type == "stock":
        try:
            result_div = None
            result_div_info = None
            price = result.get("price")
            if price and price > 0:
                # 使用当前日期作为参考日期
                result_div_info = compute_dividend_info(code, price, reference_date=now_str)
                if result_div_info:
                    result_div = result_div_info.get("yield_pct")
            result["dividend_yield"] = result_div
            result["dividend_info"] = result_div_info
        except Exception as e:
            logger.debug(f"计算股息率失败 [{code}]: {e}")

    return result


def parse_stock_data(raw: dict | None, code: str) -> dict | None:
    return _parse_quote(raw, code, "stock")


def parse_etf_data(raw: dict | None, code: str) -> dict | None:
    return _parse_quote(raw, code, "etf")


# ========== 百分位计算 ==========

def calculate_percentiles(history: list, current: float | None, include_zero: bool = False, min_count: int = 20) -> float | None:
    """
    计算 current 在 history 中的百分位。
    :param include_zero: 若 True，则将 0 视为有效值（用于股息率），否则排除 0
    :param min_count: 最少有效样本数量，少于该值返回 None
    """
    if current is None or not history:
        return None
    if include_zero:
        valid = [v for v in history if v is not None]
    else:
        valid = [v for v in history if v is not None and v > 0]
    if len(valid) < min_count:
        return None
    arr = np.array(valid)
    return round((arr[arr < current].size / arr.size) * 100, 1)


def calculate_all_percentiles(history_data: list[dict]) -> dict:
    pe = [d["pe_ttm"] for d in history_data if d.get("pe_ttm")]
    pb = [d["pb"] for d in history_data if d.get("pb")]
    # 对股息率：将缺失值视为 0（未分红），以计算 近5 年内的分位（包括 0）
    dv = [ (d["dividend_yield"] if d.get("dividend_yield") is not None else 0.0) for d in history_data ]
    latest = history_data[-1] if history_data else {}
    return {
        "pe_percentile": calculate_percentiles(pe, latest.get("pe_ttm")),
        "pb_percentile": calculate_percentiles(pb, latest.get("pb")),
        # 对股息率包含 0 值，并保持样本量阈值为 20
        "dividend_yield_percentile": calculate_percentiles(dv, latest.get("dividend_yield"), include_zero=True, min_count=20),
    }


def compute_dividend_yield(code: str, current_price: float, reference_date: str | None = None, lookback_days: int = 365) -> float | None:
    """
    计算股息率（百分比）。使用按年规则：对给定参考日 `reference_date`，
    汇总“上一自然年”（reference_date.year - 1）内的现金分红总和，除以参考日的价格。
    例如：若 reference_date 为 2026-05-01，则使用 2025 年所有已公告/实施的分红合计。

    :param code: 证券代码
    :param current_price: 用于计算分母的价格（通常为参考日期的收盘价）
    :param reference_date: 参考日期字符串或 pandas.Timestamp；若为 None 则使用当前时间
    :param lookback_days: 兼容参数，若显式传入非365值则会按天数回溯（保留向后兼容），
                        但默认行为是按上一自然年计算
    :return: 百分比（浮点）或 None
    """
    info = compute_dividend_info(code, current_price, reference_date=reference_date, lookback_days=lookback_days)
    if not info:
        return None
    return info.get("yield_pct")


def compute_dividend_info(code: str, current_price: float, reference_date: str | None = None, lookback_days: int = 365) -> dict | None:
    """
    返回详细的分红信息字典：{
      'records': [{'date': Timestamp, 'cash': float}, ...],
      'total': float,         # 汇总后的现金（按股/按10股已调整）
      'unit_div': float,      # 初判单位除数（1/10）
      'yield_pct': float      # 百分比表示
    }
    若无法获取则返回 None。
    """
    try:
        import akshare as ak
        import pandas as pd
    except Exception as e:
        logger.debug(f"akshare不可用，跳过股息率计算: {e}")
        return None

    # 尝试多个可能的 akshare 接口名及代码前缀
    possible_funcs = [
        "stock_history_dividend_detail", "stock_history_dividend", "stock_dividend_cninfo",
        "stock_dividend", "stock_dividend_em", "stock_dividend_detail",
        "dividend", "dividend_history", "stock_hk_dividend_payout_em",
        "fund_etf_dividend_sina",
    ]
    code_variants = [code, f"sh{code}", f"sz{code}"]

    df = None
    for fname in possible_funcs:
        func = getattr(ak, fname, None)
        if not func:
            continue
        for sym in code_variants:
            try:
                # 优先使用 symbol= 参数
                try:
                    df = func(symbol=sym)
                except TypeError:
                    try:
                        df = func(sym)
                    except TypeError:
                        df = func()
                if df is not None and getattr(df, "shape", (0, 0))[0] > 0:
                    break
            except Exception:
                df = None
                continue
        if df is not None and getattr(df, "shape", (0, 0))[0] > 0:
            break

    if df is None or not hasattr(df, "shape"):
        logger.debug(f"未能通过 akshare 获取分红数据 [{code}]")
        return None

    # 将列名标准化为小写以便匹配
    df_cols = {c.lower(): c for c in df.columns}

    # 找到现金每股分配列（尝试更多中文/英文列名）
    cash_candidates = [
        "每股派息", "每股分红", "每股派现", "每10股派现", "每10股分红",
        "cash", "现金", "每股现金", "dividend", "每股红利", "每股股利",
        "per_share_cash", "cash_dividend", "dividend_per_share",
    ]
    cash_col = None
    for k in df_cols:
        for cand in cash_candidates:
            if cand in k:
                cash_col = df_cols[k]
                break
        if cash_col:
            break

    # 日期列候选
    date_candidates = ["实施公告日", "公告日期", "ann_date", "公告日", "ex_date", "record_date", "除权日"]
    date_col = None
    for k in df_cols:
        for cand in date_candidates:
            if cand in k:
                date_col = df_cols[k]
                break
        if date_col:
            break

    if cash_col is None:
        # 尝试从数值列中猜一个（优先带分红相关词的列）
        numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
        if numeric_cols:
            cash_col = numeric_cols[-1]
        else:
            logger.debug(f"未找到合适的每股分红列 [{code}]，列: {list(df.columns)}")
            return None

    # 解析日期列
    if reference_date is None:
        ref_ts = pd.Timestamp.now()
    else:
        ref_ts = pd.to_datetime(reference_date)
    # 若使用默认行为（lookback_days==365），则按「上一自然年」来汇总分红
    if lookback_days is None or lookback_days == 365:
        target_year = ref_ts.year - 1
    else:
        cutoff = ref_ts - pd.Timedelta(days=lookback_days)
    if date_col:
        df["_ann_date"] = pd.to_datetime(df[date_col], errors="coerce")
    else:
        df["_ann_date"] = pd.NaT

    # 提取现金列数值
    try:
        df["_cash"] = pd.to_numeric(df[cash_col], errors="coerce")
    except Exception:
        df["_cash"] = pd.to_numeric(df[cash_col].astype(str).str.replace("元", "").str.replace(",", ""), errors="coerce")

    # 检测单位是否为每10股
    unit_div = 1.0
    lc = cash_col.lower()
    if "每10" in lc or "10股" in lc:
        unit_div = 10.0

    # 过滤出上一自然年（或 cut-off 日窗口）内的分红记录（仅保留明确的公告/实施日期）
    if lookback_days is None or lookback_days == 365:
        recent = df[(df["_cash"] > 0) & (df["_ann_date"].notna()) & (df["_ann_date"].dt.year == target_year)]
    else:
        recent = df[(df["_cash"] > 0) & (df["_ann_date"].notna()) & (df["_ann_date"] <= ref_ts) & (df["_ann_date"] > cutoff)]

    if recent.empty:
        return None

    # 构造记录列表（确保按日期升序）
    recent_sorted = recent.sort_values(by=["_ann_date"]) if not recent.empty else recent
    records = []
    for _, r in recent_sorted.iterrows():
        records.append({"date": r["_ann_date"], "cash": float(r["_cash"])})

    total = float(recent_sorted["_cash"].sum())
    total = total / unit_div

    if total <= 0 or not current_price or current_price <= 0:
        return None

    # 若按当前单位计算的年化股息率异常高，则尝试按每10股或每100股单位调整
    pct = (total / float(current_price)) * 100
    adjusted = False
    if pct > 50:
        for div_candidate in (10.0, 100.0):
            adj_pct = (total / div_candidate) / float(current_price) * 100
            if adj_pct <= 50:
                total = total / div_candidate
                pct = adj_pct
                adjusted = True
                break

    return {
        "records": records,
        "total": round(total, 4),
        "unit_div": unit_div,
        "yield_pct": round((total / float(current_price)) * 100, 2),
        "adjusted_unit": adjusted,
    }
# ========== 批量获取 ==========

def fetch_asset_data(code: str, asset_type: str) -> dict | None:
    """获取单个资产的完整数据"""
    if asset_type == "stock":
        return parse_stock_data(fetch_stock_realtime(code), code)
    elif asset_type == "etf":
        return parse_etf_data(fetch_etf_realtime(code), code)
    return None


def fetch_all_assets_data(assets: list[dict]) -> list[dict]:
    """批量获取所有监控资产的数据（逐个查询，稳定可靠）"""
    results = []
    for asset in assets:
        code = asset["code"]
        tp = asset["asset_type"]
        d = fetch_asset_data(code, tp)
        if d:
            results.append(d)
        time.sleep(0.5)  # 避免请求过快
    logger.info(f"📊 获取完成: {len(results)}/{len(assets)} 条")
    return results


# ========== 测试 ==========
if __name__ == "__main__":
    print(f"当前时间: {datetime.now()}")
    print(f"是否交易时间: {is_trading_time()}")
    print(f"最近交易日: {get_latest_trading_date()}")

    for code, tp in [("000001", "stock"), ("600519", "stock"), ("510050", "etf")]:
        print(f"\n--- {code} ({tp}) ---")
        d = fetch_asset_data(code, tp)
        if d:
            for k, v in d.items():
                print(f"  {k}: {v}")

    for code, tp in [("000001", "stock"), ("510050", "etf")]:
        print(f"\n--- 历史数据 {code} ---")
        hist = fetch_stock_history(code, 1) if tp == "stock" else fetch_etf_history(code, 1)
        if not hist.empty:
            print(hist.tail(3))
