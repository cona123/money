"""
定时调度模块 - 管理定时任务
"""
import time
import schedule
from datetime import datetime
from loguru import logger

from .config import config


def setup_schedule(job_func):
    """
    根据配置设置定时任务
    :param job_func: 要执行的任务函数 (无参数)
    """
    schedule_config = config.get("schedule", {})
    mode = schedule_config.get("mode", "daily")

    # 清除已有任务
    schedule.clear()

    if mode == "daily":
        times = schedule_config.get("time", ["09:35", "11:35", "13:05", "15:05"])
        for t in times:
            schedule.every().day.at(t).do(job_func)
            logger.info(f"⏰ 添加定时任务: 每天 {t}")
    elif mode == "interval":
        minutes = schedule_config.get("interval_minutes", 30)
        schedule.every(minutes).minutes.do(job_func)
        logger.info(f"⏰ 添加定时任务: 每 {minutes} 分钟")

    logger.info(f"⏰ 定时任务设置完成，共 {len(schedule.get_jobs())} 个任务")


def run_scheduler(job_func):
    """
    启动调度器（阻塞运行）
    :param job_func: 要执行的任务函数
    """
    setup_schedule(job_func)

    logger.info("🚀 调度器已启动，等待执行...")

    # 首次立即执行
    logger.info("🔄 首次执行...")
    job_func()

    while True:
        schedule.run_pending()
        time.sleep(30)  # 每30秒检查一次


if __name__ == "__main__":
    def test_job():
        print(f"[{datetime.now()}] 任务执行中...")

    setup_schedule(test_job)
    print(f"当前任务: {len(schedule.get_jobs())} 个")
    for job in schedule.get_jobs():
        print(f"  - {job}")
