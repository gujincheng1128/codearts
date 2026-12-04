---
name: preexec-safety-net
description: 预执行安全防护规程。在执行危险 Git / 文件系统 / 系统命令前进行拦截审查：识别破坏性命令、敏感文件访问与越界写入（尤其 C 盘红线），先经用户确认再放行。适用于任何将运行终端命令、批量改删文件或涉及敏感路径的操作。
---

# preexec-safety-net — 预执行安全防护

> 适配自 cc-safety-net（AI coding agent 预执行防护）。本技能是**规程**：在工具调用"将要运行"前审查，而不是事后补救。

## 触发时机

满足任一条件时，在执行前走本规程：

1. 命令含破坏性 Git 操作（见红线清单）
2. 批量删除 / 覆盖 / 移动文件（通配符、递归、`-Force`）
3. 路径涉及敏感区域：系统目录、用户凭据、密钥、`.env`、`%LocalAppData%`、`Path.home()`
4. **写入目标不在 G:/F: 盘选定目录内**（用户磁盘红线：绝不写 C 盘）
5. 修改权限、注册表、服务、计划任务

## 红线命令清单（必须先确认）

### Git
- `push --force` / `-f`（含 `--force-with-lease` 之外的强推）
- `reset --hard`、`checkout -- <file>`（丢弃工作区改动）
- `branch -D`、`push origin :<branch>` / `--delete`
- `clean -fd` / `-x`、`rebase`、`filter-branch`
- `cherry-pick`/`revert` 之外的改写历史的操作

### 文件系统
- `Remove-Item -Recurse -Force`、`rm -rf`、`del /s /q`
- 无明确路径的通配符删除：`*.log`、`tmp\*`
- `Move-Item` / `Copy-Item` 覆盖已有文件且未指定 `-NoClobber` 意图
- 清空文件（`Set-Content` 空串、`> file`）

### 系统边界
- 任何以 `C:\`、`C:\Users\...` 为写入目标的命令
- 环境变量持久化（`setx`）、注册表（`reg`）、`sc`、`schtasks`
- 读取凭据类文件：`id_rsa`、`.npmrc`、`.aws/`、浏览器 Cookie

## 执行流程

```text
识别待执行命令 → 对照红线清单分类（安全 / 边缘 / 红线）
→ 安全：直接执行
→ 边缘：执行并在回复中注明做了什么
→ 红线：用 question 工具列明"将执行的命令 + 影响范围 + 不可逆点"，获得明确确认后才执行
```

## 确认话术模板

> 将执行：`<命令>`
> 影响：`<波及的路径/分支/文件数>`
> 不可逆：`<是/否；不可逆时说明恢复手段>`
> 确认执行？

## 与磁盘红线的联动

- 任何产物（缓存/数据库/日志/输出）先检查目标路径是否锚定在 exe 所在目录、项目根或 G:/F: 选定目录
- 发现 `persist` 类代码使用 cwd、`%LocalAppData%`、`Path.home()` 时，主动指出并建议改为锚定路径
