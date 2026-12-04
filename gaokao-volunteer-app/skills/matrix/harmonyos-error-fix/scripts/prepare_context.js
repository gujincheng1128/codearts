/**
 * 准备模型修复上下文
 */

const fs = require('fs');
const path = require('path');

const CONFIG = {
    batchSize: 10,
    kbPath: 'references/error-knowledge.json',
    outputDir: 'outputs'
};

// 加载知识库
function loadKB(kbPath) {
    if (!fs.existsSync(kbPath)) return [];
    return JSON.parse(fs.readFileSync(kbPath, 'utf-8'));
}

// 匹配知识库
function matchKB(issue, kb) {
    if (!issue.code) return null;

    for (const cat of kb) {
        for (const item of cat.contents) {
            if (item.error_code === issue.code) {
                return { ...item, matchType: 'exact', confidence: 1.0 };
            }
            if (issue.message.includes(item.error_type)) {
                return { ...item, matchType: 'message', confidence: 0.7 };
            }
        }
    }
    return null;
}

// 主函数
async function main(errorFile, batchNum) {
    const errorData = JSON.parse(fs.readFileSync(errorFile, 'utf-8'));
    const allIssues = errorData.issues;

    const start = (batchNum - 1) * CONFIG.batchSize;
    const end = Math.min(start + CONFIG.batchSize, allIssues.length);
    const batchIssues = allIssues.slice(start, end);

    if (batchIssues.length === 0) {
        console.log('[INFO] 没有更多报错需要处理');
        return;
    }

    const kb = loadKB(CONFIG.kbPath);

    let context = `# 鸿蒙编译报错修复（第 ${batchNum} 批）

## 批次信息
| 项目 | 值 |
|------|-----|
| 当前批次 | ${batchNum} |
| 本批数量 | ${batchIssues.length} |
| 总数量 | ${allIssues.length} |
| 范围 | #${start + 1} - #${end} |

## 任务说明
请分析以下报错/WARN，为每个问题提供具体的代码修复方案。

## 输出格式
\`\`\`json
[
  {
    "issueId": 1,
    "issueGlobalId": "ISSUE_00001",
    "severity": "ERROR",
    "errorCode": "10605008",
    "file": "entry/src/main/ets/utils/test.ets",
    "line": 25,
    "action": "modify",
    "originalCode": "let data: any = {}",
    "fixedCode": "let data: Record<string, unknown> = {}",
    "explanation": "ArkTS不允许使用any类型，改用Record<string, unknown>"
  }
]
\`\`\`

---

## 问题列表

`;

    let matchedCount = 0;
    const byFile = {};

    for (const issue of batchIssues) {
        const kbMatch = matchKB(issue, kb);
        if (kbMatch) matchedCount++;

        // 按文件分组统计
        if (issue.file) {
            byFile[issue.file] = (byFile[issue.file] || 0) + 1;
        }

        context += `### ${issue.severity} #${issue.id} (${issue.globalId})

**错误代码:** \`${issue.code || '未知'}\`

**类型:** ${issue.type}

**消息:**
\`\`\`
${issue.message}
\`\`\`

**文件:** ${issue.file || '未知'} ${issue.line ? `第 ${issue.line} 行` : ''}${issue.column ? ` 第 ${issue.column} 列` : ''}

**知识库匹配:** ${kbMatch ? '✅' : '❌'}
${kbMatch ? `
**原因:** ${kbMatch.error_reason}
**建议:** ${kbMatch.error_suggestion}
` : ''}

---

`;
    }

    // 添加文件分组统计
    context += `## 按文件分组
| 文件 | 问题数 |
|------|--------|
${Object.entries(byFile).map(([f, c]) => `| ${f} | ${c} |`).join('\n')}

## 汇总
- 本批总数: ${batchIssues.length}
- ERROR: ${batchIssues.filter(i => i.severity === 'ERROR').length}
- WARN: ${batchIssues.filter(i => i.severity === 'WARN').length}
- 知识库匹配: ${matchedCount}

## 请提供修复方案（JSON数组）
`;

    const projectPath = path.dirname(path.dirname(errorFile));
    const contextFile = path.join(projectPath, CONFIG.outputDir, 'fix_context.md');
    fs.writeFileSync(contextFile, context);

    console.log(`[CONTEXT] 已生成: ${contextFile}`);
    console.log(`[CONTEXT] 大小: ${(Buffer.byteLength(context, 'utf8') / 1024).toFixed(2)} KB`);

    const totalBatches = Math.ceil(allIssues.length / CONFIG.batchSize);
    console.log(`[INFO] 批次进度: ${batchNum}/${totalBatches}`);
    if (batchNum < totalBatches) {
        console.log(`[INFO] 下一批: --batch ${batchNum + 1}`);
    }
}

const args = process.argv.slice(2);
const errorFile = args.find((_, i) => args[i-1] === '--errors');
const batchNum = parseInt(args.find((_, i) => args[i-1] === '--batch')) || 1;

if (!errorFile) {
    console.error('请提供: --errors <path>');
    process.exit(1);
}

main(errorFile, batchNum).catch(console.error);