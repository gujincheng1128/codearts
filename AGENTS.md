# CodeArts 工作区规则（G:\CodeArts\gz）

本文件供 CodeArts / CodeArts Agent 在本工作目录启动时自动读取。

## 硬性规则：磁盘写入红线（用户指定，永久生效）

- **所有代码和数据都写在选定的目录下（G:/F: 盘），绝不往 C 盘写任何数据和代码。**
- 软件产物：缓存/数据库/日志/输出一律锚定到 exe 所在目录或项目根（参考 `persist.app_data_dir()` 模式），禁止使用 cwd、`%LocalAppData%`、`Path.home()` 等可能落在 C 盘的路径。
- 工具链例外仅限已装环境（如 `G:\ruanjian\python-3.13`），且不得把新数据写入 C 盘用户目录。

## 知识库（第二大脑）

- 知识库根目录：`F:\知识库`；总入口：`F:\知识库\00-INDEX.md`；完整规则：`F:\知识库\00-AGENTS.md`。

## 每日巡检协议（每天首次启动/首次会话时执行）

1. 读当日巡检报告：`F:\知识库\reports\<当日日期>\daily_check.md`；
   不存在时先执行 `& powershell -NoProfile -ExecutionPolicy Bypass -File "F:\知识库\tools\daily_check.ps1" -Software codearts` 再继续。
2. 复盘昨日记录：读 `reports\<昨日日期>\` 报告与 `_index\today_tasks.md` 未勾选任务。
3. 查漏补缺：对报告中的「待补缺项」逐项处置——能当场补的立即执行，不能的登记进任务清单。
4. 回流：把处置结论写入当日报告末尾「Agent 处置记录」小节，注明 CodeArts 与时间。

## 降级约定

- `F:\知识库` 不可访问时跳过巡检并提示用户，不得阻塞正常工作。
- 详细协议见 `F:\知识库\00-AGENTS.md`《每日巡检协议》章节。
