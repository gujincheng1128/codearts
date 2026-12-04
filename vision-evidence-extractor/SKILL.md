---
name: vision-evidence-extractor
description: 视觉取证与结构化提取。对截图、UI 图、报错图、图表、文档扫描件进行 OCR、版面分析、语义解读，产出可核验的结构化 JSON 证据。适用于从图片中提取文字/表格/布局/图表数据并作为后续任务的依据。
---

# vision-evidence-extractor — 视觉取证与结构化提取

> 适配自 modlens（视觉插件：贴图 → 结构化 JSON 证据）。本技能基于 CodeArts 内建 `read_image` 工具（视觉模型详细描述）实现同等工作流。

## 核心流程

```text
图片路径 → read_image（带聚焦问题）→ 二次定向提问 → 结构化 JSON 证据 → 人工可核验
```

### 第一步：全景读取
用 `read_image` 读整图，不带或带宽泛问题，拿到全局描述（内容、布局、颜色、图表类型）。

### 第二步：定向取证
同一图片**再次调用** `read_image` 并带 `question` 聚焦追问，例如：
- `"表格中的完整数值是多少？按行列列出"`
- `"报错堆栈的完整文本是什么？逐行转录"`
- `"页面上有哪些按钮？各自的文案与位置"`

聚焦问题显著提高 OCR 与数值精度——全景一次、定向一次是标准节奏。

### 第三步：结构化输出
把证据整理为固定 schema 的 JSON（按图片类型选用）：

```json
// 报错截图
{"type":"error","app":"","error_text":"逐行转录","stack_frames":[],"timestamp":"","actionable_hints":[]}

// UI / 表单
{"type":"ui","fields":[{"label":"","value":"","widget":""}],"buttons":[],"layout_issues":[]}

// 图表
{"type":"chart","chart_type":"bar/line/pie","axes":{"x":"","y":""},"series":[{"name":"","points":[]}],"annotations":[]}

// 文档扫描
{"type":"document","title":"","sections":[{"heading":"","body":""}],"tables":[[ "..." ]]}
```

## 使用规范

1. **转录保真**：文字/数字必须逐字转录，不做"看起来的合理改写"；不确定的字段标 `null` 并加 `"uncertain": true`
2. **证据留痕**：报告结论时注明来源图片路径与聚焦问题，便于回查
3. **禁止脑补**：视觉模型可能把相似字形认错（0/O、1/l、全半角），关键数值（金额、坐标、版本号）需二次定向确认或与代码/文件交叉核对
4. **本地文件优先**：图片先落盘到项目目录（G/F 盘）再读，截图工具输出路径锚定项目根

## 异常处理

- 图片读取失败（损坏/不支持的格式）：如实告知用户并请求重新提供，不基于残缺信息臆测
- 二次定向确认后仍不确定的字段：标 `null` 并在报告中列为"需人工核对项"，不进入结论链
- OCR 大段文本质量差（低分辨率/艺术字）：说明置信度，建议用户提供原始文本源替代

## 典型场景

- 用户发报错截图 → 转录 error_text + stack_frames → 直接定位代码
- 设计稿/参考 UI → fields + layout_issues → 前端还原
- 数据图表 → series.points → 生成对比分析或复现绘图脚本
- 扫描文档/照片表格 → tables → 导出 CSV / 写入知识库
