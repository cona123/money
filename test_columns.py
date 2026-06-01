"""检查不同API的列名"""
import os
for key in ["http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"]:
    os.environ.pop(key, None)

import akshare as ak
import pandas as pd

# 个股实时 - 检查列名
print("=" * 50)
print("stock_zh_a_spot() 列名:")
print("=" * 50)
df = ak.stock_zh_a_spot()
print(list(df.columns))
print()
# 找一只上交所和深交所的股票
sz = df[df["代码"] == "000001"]
sh = df[df["代码"] == "600519"]
print("平安银行(深交所):")
print(sz.to_dict('records')[0] if len(sz) > 0 else "未找到")
print()
print("贵州茅台(上交所):")
print(sh.to_dict('records')[0] if len(sh) > 0 else "未找到")

print()
print("=" * 50)
print("stock_zh_a_daily(sz000001) 列名:")
print("=" * 50)
df_hist = ak.stock_zh_a_daily(symbol="sz000001", start_date="20260501",
                                end_date="20260523", adjust="qfq")
print(list(df_hist.columns))
print(df_hist.tail(2).to_dict('records'))

print()
print("=" * 50)
print("stock_zh_a_daily(sh600519) 列名:")
print("=" * 50)
df_hist2 = ak.stock_zh_a_daily(symbol="sh600519", start_date="20260501",
                                 end_date="20260523", adjust="qfq")
print(list(df_hist2.columns))
print(df_hist2.tail(2).to_dict('records'))

# ETF历史数据 - 尝试新浪接口
print()
print("=" * 50)
print("fund_etf_hist_em 配置代理绕过:")
print("=" * 50)
try:
    import curl_cffi
    # 禁用代理
    session = curl_cffi.Session()
    # 测试连接
    resp = session.get("https://push2his.eastmoney.com/api/qt/stock/kline/get?fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f116&ut=7eea3edcaed734bea9cbfc24409ed989&klt=101&fqt=1&beg=20250101&end=20260523&secid=1.510050")
    print(f"状态码: {resp.status_code}")
    print(f"返回前200字: {resp.text[:200]}")
except Exception as e:
    print(f"❌ curl_cffi直接调用失败: {e}")

# 使用requests直接调用ETF历史API
print()
print("=" * 50)
print("requests直接调用ETF历史API:")
print("=" * 50)
import requests
try:
    url = "https://push2his.eastmoney.com/api/qt/stock/kline/get?fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f116&ut=7eea3edcaed734bea9cbfc24409ed989&klt=101&fqt=1&beg=20250101&end=20260523&secid=1.510050"
    resp = requests.get(url, timeout=10, proxies={"http": None, "https": None})
    print(f"状态码: {resp.status_code}")
    print(f"返回前300字: {resp.text[:300]}")
except Exception as e:
    print(f"❌ requests调用失败: {e}")
