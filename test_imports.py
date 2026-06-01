"""测试依赖导入"""
print("正在测试导入...")
try:
    import akshare
    print(f"✅ akshare {akshare.__version__}")
except Exception as e:
    print(f"❌ akshare: {e}")

try:
    import pandas
    print(f"✅ pandas {pandas.__version__}")
except Exception as e:
    print(f"❌ pandas: {e}")

try:
    import openai
    print(f"✅ openai")
except Exception as e:
    print(f"❌ openai: {e}")

try:
    import schedule
    print(f"✅ schedule {schedule.__version__}")
except Exception as e:
    print(f"❌ schedule: {e}")

try:
    import yaml
    print(f"✅ pyyaml")
except Exception as e:
    print(f"❌ pyyaml: {e}")

try:
    import loguru
    print(f"✅ loguru")
except Exception as e:
    print(f"❌ loguru: {e}")

try:
    import requests
    print(f"✅ requests")
except Exception as e:
    print(f"❌ requests: {e}")

print("所有测试完成！")
