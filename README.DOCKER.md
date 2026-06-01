快速容器化说明

概述
- 将项目打包为 Docker 镜像可避免本地 venv/依赖差异。镜像内包含完整 Python 运行环境与已安装依赖，容器之间互不影响。

构建镜像

```bash
cd /home/cona/money
# 构建镜像
docker build -t stock-monitor:latest .
```

运行容器（临时单次执行）

```bash
docker run --rm -v $(pwd)/config:/app/config -v $(pwd)/data:/app/data -v $(pwd)/logs:/app/logs stock-monitor:latest
```

运行为长期服务（调度模式）

```bash
# 使用 docker run
docker run -d --name stock-monitor \
  -v $(pwd)/config:/app/config \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/logs:/app/logs \
  stock-monitor:latest python -m src.main --schedule

# 或使用 docker-compose
docker compose up -d
```

配置建议
- 推荐将 `config/config.yaml` 与 `config/watchlist.yaml` 挂载到容器内（如上示例），并在 `config.yaml` 中填写 Telegram / AI 的 API Key。
- 镜像内设置的 `NO_PROXY` 可在运行时通过 `-e NO_PROXY=...` 覆盖。

注意事项
- 容器中已经安装依赖，无需 venv；但仍需在宿主机准备 `config` 与 `data` 目录以便持久化。
- 若需要在镜像中运行非 root 用户或减小镜像体积，可基于 `python:3.12-slim` 进一步优化（已使用 slim 基础镜像）。
