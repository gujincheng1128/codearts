---
name: windows-desktop-automation
description: Windows 桌面自动化接入与操作规程。通过 CodeArts MCP 配置接入 Windows-MCP（屏幕截图、键鼠控制、窗口管理、系统操作），并规定安全开关、权限确认与操作留痕。适用于 GUI 自动化测试、批量桌面操作、桌面程序验证场景。
---

# windows-desktop-automation — Windows 桌面自动化

> 适配自 dsh-windows-mcp（DSH 的 Windows-MCP 桥接插件，带默认关闭的 Computer Use 开关）。本技能把同一能力落到 CodeArts 的 MCP 机制。

## 架构

```text
CodeArts Agent ⇄ MCP 客户端(.codearts\mcp 配置) ⇄ Windows-MCP 服务器 ⇄ Windows 桌面
```

上游 MCP 服务器：`CursorTouch/Windows-MCP`（GitHub 开源，Python 实现）。仓库地址为 github.com 斜杠 CursorTouch 斜杠 Windows-MCP。

## 接入步骤（首次）

1. **安装服务器**（锚定 G 盘，勿装 C 盘用户目录）：
   ```powershell
   # 从上述 GitHub 仓库克隆（HTTPS 方式）到本地
   git clone <仓库 HTTPS 地址> G:\ruanjian\tools\Windows-MCP
   # 按其 README 安装 Python 依赖（使用 G:\ruanjian\python-3.13 已装环境）
   ```
2. **注册到 CodeArts**：编辑 `C:\Users\Administrator\.codearts\mcp` 配置，添加 stdio 类型服务器，command 指向 G 盘的 python.exe 与服务器入口脚本，工作目录锚定安装目录
3. **自检**：激活后先调用只读工具（如截图、枚举窗口）验证链路

## 安全开关（对齐原插件设计）

- **Computer Use 默认关闭**：键鼠注入（click/type/hotkey）类操作默认不启用；只有用户明确要求"帮我操作桌面"时才使用
- **只读优先级**：能截图观察解决的不动鼠标；能键盘快捷键解决的不做精细拖拽
- **执行前确认**：会改变系统状态的操作（关闭窗口、删除文件、提交表单、安装卸载）先用 question 获得确认——与 preexec-safety-net 技能联动

## 操作规程

1. **先看后动**：每轮动作前 `mcp_screen_capture` 确认当前屏幕状态；动作后再次截图验证结果
2. **坐标留痕**：记录点击坐标与目标控件描述到回复中，出错可回溯
3. **失败降级**：GUI 点按失败 2 次即停，改走命令行/配置文件方案，并告知用户差异
4. **会话收尾**：自动化结束时恢复初始状态（关闭临时窗口、还原剪贴板）

## 边界与限制

- 未接入 Windows-MCP 服务器时，本技能仅提供接入规程，不承诺具备键鼠注入能力——能力以实际注册的 MCP 工具为准
- UAC 提权窗口、锁屏、全屏独占程序（游戏/视频）不自动处理，交人工确认
- 凭据输入（密码框、令牌）默认拒绝自动化，除非用户当场明确要求且范围最小化

## 数据红线联动

- 自动化产物（截图、日志、临时文件）一律写 G:/F: 盘项目目录
- 不要通过桌面自动化访问/粘贴凭据（密码框、令牌）——除非用户当场明确要求且范围最小化
- 远程/多显示器环境先确认目标屏幕，避免误操作主显示器
