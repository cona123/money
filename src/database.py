"""
数据库模块 - SQLite 存储股票/ETF数据
"""
import sqlite3
from datetime import datetime, date
from pathlib import Path
from loguru import logger

from .config import DATA_DIR


DB_PATH = DATA_DIR / "stock_data.db"


def get_connection() -> sqlite3.Connection:
    """获取数据库连接"""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")  # 提高并发性能
    return conn


def init_database():
    """初始化数据库表结构"""
    conn = get_connection()
    cursor = conn.cursor()

    # 股票/ETF 基础信息表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS assets (
            code TEXT PRIMARY KEY,          -- 资产代码
            name TEXT NOT NULL,             -- 资产名称
            asset_type TEXT NOT NULL,       -- 类型: 'stock' 个股 / 'etf' 场内基金
            added_date TEXT NOT NULL,       -- 添加日期
            is_active INTEGER DEFAULT 1     -- 是否启用监控
        )
    """)

    # 每日快照表 (存储收盘数据或实时数据)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS daily_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL,             -- 资产代码
            date TEXT NOT NULL,             -- 日期 YYYY-MM-DD
            price REAL,                     -- 价格 (实时价或收盘价)
            open_price REAL,                -- 开盘价
            high_price REAL,                -- 最高价
            low_price REAL,                 -- 最低价
            pre_close REAL,                 -- 昨收价
            change_pct REAL,                -- 涨跌幅 (%)
            volume REAL,                    -- 成交量
            amount REAL,                    -- 成交额
            pe_ttm REAL,                    -- 滚动市盈率 (仅个股)
            pb REAL,                        -- 市净率 (仅个股)
            dividend_yield REAL,            -- 股息率 (%)
            turnover_rate REAL,             -- 换手率 (%)
            is_realtime INTEGER DEFAULT 0,  -- 是否为实时数据(盘中)
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (code) REFERENCES assets(code)
        )
    """)

    # 历史百分位表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS percentile_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL,
            date TEXT NOT NULL,
            pe_percentile REAL,             -- PE 历史百分位 (0~100)
            pb_percentile REAL,             -- PB 历史百分位
            dividend_yield_percentile REAL, -- 股息率历史百分位
            years INTEGER,                  -- 回溯年数
            FOREIGN KEY (code) REFERENCES assets(code)
        )
    """)

    # AI 分析结果表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS analysis_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL,
            date TEXT NOT NULL,
            price REAL,
            pe_percentile REAL,
            dividend_percentile REAL,
            ai_analysis TEXT,               -- AI 分析文本
            ai_score INTEGER,               -- AI 评分 1-10
            ai_model TEXT,                  -- 使用的 AI 模型
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)

    # 通知记录表 (用于防重复推送)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS notification_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL,
            signal_type TEXT NOT NULL,       -- 信号类型: 'pe_low' / 'div_high'
            message TEXT,
            sent_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)

    conn.commit()
    conn.close()
    logger.info(f"✅ 数据库初始化完成: {DB_PATH}")


def add_asset(code: str, name: str, asset_type: str):
    """添加监控资产"""
    conn = get_connection()
    today = date.today().isoformat()
    conn.execute(
        """INSERT OR REPLACE INTO assets (code, name, asset_type, added_date, is_active)
           VALUES (?, ?, ?, ?, 1)""",
        (code, name, asset_type, today),
    )
    conn.commit()
    conn.close()
    logger.info(f"📌 添加资产: [{code}] {name} ({asset_type})")


def deactivate_other_assets(active_codes: list[str]):
    """
    将不在 active_codes 列表中的资产设为非激活
    用于同步 watchlist 与数据库
    """
    if not active_codes:
        return
    conn = get_connection()
    placeholders = ",".join("?" for _ in active_codes)
    conn.execute(
        f"UPDATE assets SET is_active = 0 WHERE code NOT IN ({placeholders})",
        active_codes,
    )
    affected = conn.total_changes
    conn.commit()
    conn.close()
    if affected > 0:
        logger.info(f"🧹 已清理 {affected} 个不再监控的资产")


def get_all_active_assets() -> list:
    """获取所有激活的资产列表"""
    conn = get_connection()
    cursor = conn.execute(
        "SELECT code, name, asset_type FROM assets WHERE is_active = 1"
    )
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def save_snapshot(data: dict):
    """保存每日快照"""
    conn = get_connection()
    conn.execute(
        """INSERT INTO daily_snapshots
           (code, date, price, open_price, high_price, low_price,
            pre_close, change_pct, volume, amount,
            pe_ttm, pb, dividend_yield, turnover_rate, is_realtime)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            data["code"],
            data["date"],
            data.get("price"),
            data.get("open_price"),
            data.get("high_price"),
            data.get("low_price"),
            data.get("pre_close"),
            data.get("change_pct"),
            data.get("volume"),
            data.get("amount"),
            data.get("pe_ttm"),
            data.get("pb"),
            data.get("dividend_yield"),
            data.get("turnover_rate"),
            1 if data.get("is_realtime") else 0,
        ),
    )
    conn.commit()
    conn.close()


def get_historical_data(code: str, years: int = 5) -> list:
    """获取历史数据用于百分位计算"""
    conn = get_connection()
    cursor = conn.execute(
        """SELECT date, price, pe_ttm, pb, dividend_yield
           FROM daily_snapshots
           WHERE code = ? AND is_realtime = 0
           ORDER BY date ASC""",
        (code,),
    )
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def save_percentile(code: str, date_str: str, pe_percentile: float,
                    pb_percentile: float, div_percentile: float, years: int):
    """保存百分位数据"""
    conn = get_connection()
    conn.execute(
        """INSERT OR REPLACE INTO percentile_data
           (code, date, pe_percentile, pb_percentile,
            dividend_yield_percentile, years)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (code, date_str, pe_percentile, pb_percentile, div_percentile, years),
    )
    conn.commit()
    conn.close()


def get_latest_percentile(code: str) -> dict:
    """获取最新的百分位数据"""
    conn = get_connection()
    cursor = conn.execute(
        """SELECT * FROM percentile_data
           WHERE code = ?
           ORDER BY date DESC LIMIT 1""",
        (code,),
    )
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else {}


def save_analysis_result(code: str, date_str: str, price: float,
                         pe_percentile: float, div_percentile: float,
                         analysis: str, score: int, model: str):
    """保存 AI 分析结果"""
    conn = get_connection()
    conn.execute(
        """INSERT INTO analysis_results
           (code, date, price, pe_percentile, dividend_percentile,
            ai_analysis, ai_score, ai_model)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (code, date_str, price, pe_percentile, div_percentile,
         analysis, score, model),
    )
    conn.commit()
    conn.close()


def check_notification_cooldown(code: str, signal_type: str,
                                cooldown_hours: int = 24) -> bool:
    """检查是否在冷却期内，True=在冷却期（不推送）"""
    conn = get_connection()
    cursor = conn.execute(
        """SELECT COUNT(*) as cnt FROM notification_log
           WHERE code = ? AND signal_type = ?
           AND sent_at > datetime('now', 'localtime', ?)""",
        (code, signal_type, f'-{cooldown_hours} hours'),
    )
    row = cursor.fetchone()
    conn.close()
    return row["cnt"] > 0


def log_notification(code: str, signal_type: str, message: str):
    """记录通知日志"""
    conn = get_connection()
    conn.execute(
        "INSERT INTO notification_log (code, signal_type, message) VALUES (?, ?, ?)",
        (code, signal_type, message),
    )
    conn.commit()
    conn.close()


if __name__ == "__main__":
    # 测试数据库初始化
    init_database()
    print("数据库初始化完成！")
