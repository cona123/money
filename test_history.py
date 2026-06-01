"""测试历史数据获取的替代方案"""
import os
for key in ["http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"]:
    os.environ.pop(key, None)

import akshare as ak
import pandas as pd

print("=" * 50)
print("测试1: stock_zh_a_hist (备用参数)")
print("=" * 50)
try:
    df = ak.stock_zh_a_hist(symbol="000001", period="daily",
                             start_date="20250101", end_date="20260523",
                             adjust="qfq")
    print(f"成功! 共 {len(df)} 条")
    print(df[["日期", "开盘", "收盘", "最高", "最低"]].tail(3))
except Exception as e:
    print(f"❌ stock_zh_a_hist 失败: {type(e).__name__}: {e}")

print()
print("=" * 50)
print("测试2: stock_zh_a_daily (新浪接口)")
print("=" * 50)
try:
    df = ak.stock_zh_a_daily(symbol="sh000001", start_date="20260501", 
                              end_date="20260523", adjust="qfq")
    print(f"成功! 共 {len(df)} 条")
    print(df.tail(3))
except Exception as e:
    print(f"❌ stock_zh_a_daily 失败: {type(e).__name__}: {e}")

print()
print("=" * 50)
print("测试3: stock_zh_a_daily (sz前缀)")
print("=" * 50)
try:
    df = ak.stock_zh_a_daily(symbol="sz000001", start_date="20260501", 
                              end_date="20260523", adjust="qfq")
    print(f"成功! 共 {len(df)} 条")
    print(df.tail(3))
except Exception as e:
    print(f"❌ 失败: {type(e).__name__}: {e}")

print()
print("=" * 50)
print("测试4: fund_etf_hist_em (ETF历史)")
print("=" * 50)
try:
    df = ak.fund_etf_hist_em(symbol="510050", period="daily",
                              start_date="20250101", end_date="20260523",
                              adjust="qfq")
    print(f"成功! 共 {len(df)} 条")
    print(df[["日期", "开盘", "收盘"]].tail(3))
except Exception as e:
    print(f"❌ 失败: {type(e).__name__}: {e}")
