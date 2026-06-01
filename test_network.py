"""测试不同数据源的网络连接"""
import os
import time

# 禁用代理
for key in ["http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"]:
    os.environ.pop(key, None)
os.environ["NO_PROXY"] = "*"

import akshare as ak
import requests

print("=" * 50)
print("测试1: 直接HTTP请求东方财富个股接口")
print("=" * 50)
try:
    url = "https://push2.eastmoney.com/api/qt/clist/get?pn=1&pz=5&po=1&np=1&ut=bd1d9ddb04089700cf9c27f6f7426281&fltt=2&invt=2&fid=f12&fs=m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23,m:0+t:81+s:2048&fields=f12,f14,f2,f3"
    r = requests.get(url, timeout=10, proxies={"http": None, "https": None})
    print(f"状态码: {r.status_code}")
    print(f"返回: {r.text[:200]}")
except Exception as e:
    print(f"❌ 失败: {type(e).__name__}: {e}")

print()
print("=" * 50)
print("测试2: 直接HTTP请求东方财富ETF接口")
print("=" * 50)
try:
    url = "https://push2.eastmoney.com/api/qt/clist/get?pn=1&pz=5&po=1&np=1&ut=bd1d9ddb04089700cf9c27f6f7426281&fltt=2&invt=2&fid=f12&fs=m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23,m:0+t:81+s:2048&fields=f12,f14,f2,f3"
    r = requests.get(url, timeout=10)
    print(f"状态码: {r.status_code}")
    print(f"返回: {r.text[:200]}")
except Exception as e:
    print(f"❌ 失败: {type(e).__name__}: {e}")

print()
print("=" * 50)
print("测试3: ping eastmoney.com")
print("=" * 50)
import subprocess
try:
    result = subprocess.run(["ping", "-n", "2", "eastmoney.com"], capture_output=True, text=True, timeout=10)
    print(result.stdout[-200:] if len(result.stdout) > 200 else result.stdout)
except Exception as e:
    print(f"❌ 失败: {e}")

print()
print("=" * 50)
print("测试4: akshare 获取 ETF 实时 (再次测试)")
print("=" * 50)
try:
    df = ak.fund_etf_spot_em()
    print(f"共 {len(df)} 只ETF")
    print(df[["代码", "名称", "最新价"]].head(3))
except Exception as e:
    print(f"❌ 失败: {e}")

print()
print("=" * 50)
print("测试5: akshare 获取个股行情 (备用接口)")
print("=" * 50)
try:
    df = ak.stock_zh_a_spot()
    print(f"共 {len(df)} 只股票")
    print(df.head(3))
except Exception as e:
    print(f"❌ 失败: {e}")

print()
print("=" * 50)
print("测试6: akshare 获取个股历史 (备用)") 
print("=" * 50)
try:
    df = ak.stock_zh_a_daily(symbol="sh000001", start_date="20260501", end_date="20260523", adjust="qfq")
    print(f"共 {len(df)} 条")
    print(df.tail(3))
except Exception as e:
    print(f"❌ 失败: {e}")
