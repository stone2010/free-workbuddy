# free-workbuddy

WorkBuddy 自动领取积分工具：**国内版**「签到 + 成长中心」全套自动领取，**国际版 WorkBuddy AI** 仅签到。由 Windows 计划任务静默运行，自带一个本地状态面板，随时看累计领了多少、今天领了多少、自动化是否正常。

核心领取逻辑来自 [88lin/workbuddy-auto-signin](https://github.com/88lin/workbuddy-auto-signin) 的 `signin.py`（原样引入，MIT 协议）。本项目在它之上做了：双账号同轮处理、本地统计（`stats.json`）、状态面板、一键注册计划任务。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/dashboard-dark.png">
  <img alt="状态面板预览" src="docs/dashboard-light.png">
</picture>

## 功能

- **双账号自动发现**：读取本机桌面端登录凭据，国内版跑「签到 + 成长中心全套」，国际版 AI 跑「签到」；已签到自动跳过，不重复请求
- **尽量多领**：签到、成长中心旅行礼物 / 任务接单与领奖 / 等级任务 / 新手礼包与补偿 / 活动页达标奖励 / 断登补登 / 连登兑换 / 盲盒 / 能量开 Buddy / 派 Buddy 旅行（国内版）
- **静默运行**：计划任务用 `pythonw.exe` 拉起，不弹窗；每天 12 次定时（00:05 起每 2 小时）+ 登录后 2 分钟补跑，关机或睡眠错过的会在恢复后自动补跑
- **本地统计**：每轮新领到的积分累加进 `stats.json`，只记结果，不记令牌
- **状态面板**：单文件 HTML（`status.html`，桌面同步一份），60 秒自动刷新，浅色 / 深色跟随系统；显示累计、今日、账号明细、最近一轮结果、运行记录与计划任务健康状态

## 工作原理

```
桌面端登录（凭据由客户端写入本机）
        │
        ▼
checkin_once.py ──► 只读凭据 ──► 国内版：签到 + 成长中心全套
        │                      └─► 国际版 AI：仅签到
        ├─► checkin.log    每轮文字结果（不含令牌）
        ├─► stats.json     累计 / 每日 / 每账号统计
        └─► status_page.py ──► status.html + 桌面「WorkBuddy自动领取统计.html」
```

## 环境要求

- Windows 10 / 11（计划任务与静默启动依赖 Windows；`checkin_once.py` 本身跨平台，macOS / Linux 可手动执行）
- Python 3.9+，只用标准库，无需安装任何第三方依赖（在 Python 3.10 / 3.13 上实测可用）
- 本机已安装并登录 WorkBuddy 桌面端（国内版和 / 或国际版）

## 快速开始

```powershell
git clone https://github.com/stone2010/free-workbuddy.git
cd free-workbuddy

# 1. 手动跑一轮，确认能读到凭据并正常领取
python checkin_once.py

# 2. 生成并打开状态面板
python status_page.py --open

# 3. 注册计划任务（只影响当前用户，无需管理员）
powershell -ExecutionPolicy Bypass -File .\install_task.ps1
```

`install_task.ps1` 常用参数：

```powershell
.\install_task.ps1 -EveryHours 4                      # 改成每 4 小时一次
.\install_task.ps1 -PythonPath "C:\Python311\pythonw.exe"
.\install_task.ps1 -Uninstall                         # 删除计划任务
```

不想用脚本，也可以在「任务计划程序」里手动创建：程序填 `pythonw.exe`，参数填 `"<项目路径>\checkin_once.py"`，起始位置填项目目录；触发器为每天 00:05 起每 2 小时一次 + 登录时延迟 2 分钟；勾选「错过计划开始时间后尽快运行任务」。

## 状态面板

- `status_page.py` 生成 `status.html`（项目目录）并复制一份到桌面 `WorkBuddy自动领取统计.html`；`checkin_once.py` 每轮结束会自动刷新
- 页面只读：数据来自本机 `stats.json` 和计划任务状态，不联网、不改设置
- 「当前状态」判定：计划任务缺失或被禁用、凭据丢失、任务退出码异常、最近一轮有失败项、超过 2.5 小时没跑过，都会给出对应提示（任务正在运行时的退出码 `267009` 不算失败）
- 随时手动刷新：`python status_page.py` 或 `python status_page.py --open`

## 目录结构

```
free-workbuddy/
├── checkin_once.py      # 入口：双账号领取 + 统计 + 刷新面板
├── status_page.py       # 生成只读状态面板（单文件 HTML）
├── signin.py            # 领取核心（来自 88lin/workbuddy-auto-signin，原样保留）
├── install_task.ps1     # 注册 / 卸载 Windows 计划任务
├── docs/                # README 预览图
├── LICENSE
└── README.md
```

运行后本地会多出以下文件（已在 `.gitignore` 中忽略，不会提交）：

```
accounts/        # signin.py 的运行锁与多账号凭据快照
checkin.log      # 每轮结果日志（超过 1MB 自动截断）
stats.json       # 累计统计
status.html      # 生成的状态面板
```

## 凭据与安全

- 只读取桌面端登录后写入的凭据文件（`~/.workbuddy/auth/` 或 `%LOCALAPPDATA%\CodeBuddyExtension\Data\Public\auth\`），不修改、不上传
- 日志、统计、面板中都不会出现令牌；`checkin.log` 只记录结果文字
- 除上游可选的 ServerChan 通知（默认不启用）外，网络请求只发往 WorkBuddy 官方接口

## 常见问题

**提示未找到已登录的账号**
先用桌面端登录一次（国内版或国际版均可），再执行 `python checkin_once.py`。国际版凭据文件名带 `-ai` 后缀，脚本会自动识别。

**签到或成长中心偶尔失败**
接口由桌面端逆向而来，官方改版就可能失效。看 `checkin.log` 或面板里的「最近结果」；上游有修复时，用最新版 `signin.py` 覆盖即可。

**面板显示「当前工作待确认」**
通常是电脑关机或睡眠导致距上次运行超过 2.5 小时。开机后计划任务会自动补跑，面板每 60 秒刷新，跑完即恢复。

**国内版弹出「购买积分」全屏页关不掉**
这是桌面端自己的内嵌页面，与脚本无关：点一下弹窗外的空白处，再按 `Esc` 即可关闭。

**想同时管理多个账号**
`checkin_once.py` 每轮只处理「当前登录的国内版 + 国际版」各一个。多账号请直接用上游自带的多账号命令：`python signin.py bind work`、`python signin.py accounts`、`python signin.py auto --account work`。

## 与上游的关系

- 核心领取逻辑 [`signin.py`](signin.py) 来自 [88lin/workbuddy-auto-signin](https://github.com/88lin/workbuddy-auto-signin)，MIT 协议，未做改动，方便随时同步上游修复
- 本项目新增：`checkin_once.py`（双账号调度与统计）、`status_page.py`（状态面板）、`install_task.ps1`（计划任务）、README
- 感谢 88lin 的逆向与持续维护

## 免责声明

仅供个人学习与自用，请遵守 WorkBuddy 的服务条款。因使用本脚本产生的任何后果由使用者自行承担。

## License

[MIT](LICENSE)
