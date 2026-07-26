# TicketAssistant

TicketAssistant 是一个运行于 Windows 10/11 的个人票务自动化辅助工具。
V1.0 优先适配 Bilibili 会员购电竞赛事页面，用于减少开售时的人工操作。

项目不会破解验证码、绕过登录或风控，也不会发起恶意高频请求。进入订单页后，
程序将停止自动操作，支付及最终下单确认必须由用户人工完成。

## 当前进度

前两个阶段已经完成：

- 建立项目目录、基础配置、依赖清单、日志模块和环境检查入口。
- 实现 Chromium 生命周期管理、页面创建、登录状态保存和自动加载。
- 提供首次人工登录入口；程序不会读取或填写账号密码。

Bilibili 页面检测、票档选择和 PyQt5 界面将在后续阶段依次实现。

## 环境要求

- Windows 10 或 Windows 11
- Python 3.10 或更高版本

安装 Python 时请勾选“Add Python to PATH”。

## 创建开发环境

在项目目录中打开 PowerShell，然后执行：

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m playwright install chromium
```

如果电脑中安装的是更高版本 Python，可将 `py -3.10` 替换为对应版本，
例如 `py -3.12`。

## 配置

编辑 `config.yaml`：

- `platform`：票务平台，当前为 `bilibili`
- `url`：实际赛事票务链接
- `session`：目标场次文字
- `tickets`：按优先级排列的票档
- `quantity`：购票数量
- `sale_time`：开售时间，格式为 `YYYY-MM-DD HH:MM:SS`

登录状态文件保存在本机的 `storage_state/` 目录，且已加入 `.gitignore`。该文件
包含 Cookie 和 localStorage，请勿提交或分享给他人。

## 基础环境验证

完成依赖安装后执行：

```powershell
python main.py
```

看到以下提示即表示项目结构、YAML 配置和日志目录工作正常：

```text
项目结构和基础配置有效。
```

运行日志保存在 `logs/ticket_assistant.log`。

## 首次人工登录

先在 `config.yaml` 的 `url` 中填写实际的 Bilibili 会员购票务链接，然后执行：

```powershell
python main.py --login
```

程序会打开 Chromium。请在浏览器窗口中手动完成登录，确认成功后回到终端按
Enter。登录状态将保存到本机的 `storage_state/bilibili.json`，后续创建浏览器
会话时会自动加载。

状态文件加载成功只代表 Cookie 和 localStorage 已恢复；平台仍可能因登录过期
要求重新登录。平台登录有效性检查将在 Bilibili 适配阶段处理。

如果 Chromium 尚未安装，请执行：

```powershell
python -m playwright install chromium
```

## 自动化测试

测试不会启动真实浏览器，也不会访问票务网站：

```powershell
python -m unittest discover -s tests -v
```

当前测试覆盖浏览器启动与关闭、状态恢复、损坏状态回退、链接校验、页面打开和
状态保存。

## 计划

1. 已完成：Playwright `BrowserManager` 和登录状态保存/恢复。
2. 第三阶段：实现 Bilibili 页面 DOM 开售检测。
3. 第四阶段：实现场次、票档和数量选择，并在订单页停止。
4. 第五阶段：实现 PyQt5 图形界面与实时日志展示。
