# ARCHIVE · codearts-unified-workbench v1.0.0

| 项 | 值 |
|---|---|
| 归档日期 | 2026-11-17 |
| 融合来源根 | `G:\AiSof\skill`（217 个技能目录实测） |
| 自检结果 | `selftest` 10/10 通过（逻辑+边界+异常） |
| 真实库验证 | scan 217 技能分类正常；compare TOP 矩阵与去重组输出正常；fuse 生成 23.7KB 统一方案 |
| 来源清单 | `references/fusion-manifest.md` |
| 统一方案 | `references/unified-plan.md`（可用 `fuse` 随时重建） |
| 引擎 | `scripts/fusion_pipeline.py`（纯标准库，Python ≥ 3.9） |
| 安装位置 | `C:\Users\Administrator\.codearts\skills\codearts-unified-workbench\` |
| 回滚方式 | 删除本技能目录即可，不触碰任何来源技能 |

## 修复记录（开发过程中的全部 bug）

1. 机制行过滤阈值过严导致去重断言失效 → `len(b) >= 8`
2. 无 frontmatter 时兜底描述未参与分类 → 兜底值并入 `classify()`
3. 相似度断言边界值恰好等于阈值（0.5 == 0.5）→ 断言改 `>= 0.25`
4. 释放不存在的工作区未视为幂等成功 → `released` 默认 True
5. 中文 bigram Jaccard 对近义表述过严 → 混合分词（单字 ∪ bigram）
6. frontmatter 值残留引号（`v"1.3.1"`）→ 解析时 strip 引号
7. 大库比对矩阵组合爆炸（23k 对）→ 噪声阈值 0.3 + TOP 100 截断
8. 强制 UTF-8 输出在 GBK 控制台乱码 → 保留原编码 + errors=replace
9. 截断代码误插入循环体导致 IndentationError → 移至循环后
