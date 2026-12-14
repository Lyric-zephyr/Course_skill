"""父子进程共用的阶段进度消息；不根据等待时间虚构生成进度。"""

import math
from contextlib import contextmanager
import threading
import time


WAIT_NOTICE_INTERVAL = 600


@contextmanager
def waiting_activity(stage, prefix="[API]"):
    """阻塞等待期间定时报告状态，不额外请求 AI，也不虚构完成百分比。"""
    stopped = threading.Event()
    start = time.monotonic()

    def notify():
        while not stopped.wait(WAIT_NOTICE_INTERVAL):
            elapsed = int(time.monotonic() - start)
            status = f"{stage} · 已等待 {elapsed // 60} 分 {elapsed % 60} 秒"
            print("[ACTIVITY] " + status, flush=True)
            print(prefix + " " + status, flush=True)

    worker = threading.Thread(target=notify, daemon=True)
    worker.start()
    try:
        yield
    finally:
        stopped.set()
        worker.join(timeout=1)


def report_progress(percent, stage, log=None):
    message = f"[PROGRESS] {max(0, min(100, percent)):.2f} {stage}"
    if log is None:
        print(message, flush=True)
    else:
        log(message)


def parse_progress(line):
    parts = line.strip().split(" ", 2)
    if len(parts) != 3 or parts[0] != "[PROGRESS]":
        return None
    try:
        percent = float(parts[1])
    except ValueError:
        return None
    if not math.isfinite(percent) or not 0 <= percent <= 100:
        return None
    return percent, parts[2]
