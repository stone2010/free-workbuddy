#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WorkBuddy 自动额度领取（最大化版）—— 基于 88lin/workbuddy-auto-signin 的 signin.py。

每次运行：
  1. 国内版账号：查签到状态（未签才领） + 成长中心全套自动领取
     （旅行礼物 / 任务接单与领奖 / 等级任务 / 新手礼包与补偿 / 活动页达标奖励 /
       断登补登 / 连登兑换 / 盲盒 / 能量开 Buddy / 派 Buddy 旅行）；
  2. 国际版 WorkBuddy AI 账号：查签到状态（未签才领）—— 该版本成长中心接口结构不同，
     上游脚本未适配，只做签到；
  3. 每个账号结果追加写入同目录 checkin.log（只记结果，不记录任何令牌）；
  4. 领取到的积分数额写入同目录 stats.json，供桌面「WorkBuddy自动领取统计」查看。

由 Windows 计划任务触发：登录后一次 + 每 2 小时一次（每天 12 次）。
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SIGNIN_PY = os.path.join(BASE_DIR, "signin.py")
LOG_FILE = os.path.join(BASE_DIR, "checkin.log")
STATS_FILE = os.path.join(BASE_DIR, "stats.json")
MAX_LOG_BYTES = 1024 * 1024
KEEP_LINES = 300
KEEP_RUNS = 200


def _load_signin():
    spec = importlib.util.spec_from_file_location("workbuddy_signin", SIGNIN_PY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _log(message: str) -> None:
    line = "[%s] %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), message)
    try:
        if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > MAX_LOG_BYTES:
            with open(LOG_FILE, "r", encoding="utf-8", errors="replace") as fh:
                lines = fh.readlines()[-KEEP_LINES:]
            with open(LOG_FILE, "w", encoding="utf-8") as fh:
                fh.writelines(lines)
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line)
    except OSError:
        pass
    if sys.stdout is not None:
        try:
            print(line, end="")
        except Exception:
            pass


def _load_stats():
    try:
        with open(STATS_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and isinstance(data.get("days"), dict):
            data.setdefault("since", datetime.now().strftime("%Y-%m-%d"))
            data.setdefault("total_claimed", 0)
            data.setdefault("runs", [])
            return data
    except Exception:
        pass
    return {"since": datetime.now().strftime("%Y-%m-%d"), "total_claimed": 0,
            "days": {}, "runs": [], "last_run": None}


def _save_stats(data):
    try:
        tmp = STATS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, STATS_FILE)
    except OSError:
        pass


def _record_account(stats, label, metrics, message):
    """把单个账号本轮结果累加进 stats.json。"""
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    days = stats.setdefault("days", {})
    day = days.setdefault(today, {"total_claimed": 0, "accounts": {}})
    accounts = day.setdefault("accounts", {})
    entry = accounts.setdefault(label, {"checkin_claimed": 0, "growth_claimed": 0})

    checkin = int(metrics.get("checkin_claimed") or 0)
    growth = int(metrics.get("growth_claimed") or 0)
    gained = checkin + growth
    if gained:
        entry["checkin_claimed"] = int(entry.get("checkin_claimed") or 0) + checkin
        entry["growth_claimed"] = int(entry.get("growth_claimed") or 0) + growth
        day["total_claimed"] = int(day.get("total_claimed") or 0) + gained
        stats["total_claimed"] = int(stats.get("total_claimed") or 0) + gained

    if metrics.get("today_credit") is not None:
        entry["today_credit"] = int(metrics["today_credit"])
    if metrics.get("streak_days") is not None:
        entry["streak_days"] = int(metrics["streak_days"])
    if metrics.get("remaining_credits") is not None:
        entry["remaining_credits"] = int(metrics["remaining_credits"])
    if metrics.get("signed") is not None:
        entry["signed"] = bool(metrics["signed"])
    entry["last_result"] = metrics.get("result")
    entry["last_ok"] = bool(metrics.get("ok"))
    entry["last_time"] = now.strftime("%Y-%m-%d %H:%M:%S")
    entry["last_message"] = message


def _discover_targets(m):
    """返回 [(显示名, 凭据文件路径, 模式)]；只读探测，不修改任何凭据。

    模式 full = 签到 + 成长中心全套；checkin = 仅签到。
    """
    targets = []
    # 国内版：沿用上游 find_auth_file 的探测顺序（~/.workbuddy/auth 优先，其次 LOCALAPPDATA）
    os.environ.pop("WORKBUDDY_AUTH_FILE", None)
    try:
        cn_path, _ = m.find_auth_file()
    except Exception:
        cn_path = None
    if cn_path:
        targets.append(("国内版", cn_path, "full"))

    # 国际版 WorkBuddy AI：凭据文件名带 -ai 后缀，运行时密钥也由 AI 客户端持有
    home = os.path.expanduser("~")
    local = os.environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local")
    ai_candidates = [
        os.path.join(home, ".workbuddy", "auth", "workbuddy-desktop-ai.info"),
        os.path.join(local, m.AI_AUTH_BASENAME),
    ]
    for candidate in ai_candidates:
        if os.path.exists(candidate):
            targets.append(("国际版 AI", candidate, "checkin"))
            break
    return targets


def _pending_text(out):
    """把「待手动完成」的活动任务拼成一行，方便知道还能做哪些任务加分。"""
    rows = out.get("pending_activities") or []
    items = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = str(row.get("title") or row.get("task_code") or "?").strip()
        credit = row.get("reward_credit")
        items.append("%s（+%s）" % (title, credit) if credit else title)
    return "、".join(items[:8])


def _run_account(m, label, auth_file, mode):
    """执行单个账号，返回 (是否正常, 说明文本, 统计字段)。"""
    try:
        session = m.load_session_retry(auth_file)
        m._validate_session(session)
        session = m.resolve_session(session)
        headers = m.build_headers(session)
        endpoint = m.session_endpoint(session)
    except m.AuthError as exc:
        out = exc.output()
        return False, "读取登录凭据失败（%s）：%s" % (out.get("result", "AUTH_ERROR"), out.get("report", "")), {"result": out.get("result", "AUTH_ERROR")}
    except Exception as exc:
        return False, "读取登录凭据失败（%s）" % type(exc).__name__, {"result": "ERROR"}

    try:
        if mode == "full":
            code, out, _quiet = m.run_daily(headers, endpoint)
        else:
            code, out = m.run_auto(headers, endpoint)
            if out.get("remaining_credits") is None:
                try:
                    out["remaining_credits"] = m._fetch_remaining_credits(headers, endpoint)
                except Exception:
                    pass
    except m.AuthError as exc:
        out = exc.output()
        return False, "执行失败（%s）：%s" % (out.get("result", "AUTH_ERROR"), out.get("report", "")), {"result": out.get("result", "AUTH_ERROR")}
    except Exception as exc:
        return False, "执行异常（%s）" % type(exc).__name__, {"result": "ERROR"}

    result = out.get("result", "UNKNOWN")
    report = out.get("report", "")
    pieces = []
    if result == "ALREADY":
        pieces.append("签到检查：今日已签到，跳过")
    elif result == "CLAIMED":
        pieces.append("签到检查：今日未签到 → 已自动签到")
    elif result == "INACTIVE":
        pieces.append("签到检查：签到活动未开启")
    else:
        pieces.append("签到：%s" % report)

    if mode == "full":
        growth = out.get("growth")
        if growth:
            pieces.append("成长中心：%s" % growth)
        pending = _pending_text(out)
        if pending:
            pieces.append("待手动完成的任务：%s" % pending)

    tail = []
    gained = out.get("credits_gained")
    if gained:
        tail.append("本次共 +%s 积分" % gained)
    remaining = out.get("remaining_credits")
    if remaining is not None:
        tail.append("当前余额 %s 积分" % remaining)
    if tail:
        pieces.append("（%s）" % "，".join(tail))

    ok = code == 0 and not out.get("needs_attention")
    prefix = "" if ok else "⚠ "

    # 统计字段：只记录本轮真正新领到的积分（ALREADY 不重复计数）
    checkin_claimed = int(out.get("credit") or 0) if result == "CLAIMED" else 0
    growth_claimed = int(out.get("growth_credits") or 0) if mode == "full" else 0
    today_credit = out.get("today_credit")
    if today_credit is None and result == "CLAIMED":
        today_credit = checkin_claimed
    signed = True if result in ("ALREADY", "CLAIMED") else None
    metrics = {
        "result": result,
        "checkin_claimed": checkin_claimed,
        "growth_claimed": growth_claimed,
        "today_credit": today_credit,
        "streak_days": out.get("streak_days"),
        "remaining_credits": out.get("remaining_credits"),
        "signed": signed,
        "ok": ok,
    }
    return ok, prefix + "；".join(pieces), metrics


def main() -> int:
    if not os.path.isfile(SIGNIN_PY):
        _log("错误：缺少 signin.py，无法执行")
        return 2
    try:
        m = _load_signin()
    except Exception as exc:
        _log("错误：加载 signin.py 失败（%s）" % type(exc).__name__)
        return 2

    targets = _discover_targets(m)
    if not targets:
        _log("未找到已登录的 WorkBuddy 账号（国内版 / 国际版均无凭据文件），本轮跳过")
        return 1

    stats = _load_stats()
    overall_ok = True
    summaries = []
    with m._run_lock(m.RUN_LOCK_TIMEOUT) as acquired:
        if not acquired:
            _log("另一个签到进程正在运行，本轮跳过")
            return 0
        m._start_budget("auto", len(targets))
        total_state = m._budget_snapshot()
        for index, (label, auth_file, mode) in enumerate(targets):
            remaining = m._budget_left()
            if remaining < m.ACCOUNT_MIN_SLICE:
                _log("[%s] 时间预算不足，留到下一轮" % label)
                summaries.append("[%s] 时间预算不足，留到下一轮" % label)
                overall_ok = False
                break
            m._budget_slice(max(m.ACCOUNT_MIN_SLICE, remaining / (len(targets) - index)))
            try:
                ok, message, metrics = _run_account(m, label, auth_file, mode)
            finally:
                m._budget_restore(total_state)
            overall_ok = overall_ok and ok
            _log("[%s] %s" % (label, message))
            _record_account(stats, label, metrics, message)
            summaries.append("[%s] %s" % (label, message))

    now_text = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    stats["last_run"] = {"time": now_text, "ok": bool(overall_ok), "summary": " ｜ ".join(summaries)}
    runs = stats.setdefault("runs", [])
    runs.append({"time": now_text, "ok": bool(overall_ok)})
    if len(runs) > KEEP_RUNS:
        stats["runs"] = runs[-KEEP_RUNS:]
    _save_stats(stats)
    # 同步刷新现代化 HTML 状态面板（桌面「WorkBuddy自动领取统计.html」与目录内 status.html）
    try:
        import status_page
        status_page.generate()
    except Exception:
        pass
    return 0 if overall_ok else 1


if __name__ == "__main__":
    sys.exit(main())
