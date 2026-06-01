FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app

# 安装系统依赖（curl/ssl 等用于部分包编译或运行）
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       build-essential \
       libcurl4-openssl-dev \
       libssl-dev \
    && rm -rf /var/lib/apt/lists/*

# 复制依赖清单并安装（无 venv：依赖安装到全局 site-packages）
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r /app/requirements.txt

# 复制代码
COPY . /app

# 创建数据与日志目录
RUN mkdir -p /app/data /app/logs

# 默认不在容器内创建用户，保持简单；可按需添加非 root 用户

# 默认环境变量（可在运行时覆盖）
ENV NO_PROXY="eastmoney.com,push2.eastmoney.com,push2his.eastmoney.com"

# 默认执行单次检查；若需要调度，运行时加 --schedule
CMD ["python", "-m", "src.main"]
