#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 WorkBuddy 自动领取状态面板（只读查看）。

用法：
  python status_page.py            # 重新生成 status.html 与桌面 HTML
  python status_page.py --open     # 生成后用默认浏览器打开桌面 HTML

数据来源：同目录 stats.json（每次自动领取后由 checkin_once.py 写入）与 Windows 计划任务信息。
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import webbrowser
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATS_FILE = os.path.join(BASE_DIR, "stats.json")
HTML_FILE = os.path.join(BASE_DIR, "status.html")
DESKTOP_HTML = os.path.join(os.path.expanduser("~"), "Desktop", "WorkBuddy自动领取统计.html")
TASK_NAME = "WorkBuddyDailyCheckin"
SCHEDULE = ["00:05", "02:00", "04:00", "06:00", "08:00", "10:00", "12:00", "14:00",
            "16:00", "18:00", "20:00", "22:00"]


def _load_stats():
    try:
        with open(STATS_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {"since": datetime.now().strftime("%Y-%m-%d"), "total_claimed": 0,
            "days": {}, "runs": [], "last_run": None}


def _query_task():
    """读取计划任务状态（只读，隐藏窗口调用 PowerShell）；失败时返回 None。"""
    ps = (
        "$ErrorActionPreference='SilentlyContinue';"
        "$t=Get-ScheduledTask -TaskName '%s' -TaskPath '\\';"
        "if($t){$i=Get-ScheduledTaskInfo -TaskName '%s' -TaskPath '\\';"
        "[pscustomobject]@{exists=$true;state=[string]$t.State;last_result=[string]$i.LastTaskResult;"
        "last_run=$(if($i.LastRunTime){$i.LastRunTime.ToString('yyyy-MM-dd HH:mm:ss')}else{''});"
        "next_run=$(if($i.NextRunTime){$i.NextRunTime.ToString('yyyy-MM-dd HH:mm:ss')}else{''})}"
        "|ConvertTo-Json -Compress}else{'{\"exists\":false}'}"
    ) % (TASK_NAME, TASK_NAME)
    try:
        enc = base64.b64encode(ps.encode("utf-16le")).decode("ascii")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-WindowStyle", "Hidden", "-EncodedCommand", enc],
            capture_output=True, timeout=12, creationflags=flags,
        )
        text = proc.stdout.decode("utf-8", errors="replace").strip().lstrip("\ufeff")
        if not text:
            return None
        data = json.loads(text)
        if not isinstance(data, dict):
            return None
        # 267009 = SCHED_S_TASK_RUNNING（任务正在运行，面板在本轮领取结束前生成时会出现）
        # 267011 = SCHED_S_TASK_HAS_NOT_RUN（任务尚未运行过）
        # 两者都不是失败，归一化为 0，避免面板误报「工作异常」
        state = str(data.get("state") or "")
        last_result = str(data.get("last_result") or "")
        if state == "Running" or last_result == "267009":
            data["running"] = True
            data["last_result"] = "0"
        elif last_result == "267011":
            data["last_result"] = "0"
        return data
    except Exception:
        return None


def _auth_state():
    home = os.path.expanduser("~")
    local = os.environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local")
    cn = any(os.path.exists(p) for p in (
        os.path.join(home, ".workbuddy", "auth", "workbuddy-desktop.info"),
        os.path.join(local, "CodeBuddyExtension", "Data", "Public", "auth", "workbuddy-desktop.info"),
    ))
    ai = any(os.path.exists(p) for p in (
        os.path.join(home, ".workbuddy", "auth", "workbuddy-desktop-ai.info"),
        os.path.join(local, "CodeBuddyExtension", "Data", "Public", "auth", "workbuddy-desktop-ai.info"),
    ))
    return {"cn": bool(cn), "ai": bool(ai)}


def _payload():
    stats = _load_stats()
    task = _query_task()
    now = datetime.now()
    payload = {
        "generated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "today": now.strftime("%Y-%m-%d"),
        "since": stats.get("since") or now.strftime("%Y-%m-%d"),
        "total_claimed": int(stats.get("total_claimed") or 0),
        "days": stats.get("days") or {},
        "last_run": stats.get("last_run"),
        "runs": stats.get("runs") or [],
        "task": task,
        "auth": _auth_state(),
        "schedule": SCHEDULE,
    }
    return payload


def generate(open_browser: bool = False):
    payload = _payload()
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html = HTML_TEMPLATE.replace("__DATA__", data_json)
    for path in (HTML_FILE, DESKTOP_HTML):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(html)
            os.replace(tmp, path)
        except OSError:
            pass
    if open_browser:
        try:
            webbrowser.open("file:///" + DESKTOP_HTML.replace("\\", "/"))
        except Exception:
            pass
    return HTML_FILE


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>WorkBuddy 自动领取</title>
<style>
  :root {
    color-scheme: light dark;
    --bg: #f6f6f4;
    --surface: #ffffff;
    --surface-2: #fafaf8;
    --border: #e6e5e0;
    --line: #efeee9;
    --text: #1b1c1f;
    --text-2: #5d6068;
    --text-3: #8f929b;
    --ok: #16794a;
    --ok-bg: #ebf6ef;
    --warn: #9a5b06;
    --warn-bg: #fbf4e4;
    --err: #b3261e;
    --err-bg: #fbeeec;
    --radius: 14px;
    --shadow: 0 1px 2px rgba(20, 22, 26, .04), 0 0 0 1px rgba(20, 22, 26, .02);
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg: #111214;
      --surface: #191a1d;
      --surface-2: #1e1f23;
      --border: #2b2d33;
      --line: #23252a;
      --text: #ececef;
      --text-2: #a6aab3;
      --text-3: #6f737c;
      --ok: #5cc98f;
      --ok-bg: rgba(92, 201, 143, .12);
      --warn: #e2a94a;
      --warn-bg: rgba(226, 169, 74, .12);
      --err: #f07a72;
      --err-bg: rgba(240, 122, 114, .12);
      --shadow: none;
    }
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html { -webkit-text-size-adjust: 100%; }
  body {
    min-height: 100vh;
    background: var(--bg);
    color: var(--text);
    font-family: "Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI", "PingFang SC", "Helvetica Neue", Arial, sans-serif;
    font-size: 14px;
    line-height: 1.5;
    -webkit-font-smoothing: antialiased;
  }
  .page { max-width: 1060px; margin: 0 auto; padding: 36px 28px 48px; }

  /* 顶部 */
  .top { display: flex; align-items: flex-start; justify-content: space-between; gap: 20px; flex-wrap: wrap; margin-bottom: 22px; }
  h1 { font-size: 21px; font-weight: 650; letter-spacing: -.01em; }
  .sub { margin-top: 6px; font-size: 13px; color: var(--text-2); }
  .sub .sep { margin: 0 7px; color: var(--text-3); }
  .top-actions { display: flex; align-items: center; gap: 10px; }
  .status {
    display: inline-flex; align-items: center; gap: 7px;
    padding: 6px 12px; border-radius: 999px; font-size: 12.5px; font-weight: 500; white-space: nowrap;
  }
  .status.ok { color: var(--ok); background: var(--ok-bg); }
  .status.warn { color: var(--warn); background: var(--warn-bg); }
  .status.err { color: var(--err); background: var(--err-bg); }
  .sdot { width: 6px; height: 6px; border-radius: 50%; background: var(--text-3); flex: none; }
  .sdot.ok { background: var(--ok); }
  .sdot.warn { background: var(--warn); }
  .sdot.err { background: var(--err); }
  .status .sdot { background: currentColor; }
  .btn {
    padding: 7px 14px; border-radius: 8px; font: inherit; font-size: 13px; font-weight: 500;
    color: var(--text); background: var(--surface); border: 1px solid var(--border); cursor: pointer;
    transition: background .15s ease, border-color .15s ease;
  }
  .btn:hover { background: var(--surface-2); border-color: var(--text-3); }
  .btn:active { background: var(--line); }

  /* 通用面板 */
  .panel { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); box-shadow: var(--shadow); }

  /* 汇总 */
  .summary { display: grid; grid-template-columns: 1fr 1fr 1.12fr; margin-bottom: 30px; }
  .metric { padding: 22px 26px 24px; min-width: 0; }
  .metric + .metric { border-left: 1px solid var(--line); }
  .label { display: flex; align-items: baseline; gap: 8px; font-size: 12.5px; color: var(--text-3); }
  .label .date { font-size: 12px; opacity: .85; font-variant-numeric: tabular-nums; }
  .value { margin-top: 8px; display: flex; align-items: baseline; gap: 6px; }
  .value .num { font-size: 40px; line-height: 1.05; font-weight: 650; letter-spacing: -.03em; font-variant-numeric: tabular-nums; }
  .value .unit { font-size: 13px; color: var(--text-3); }
  .meta { margin-top: 9px; font-size: 12px; color: var(--text-3); line-height: 1.65; }
  .split { display: flex; flex-wrap: wrap; gap: 6px 16px; margin-top: 10px; }
  .tag { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--text-3); }
  .tag b { color: var(--text); font-weight: 600; font-variant-numeric: tabular-nums; }
  .tag i { width: 5px; height: 5px; border-radius: 50%; background: var(--text-3); }
  .tag.cn i { background: #3b82f6; }
  .tag.ai i { background: #8b5cf6; }
  .tag.growth i { background: #d97706; }
  .state { display: flex; align-items: center; gap: 9px; margin-top: 12px; }
  .state-text { font-size: 19px; font-weight: 650; letter-spacing: -.01em; }
  .state-text.ok { color: var(--ok); }
  .state-text.warn { color: var(--warn); }
  .state-text.err { color: var(--err); }
  .kv { margin-top: 12px; display: grid; gap: 5px; font-size: 12px; color: var(--text-2); }
  .kv div { display: flex; justify-content: space-between; gap: 12px; }
  .kv span:first-child { color: var(--text-3); flex: none; }
  .kv span:last-child { text-align: right; font-variant-numeric: tabular-nums; }

  /* 分区标题 */
  .sec-head { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; margin: 0 2px 12px; }
  .sec-head h2 { font-size: 13px; font-weight: 600; letter-spacing: .01em; }
  .sec-head span { font-size: 12px; color: var(--text-3); }

  /* 账号卡片 */
  .accounts { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 16px; align-items: stretch; }
  .account { padding: 20px 22px 18px; }
  .acc-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
  .acc-id { display: flex; align-items: center; gap: 12px; min-width: 0; }
  .acc-badge {
    width: 34px; height: 34px; border-radius: 9px; flex: none;
    display: flex; align-items: center; justify-content: center;
    font-size: 11px; font-weight: 650; letter-spacing: .02em;
    color: var(--text-2); background: var(--surface-2); border: 1px solid var(--border);
  }
  .acc-name { font-size: 14.5px; font-weight: 600; }
  .acc-desc { margin-top: 2px; font-size: 12px; color: var(--text-3); line-height: 1.5; }
  .sign { flex: none; font-size: 11.5px; font-weight: 500; padding: 4px 9px; border-radius: 999px; white-space: nowrap; }
  .sign.yes { color: var(--ok); background: var(--ok-bg); }
  .sign.no { color: var(--err); background: var(--err-bg); }
  .sign.na { color: var(--text-3); background: var(--surface-2); }
  .acc-grid { display: grid; grid-template-columns: repeat(4, 1fr); margin-top: 18px; padding-top: 16px; border-top: 1px solid var(--line); }
  .cell { padding: 0 14px; border-left: 1px solid var(--line); min-width: 0; }
  .cell:first-child { padding-left: 0; border-left: 0; }
  .cell .k { font-size: 11.5px; color: var(--text-3); white-space: nowrap; }
  .cell .v { margin-top: 5px; font-size: 21px; font-weight: 650; letter-spacing: -.02em; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .cell .v small { font-size: 11.5px; color: var(--text-3); font-weight: 400; letter-spacing: 0; margin-left: 3px; }
  .cell .s { margin-top: 3px; font-size: 11px; color: var(--text-3); line-height: 1.5; }
  .acc-msg { margin-top: 16px; padding-top: 12px; border-top: 1px solid var(--line); font-size: 12px; color: var(--text-2); line-height: 1.7; word-break: break-word; }
  .acc-msg .lbl { color: var(--text-3); margin-right: 8px; }

  /* 下方面板 */
  .lower { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; align-items: start; }
  .lower .panel { padding: 20px 22px; }
  .panel-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 12px; }
  .panel-title { font-size: 13px; font-weight: 600; }
  .panel-hint { font-size: 12px; color: var(--text-3); }
  .runs-detail { font-size: 13px; line-height: 1.8; color: var(--text-2); word-break: break-word; }
  .runs-detail .rt { margin-top: 12px; font-size: 12px; color: var(--text-3); }
  .runs-list { list-style: none; display: grid; max-height: 320px; overflow: auto; }
  .runs-list li { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 8px 0; font-size: 12.5px; border-top: 1px solid var(--line); }
  .runs-list li:first-child { border-top: 0; padding-top: 0; }
  .runs-list .tm { color: var(--text-2); font-variant-numeric: tabular-nums; }
  .runs-list .st { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--text-3); }
  .runs-list .st i { width: 5px; height: 5px; border-radius: 50%; background: currentColor; }
  .runs-list .st.ok { color: var(--ok); }
  .runs-list .st.bad { color: var(--err); }
  .runs-list::-webkit-scrollbar { width: 6px; }
  .runs-list::-webkit-scrollbar-thumb { background: var(--border); border-radius: 99px; }

  .foot {
    margin-top: 30px; padding-top: 16px; border-top: 1px solid var(--border);
    display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap;
    font-size: 12px; color: var(--text-3);
  }
  .empty { color: var(--text-3); font-size: 12.5px; }

  @media (max-width: 900px) {
    .summary { grid-template-columns: 1fr; }
    .metric + .metric { border-left: 0; border-top: 1px solid var(--line); }
    .accounts, .lower { grid-template-columns: 1fr; }
  }
  @media (max-width: 520px) {
    .page { padding: 26px 16px 36px; }
    .acc-grid { grid-template-columns: repeat(2, 1fr); row-gap: 14px; }
    .cell:nth-child(odd) { padding-left: 0; border-left: 0; }
  }
</style>
</head>
<body>
<main class="page">
  <header class="top">
    <div>
      <h1>WorkBuddy 自动领取</h1>
      <p class="sub">国内版 · 国际版 AI<span class="sep">/</span>每 2 小时自动检查<span class="sep">/</span>后台静默运行</p>
    </div>
    <div class="top-actions">
      <div id="statusPill" class="status"><span class="sdot"></span><span id="pillText">检测中</span></div>
      <button class="btn" onclick="location.reload()">刷新</button>
    </div>
  </header>

  <section class="panel summary">
    <div class="metric">
      <div class="label">累计自动领取</div>
      <div class="value"><span class="num" id="totalNum">0</span><span class="unit">积分</span></div>
      <div class="split" id="totalSplit"></div>
      <div class="meta" id="sinceMeta"></div>
    </div>
    <div class="metric">
      <div class="label">今日自动领取 <span class="date" id="todayChip">-</span></div>
      <div class="value"><span class="num" id="todayNum">0</span><span class="unit">积分</span></div>
      <div class="split" id="todaySplit"></div>
      <div class="meta" id="todayMeta"></div>
    </div>
    <div class="metric">
      <div class="label">当前状态</div>
      <div class="state"><span id="healthDot" class="sdot ok"></span><span id="healthText" class="state-text ok">检测中</span></div>
      <div class="meta" id="healthDetail"></div>
      <div class="kv" id="healthTimes"></div>
    </div>
  </section>

  <div class="sec-head"><h2>账号</h2><span>每轮同时检查两个账号：已签到跳过，未签到自动领取</span></div>
  <section class="accounts" id="accounts"></section>

  <section class="lower">
    <article class="panel">
      <div class="panel-head"><span class="panel-title">最近一轮结果</span></div>
      <div class="runs-detail" id="lastRunBox"></div>
    </article>
    <article class="panel">
      <div class="panel-head"><span class="panel-title">运行记录</span><span class="panel-hint" id="runsChip">-</span></div>
      <ul class="runs-list" id="runsList"></ul>
    </article>
  </section>

  <footer class="foot">
    <span>数据来自本机 stats.json 与 Windows 计划任务 · 只读查看，不联网、不改设置</span>
    <span>更新于 <span id="genAt">-</span></span>
  </footer>
</main>

<script>
const DATA = __DATA__;
const $ = (id) => document.getElementById(id);
const pad = (n) => String(n).padStart(2, "0");
const fmtDate = (d) => d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
const fmtDT = (d) => fmtDate(d) + " " + pad(d.getHours()) + ":" + pad(d.getMinutes()) + ":" + pad(d.getSeconds());
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const parseTime = (s) => { if (!s) return null; const d = new Date(String(s).replace(" ", "T")); return isNaN(d) ? null : d; };
const num = (n) => Number(n || 0).toLocaleString("zh-CN");

const now = new Date();
const todayKey = fmtDate(now);
const day = (DATA.days && DATA.days[todayKey]) || null;
const cn = (day && day.accounts && day.accounts["国内版"]) || null;
const ai = (day && day.accounts && day.accounts["国际版 AI"]) || null;

/* ---------- 累计 / 今日汇总 ---------- */
function sumAll() {
  let total = 0, checkin = 0, growth = 0, cnTotal = 0, aiTotal = 0;
  Object.keys(DATA.days || {}).forEach((k) => {
    const accs = (DATA.days[k] && DATA.days[k].accounts) || {};
    Object.keys(accs).forEach((name) => {
      const e = accs[name] || {};
      const c = Number(e.checkin_claimed || 0), g = Number(e.growth_claimed || 0);
      checkin += c; growth += g; total += c + g;
      if (name === "国内版") cnTotal += c + g; else aiTotal += c + g;
    });
  });
  return { total, checkin, growth, cnTotal, aiTotal };
}
const all = sumAll();
$("totalNum").textContent = num(Math.max(DATA.total_claimed || 0, all.total));
$("sinceMeta").textContent = "自 " + DATA.since + " 起 · 已运行 " + (DATA.runs || []).length + " 次";
$("totalSplit").innerHTML =
  '<span class="tag cn"><i></i>国内版 <b>' + num(all.cnTotal) + '</b></span>' +
  '<span class="tag ai"><i></i>国际版 AI <b>' + num(all.aiTotal) + '</b></span>' +
  '<span class="tag growth"><i></i>签到 <b>' + num(all.checkin) + '</b> · 成长中心 <b>' + num(all.growth) + '</b></span>';

const todayTotal = day ? Number(day.total_claimed || 0) : 0;
const cnToday = cn ? Number(cn.checkin_claimed || 0) + Number(cn.growth_claimed || 0) : 0;
const aiToday = ai ? Number(ai.checkin_claimed || 0) + Number(ai.growth_claimed || 0) : 0;
const todayCreditSum = (cn ? Number(cn.today_credit || 0) : 0) + (ai ? Number(ai.today_credit || 0) : 0);
$("todayChip").textContent = todayKey;
$("todayNum").textContent = num(todayTotal);
$("todaySplit").innerHTML =
  '<span class="tag cn"><i></i>国内版 <b>' + num(cnToday) + '</b></span>' +
  '<span class="tag ai"><i></i>国际版 AI <b>' + num(aiToday) + '</b></span>';
$("todayMeta").textContent = todayCreditSum > 0
  ? "今日到账合计 +" + num(todayCreditSum) + "（自动化新领 " + num(todayTotal) + "）"
  : (day ? "今日暂无签到到账记录" : "今日还没有运行记录，等待下一轮自动领取");

/* ---------- 状态判断 ---------- */
function nextScheduled(nowDate) {
  const times = DATA.schedule || [];
  for (const t of times) {
    const p = t.split(":").map(Number);
    const d = new Date(nowDate); d.setHours(p[0], p[1], 0, 0);
    if (d > nowDate) return d;
  }
  const p = (times[0] || "00:05").split(":").map(Number);
  const d = new Date(nowDate); d.setDate(d.getDate() + 1); d.setHours(p[0], p[1], 0, 0);
  return d;
}
function fmtAge(ms) {
  const m = Math.round(ms / 60000);
  if (m < 60) return m + " 分钟";
  const h = Math.floor(m / 60), r = m % 60;
  return r ? h + " 小时 " + r + " 分钟" : h + " 小时";
}
let statusLevel = "ok", statusText = "当前工作正常", statusDetail = "计划任务已启用 · 每 2 小时自动运行 · 登录后自动启动";
const task = DATA.task || null;
const auth = DATA.auth || {};
const last = DATA.last_run || null;
const OK_RESULTS = ["0", "267009", "267011"]; // 0=成功, 267009=正在运行, 267011=尚未运行过
if (task && task.exists === false) {
  statusLevel = "err"; statusText = "当前工作异常"; statusDetail = "未找到计划任务 WorkBuddyDailyCheckin，自动化未在运行";
} else if (task && task.state && task.state !== "Ready" && task.state !== "Running") {
  statusLevel = "err"; statusText = "当前工作异常"; statusDetail = "计划任务状态为 " + task.state + "，可能已被禁用";
} else if (!auth.cn && !auth.ai) {
  statusLevel = "err"; statusText = "当前工作异常"; statusDetail = "未找到 WorkBuddy 登录凭据，请重新登录桌面端";
} else if (task && task.last_result != null && OK_RESULTS.indexOf(String(task.last_result)) < 0) {
  statusLevel = "err"; statusText = "当前工作异常"; statusDetail = "最近一次计划任务运行失败（退出码 " + task.last_result + "），下一轮会自动重试";
} else if (!last) {
  statusLevel = "warn"; statusText = "等待首轮运行"; statusDetail = "计划任务已就绪，尚未产生运行记录";
} else if (last.ok === false) {
  statusLevel = "warn"; statusText = "当前工作有小异常"; statusDetail = "最近一轮有失败项，下一轮会自动重试";
} else {
  const lt = parseTime(last.time);
  if (lt && (now - lt) > 2.5 * 3600 * 1000) {
    statusLevel = "warn"; statusText = "当前工作待确认";
    statusDetail = "距上次运行已 " + fmtAge(now - lt) + "，若电脑曾关机/睡眠属正常，开机后会自动补跑";
  }
}
$("statusPill").className = "status " + statusLevel;
$("pillText").textContent = statusText;
$("healthDot").className = "sdot " + statusLevel;
$("healthText").className = "state-text " + statusLevel;
$("healthText").textContent = statusText;
$("healthDetail").textContent = statusDetail;

let nextRun = (task && task.next_run) ? parseTime(task.next_run) : nextScheduled(now);
// 面板数据是定时刷新的，若页面打开时已过旧的「下次运行」时间，按时间表重新推算
if (!nextRun || nextRun <= now) nextRun = nextScheduled(now);
const lastRunTime = (task && task.last_run) ? parseTime(task.last_run) : (last ? parseTime(last.time) : null);
const lastOk = last ? last.ok !== false : null;
$("healthTimes").innerHTML =
  '<div><span>上次运行</span><span>' + (lastRunTime ? fmtDT(lastRunTime) : "暂无") + (lastOk === null ? "" : (lastOk ? " · 成功" : " · 有失败")) + '</span></div>' +
  '<div><span>下次运行</span><span>' + (nextRun ? fmtDT(nextRun) : "未知") + '</span></div>' +
  '<div><span>计划任务</span><span>' + (task && task.exists ? "WorkBuddyDailyCheckin · " + esc(task.state) : (task ? "未找到" : "未读取到")) + '</span></div>';

/* ---------- 账号卡片 ---------- */
function accCard(opts) {
  const e = opts.entry;
  const cls = opts.cls;
  let signCls = "na", signTxt = "今日暂无记录";
  if (e) {
    if (e.signed === true) { signCls = "yes"; signTxt = "今日已签到"; }
    else if (e.signed === false) { signCls = "no"; signTxt = "今日未签到"; }
    else { signCls = "na"; signTxt = "签到状态未知"; }
  }
  const streak = (e && e.streak_days != null) ? num(e.streak_days) + '<small>天</small>' : '—';
  const todayCredit = (e && e.today_credit != null) ? "+" + num(e.today_credit) : '—';
  const claimed = e ? num(Number(e.checkin_claimed || 0) + Number(e.growth_claimed || 0)) : '0';
  const balance = (e && e.remaining_credits != null) ? num(e.remaining_credits) : '—';
  const sub = e
    ? "签到 " + num(e.checkin_claimed || 0) + " · 成长 " + num(e.growth_claimed || 0)
    : "等待下一轮运行";
  const msg = e && e.last_message ? esc(e.last_message) : "今日还没有该账号的运行记录";
  return '<article class="panel account">' +
    '<div class="acc-head">' +
      '<div class="acc-id"><div class="acc-badge ' + cls + '">' + opts.badge + '</div>' +
      '<div><div class="acc-name">' + opts.name + '</div><div class="acc-desc">' + opts.desc + '</div></div></div>' +
      '<span class="sign ' + signCls + '">' + signTxt + '</span>' +
    '</div>' +
    '<div class="acc-grid">' +
      '<div class="cell"><div class="k">连续签到</div><div class="v">' + streak + '</div></div>' +
      '<div class="cell"><div class="k">今日到账</div><div class="v">' + todayCredit + '<small>积分</small></div></div>' +
      '<div class="cell"><div class="k">今日自动领取</div><div class="v">' + claimed + '<small>积分</small></div><div class="s">' + sub + '</div></div>' +
      '<div class="cell"><div class="k">当前余额</div><div class="v">' + balance + '<small>积分</small></div></div>' +
    '</div>' +
    '<div class="acc-msg"><span class="lbl">最近结果</span>' + msg + '</div>' +
  '</article>';
}
$("accounts").innerHTML =
  accCard({ entry: cn, cls: "cn", badge: "CN", name: "国内版 WorkBuddy", desc: "签到 + 成长中心全套（旅行 / 任务 / 盲盒 / 连登兑换等）" }) +
  accCard({ entry: ai, cls: "ai", badge: "AI", name: "国际版 WorkBuddy AI", desc: "每日签到（该版本成长中心接口不同，仅签到）" });

/* ---------- 最近一轮 & 运行记录 ---------- */
if (last && last.summary) {
  $("lastRunBox").innerHTML = esc(last.summary) +
    '<div class="rt">运行时间：' + esc(last.time || "-") + ' · 结果：' + (last.ok === false ? '<span style="color:var(--warn)">有失败项，将自动重试</span>' : '<span style="color:var(--ok)">全部成功</span>') + '</div>';
} else {
  $("lastRunBox").innerHTML = '<span class="empty">暂无运行记录</span>';
}
const runs = (DATA.runs || []).slice(-12).reverse();
const okCount = runs.filter((r) => r.ok !== false).length;
$("runsChip").textContent = "最近 " + runs.length + " 次 · 成功 " + okCount + " 次";
if (!runs.length) {
  $("runsList").innerHTML = '<li><span class="empty">暂无运行记录</span></li>';
} else {
  $("runsList").innerHTML = runs.map((r) => {
    const ok = r.ok !== false;
    return '<li><span class="tm">' + esc(r.time || "-") + '</span>' +
      '<span class="st ' + (ok ? "ok" : "bad") + '"><i></i>' + (ok ? "成功" : "有失败") + '</span></li>';
  }).join("");
}
$("genAt").textContent = DATA.generated_at || "-";

setTimeout(() => location.reload(), 60000);
</script>
</body>
</html>
"""


if __name__ == "__main__":
    generate(open_browser="--open" in sys.argv[1:])
    print("已生成：", HTML_FILE)
    print("桌面版：", DESKTOP_HTML)
