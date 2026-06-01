"""测试 akShare 数据获取"""
import os

# 绕过代理（如果系统配置了代理但无法连接东方财富）
os.environ["NO_PROXY"] = "eastmoney.com,push2.eastmoney.com,push2his.eastmoney.com"
# 禁用代理环境变量（针对 curl_cffi）
for key in ["http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"]:
    os.environ.pop(key, None)

import akshare as ak

print("=" * 50)
print("测试1: 获取A股个股实时行情")
print("=" * 50)
try:
    df = ak.stock_zh_a_spot_em()
    print(f"共 {len(df)} 只股票")
    # 显示前几行关键的列
    print(df[["代码", "名称", "最新价", "涨跌幅", "市盈率-动态", "市净率"]].head(5))
    print()
except Exception as e:
    print(f"❌ 失败: {e}\n")

print("=" * 50)
print("测试2: 获取ETF实时行情")
print("=" * 50)
try:
    df_etf = ak.fund_etf_spot_em()
    print(f"共 {len(df_etf)} 只ETF")
    print(df_etf[["代码", "名称", "最新价", "涨跌幅"]].head(5))
    print()
except Exception as e:
    print(f"❌ 失败: {e}\n")

print("=" * 50)
print("测试3: 获取个股历史数据 (平安银行 000001)")
print("=" * 50)
try:
    df_hist = ak.stock_zh_a_hist(symbol="000001", period="daily",
                                  start_date="20250101", end_date="20260523",
                                  adjust="qfq")
    print(f"共 {len(df_hist)} 条记录")
    print(df_hist[["日期", "开盘", "收盘", "最高", "最低", "成交量"]].tail(3))
    print()
except Exception as e:
    print(f"❌ 失败: {e}\n")

print("=" * 50)
print("测试4: 获取ETF历史数据 (上证50ETF 510050)")
print("=" * 50)
try:
    df_etf_hist = ak.fund_etf_hist_em(symbol="510050", period="daily",
                                       start_date="20250101", end_date="20260523",
                                       adjust="qfq")
    print(f"共 {len(df_etf_hist)} 条记录")
    print(df_etf_hist[["日期", "开盘", "收盘", "最高", "最低", "成交量"]].tail(3))
    print()
except Exception as e:
    print(f"❌ 失败: {e}\n")

print("✅ 所有测试完成！")
