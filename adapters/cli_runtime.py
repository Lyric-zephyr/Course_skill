"""Codex CLI 状态反馈、最终正文读取及超时清理。"""

import json
from pathlib import Path
from queue import Empty, Queue
import subprocess
import tempfile
import threading
import time

if __package__:
    from .task_progress import WAIT_NOTICE_INTERVAL
else:
    from task_progress import WAIT_NOTICE_INTERVAL


def generate_cli(backend, model, prompt, base_dir, timeout):
    with tempfile.TemporaryDirectory(prefix="course-skill-cli-") as work:
        final = Path(work) / "response.txt"
        command = [backend, "exec", "--model", model, "--sandbox", "read-only",
                   "--skip-git-repo-check", "--json", "--color", "never",
                   "--output-last-message", str(final), "-"]
        # 规则与资料已在调用前汇总，避免 CLI 再扫描整个仓库、重复加载技能。
        request = ("【执行边界】本次所需技能规则、参考正文及历史题干已附在下文，"
                   "无需重新读取项目文件或联网搜集同一份资料。历史登记、结构检查和导出由外部程序完成；"
                   "数学核验可在内存中进行。只返回任务要求的最终正文或 JSON，不附进度说明。\n\n" + prompt)
        with (Path(work) / "stderr.txt").open("w+", encoding="utf-8") as errors:
            process = subprocess.Popen(command, cwd=Path(base_dir), stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=errors, text=True,
                                       encoding="utf-8", errors="replace")
            events = Queue()

            def send_prompt():
                try:
                    process.stdin.write(request)
                    process.stdin.flush()
                except (OSError, ValueError):
                    pass  # 进程提前退出时，从退出码和错误输出报告原因。
                finally:
                    try:
                        process.stdin.close()
                    except OSError:
                        pass

            def receive():
                try:
                    for line in process.stdout:
                        events.put(line)
                finally:
                    events.put(None)

            sender = threading.Thread(target=send_prompt, daemon=True)
            reader = threading.Thread(target=receive, daemon=True)
            sender.start()
            reader.start()
            start = last_notice = time.monotonic()
            phase, failure = "等待 Codex 响应", ""
            print(f"[CLI] 已启动 Codex，调用模型：{model}；每 10 分钟更新一次等待状态。", flush=True)
            try:
                while True:
                    elapsed = time.monotonic() - start
                    if elapsed >= timeout:
                        raise RuntimeError(f"Codex 生成超过 {timeout} 秒，已停止本次调用；请稍后重试或换用 API。")
                    if time.monotonic() - last_notice >= WAIT_NOTICE_INTERVAL:
                        status = f"{phase} · 已等待 {int(elapsed) // 60} 分 {int(elapsed) % 60} 秒"
                        print("[ACTIVITY] " + status, flush=True)
                        print("[CLI] " + status, flush=True)
                        last_notice = time.monotonic()
                    try:
                        line = events.get(timeout=min(1, timeout - elapsed))
                    except Empty:
                        continue
                    if line is None:
                        process.wait(timeout=max(.01, timeout - (time.monotonic() - start)))
                        break
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(event, dict):
                        continue
                    kind = event.get("type")
                    item = event.get("item") or {}
                    if kind == "turn.started":
                        phase = "Codex 正在生成"
                    elif kind in ("item.started", "item.completed") and isinstance(item, dict):
                        phase = "Codex 正在核验计算" if item.get("type") in ("command_execution", "mcp_tool_call") else "Codex 正在整理正文"
                    elif kind in ("error", "turn.failed"):
                        error = event.get("error") or {}
                        failure = str(error.get("message", "") if isinstance(error, dict) else error) or str(event.get("message", ""))
                if process.returncode:
                    errors.seek(0)
                    detail = failure or errors.read()[-3000:].strip() or f"退出码 {process.returncode}"
                    raise RuntimeError("Codex 调用失败：" + detail)
                if not final.is_file() or not final.read_text(encoding="utf-8").strip():
                    raise RuntimeError("Codex 未返回最终正文，请查看登录、网络或模型配置后重试。")
                print("[CLI] 已收到 Codex 最终正文。", flush=True)
                return final.read_text(encoding="utf-8").strip()
            finally:
                # Windows 的 codex.cmd 会启动 Node 和 Codex；超时不能只结束外层命令。
                if process.poll() is None:
                    import psutil
                    try:
                        children = psutil.Process(process.pid).children(recursive=True)
                    except psutil.Error:
                        children = []
                    for child in reversed(children):
                        try:
                            child.kill()
                        except psutil.Error:
                            pass
                    process.kill()
                    process.wait(timeout=5)
                    psutil.wait_procs(children, timeout=3)
                sender.join(timeout=1)
                reader.join(timeout=1)
                process.stdout.close()
