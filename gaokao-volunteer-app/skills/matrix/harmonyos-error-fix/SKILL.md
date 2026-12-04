---
name: harmonyos-error-fix
version: 1.0.0
description: 鸿蒙编译报错修复技能（脚本解析+模型修复）
---

# 鸿蒙应用编译报错修复技能

## 核心流程

构建（HSP → HAP） → 解析报错 → 分批(100个) → 模型修复 → 应用修复 → 验证


## 职责划分

| 脚本负责           | 模型负责             |
|-------------------|----------------------|
| 执行构建命令（HSP → HAP） | 分析报错原因         |
| 解析日志提取报错     | 生成修复代码         |
| 分批处理(最多100个)   | 提供修改说明         |
| 准备上下文          |                      |

## 使用方法

### 第1步：构建并解析报错
```bash
node scripts/build_and_parse.js --project /path/to/project
```
输出：`outputs/errors.json`

### 第2步：准备模型修复上下文

```bash
node scripts/prepare_context.js --errors outputs/errors.json --batch 1
```
输出：`outputs/fix_context.md`

### 第3步：发送给模型修复
将`fix_context.md`内容发送给AI模型，获取修复方案

### 第4步：应用修复
根据模型输出的代码修改文件

### 第5步：重复处理下一批
```bash
node scripts/prepare_context.js --errors outputs/errors.json --batch 2
```

## 注意事项
1. 构建日志导出到文件，不直接输出
2. 每次最多处理100个报错
3. 修复前备份原文件
4. 每批修复后重新构建验证，注意**严禁使用内置的构建工具进行验证**，应重新使用`build_and_parse.js`脚本进行编译验证

