"""
配置文件加载模块
"""
import os
import yaml
from pathlib import Path
from loguru import logger


# 项目根目录
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config" / "config.yaml"
CONFIG_EXAMPLE_PATH = PROJECT_ROOT / "config" / "config.example.yaml"
WATCHLIST_PATH = PROJECT_ROOT / "config" / "watchlist.yaml"
DATA_DIR = PROJECT_ROOT / "data"
LOG_DIR = PROJECT_ROOT / "logs"


def load_config() -> dict:
    """加载主配置文件"""
    if not CONFIG_PATH.exists():
        if CONFIG_EXAMPLE_PATH.exists():
            logger.error(
                f"配置文件不存在！请复制 config.example.yaml 为 config.yaml 并填入配置。\n"
                f"执行: copy {CONFIG_EXAMPLE_PATH} {CONFIG_PATH}"
            )
        else:
            logger.error(f"配置文件 {CONFIG_PATH} 不存在！")
        raise FileNotFoundError(f"请先创建配置文件: {CONFIG_PATH}")

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    logger.info("✅ 配置文件加载成功")
    return config


def load_watchlist() -> dict:
    """
    加载持仓清单 (watchlist.yaml)
    返回: {"individual": [{"code": "000001", "name": "平安银行"}, ...],
           "etf": [{"code": "510050", "name": "上证50ETF"}, ...]}
    """
    if not WATCHLIST_PATH.exists():
        logger.warning(f"⚠️ 持仓清单 {WATCHLIST_PATH} 不存在，使用空的持仓列表")
        return {"individual": [], "etf": []}

    with open(WATCHLIST_PATH, "r", encoding="utf-8") as f:
        watchlist = yaml.safe_load(f)

    individual = watchlist.get("individual", []) or []
    etf = watchlist.get("etf", []) or []

    logger.info(f"📋 持仓清单加载成功: {len(individual)} 只个股 + {len(etf)} 只ETF")
    return {"individual": individual, "etf": etf}


def ensure_dirs():
    """确保数据目录和日志目录存在"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)


# 全局配置实例
config = load_config()
