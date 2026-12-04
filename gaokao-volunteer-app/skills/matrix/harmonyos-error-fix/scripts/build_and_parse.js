/**
 * 构建并解析报错（HSP -> HAP，显式传 DEVECO_SDK_HOME）
 */

const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');
const os = require('os');

// 自动检测平台，选择正确的 node 可执行文件名
const isWindows = process.platform === 'win32';
const nodeExe = isWindows ? 'node.exe' : 'node';

const CONFIG = {
    nodePath: nodeExe,
    hvigorPath: process.env.HVIGOR_PATH || '/Applications/DevEco-Studio.app/Contents/tools/hvigor/bin/hvigorw.js',
    devecoSdkHome: process.env.DEVECO_SDK_HOME || '/Applications/DevEco-Studio.app/Contents/sdk',
    sdkFsPatchPath: path.join(__dirname, 'sdk_fs_patch.js'),
    outputDir: 'outputs',
    batchSize: 10
};

/**
 * 清理ANSI颜色代码（增强版）
 */
function cleanAnsi(text) {
    return text
        .replace(/\x1b\[\d+m/g, '')
        .replace(/\x1b\[\d+;\d+m/g, '')
        .replace(/\[\d+m/g, '')
        .replace(/\[\d+;\d+m/g, '')
        .replace(/\u001b\[\d+m/g, '');
}

/**
 * 解析报错
 */
function parseErrors(logContent) {
    const errors = [];
    const warns = [];

    const cleanLog = cleanAnsi(logContent);
    const lines = cleanLog.split('\n');

    console.log('[DEBUG] 清理后的日志前10行:');
    lines.slice(0, 10).forEach((l, i) => console.log(`  ${i}: ${l.substring(0, 120)}`));

    let i = 0;
    while (i < lines.length) {
        const line = lines[i];

        const errorMatch = line.match(/^(\d+)\s+ERROR:\s*(\d+)\s+(.+)/);
        if (errorMatch) {
            const error = {
                code: errorMatch[2],
                type: errorMatch[3].trim(),
                message: '',
                file: null,
                line: null,
                column: null,
                severity: 'ERROR',
                priority: 1
            };

            if (lines[i + 1]?.includes('Error Message:')) {
                const msgLine = lines[i + 1];
                error.message = msgLine.replace('Error Message:', '').trim();

                const fileMatch = error.message.match(/At\s+File:\s*((?:[A-Za-z]:[\\/]|\/)[^\s:]+):(\d+):(\d+)/i);
                if (fileMatch) {
                    error.file = fileMatch[1];
                    error.line = parseInt(fileMatch[2], 10);
                    error.column = parseInt(fileMatch[3], 10);
                }
            }

            errors.push(error);
            i += 2;
            continue;
        }

        const arktsErrorMatch = line.match(/ArkTS:ERROR\s+File:\s*((?:[A-Za-z]:[\\/]|\/)[^\s:]+):(\d+):(\d+)/i);
        if (arktsErrorMatch) {
            const error = {
                code: null,
                type: 'ArkTS Error',
                message: '',
                file: arktsErrorMatch[1],
                line: parseInt(arktsErrorMatch[2], 10),
                column: parseInt(arktsErrorMatch[3], 10),
                severity: 'ERROR',
                priority: 1
            };

            let j = i + 1;
            while (j < lines.length && j < i + 10) {
                const nextLine = lines[j];
                const codeMatch = nextLine.match(/ERROR\s+Code:\s*(\d+)/i);
                if (codeMatch) {
                    error.code = codeMatch[1];
                }
                if (nextLine.includes('Error Message:')) {
                    error.message = nextLine.replace('Error Message:', '').trim();
                }
                if (nextLine.trim() === '' || nextLine.includes('COMPILE RESULT')) {
                    break;
                }
                j++;
            }

            errors.push(error);
            i = j;
            continue;
        }

        const warnMatch = line.match(/^(\d+)\s+WARN:/);
        if (warnMatch) {
            const fileMatch = line.match(/ArkTS:WARN\s+File:\s*((?:[A-Za-z]:[\\/]|\/)[^\s:]+):(\d+):(\d+)/i);

            const warn = {
                code: null,
                type: 'ArkTS Warning',
                message: '',
                file: null,
                line: null,
                column: null,
                severity: 'WARN',
                priority: 3
            };

            if (fileMatch) {
                warn.file = fileMatch[1];
                warn.line = parseInt(fileMatch[2], 10);
                warn.column = parseInt(fileMatch[3], 10);
            }

            if (lines[i + 1]) {
                warn.message = lines[i + 1].trim();
            }

            if ((warn.message || '').includes('has been deprecated')) {
                warn.code = 'DEPRECATED';
                warn.type = 'Deprecation Warning';
            }

            warns.push(warn);
            i += 2;
            continue;
        }

        // 独立匹配 ArkTS:WARN（macOS 日志格式，行首无序号）
        const arktsWarnMatch = line.match(/ArkTS:WARN\s+File:\s*((?:[A-Za-z]:[\\/]|\/)[^\s:]+):(\d+):(\d+)/i);
        if (arktsWarnMatch) {
            const warn = {
                code: null,
                type: 'ArkTS Warning',
                message: '',
                file: arktsWarnMatch[1],
                line: parseInt(arktsWarnMatch[2], 10),
                column: parseInt(arktsWarnMatch[3], 10),
                severity: 'WARN',
                priority: 3
            };

            if (lines[i + 1]) {
                const nextLine = lines[i + 1].trim();
                if (nextLine && !nextLine.startsWith('WARN:') && !nextLine.includes('ArkTS:')) {
                    warn.message = nextLine;
                }
            }

            if ((warn.message || '').includes('has been deprecated')) {
                warn.code = 'DEPRECATED';
                warn.type = 'Deprecation Warning';
            }

            warns.push(warn);
            i += 2;
            continue;
        }

        i++;
    }

    const allIssues = [...errors, ...warns];

    const seen = new Set();
    const uniqueIssues = [];
    for (const issue of allIssues) {
        const key = `${issue.code}-${issue.file}-${issue.line}-${(issue.message || '').substring(0, 50)}`;
        if (!seen.has(key)) {
            seen.add(key);
            uniqueIssues.push(issue);
        }
    }

    uniqueIssues.sort((a, b) => {
        if (a.severity !== b.severity) return a.severity === 'ERROR' ? -1 : 1;
        if (a.file && !b.file) return -1;
        if (!a.file && b.file) return 1;
        return 0;
    });

    uniqueIssues.forEach((issue, idx) => {
        issue.id = idx + 1;
        issue.globalId = `ISSUE_${String(idx + 1).padStart(5, '0')}`;
    });

    return { issues: uniqueIssues, errorCount: errors.length, warnCount: warns.length };
}

/**
 * 执行单次构建
 */
async function runOneBuild({ projectPath, args, logFile, stepName }) {
    return new Promise((resolve) => {
        console.log(`[BUILD] 开始 ${stepName}...`);
        console.log(`[BUILD] CWD: ${projectPath}`);
        console.log(`[BUILD] DEVECO_SDK_HOME: ${CONFIG.devecoSdkHome}`);

        // 构建 NODE_OPTIONS：注入 sdk_fs_patch.js 以绕过 macOS .app 包写保护
        const existingNodeOpts = process.env.NODE_OPTIONS || '';
        const patchRequire = `--require "${CONFIG.sdkFsPatchPath}"`;
        const nodeOptions = existingNodeOpts
            ? `${existingNodeOpts} ${patchRequire}`
            : patchRequire;

        const proc = spawn(
            CONFIG.nodePath,
            [CONFIG.hvigorPath, ...args],
            {
                cwd: projectPath,
                shell: false,
                env: {
                    ...process.env,
                    DEVECO_SDK_HOME: CONFIG.devecoSdkHome,
                    NODE_OPTIONS: nodeOptions
                }
            }
        );

        const logStream = fs.createWriteStream(logFile, { encoding: 'utf-8' });

        proc.stdout.on('data', (d) => logStream.write(d));
        proc.stderr.on('data', (d) => logStream.write(d));

        proc.on('close', async (code) => {
            logStream.end();
            await new Promise(r => logStream.on('finish', r));
            console.log(`[BUILD] ${stepName} 完成，退出码: ${code}`);
            resolve({ success: code === 0, code, logFile });
        });

        proc.on('error', async (err) => {
            logStream.write(`\n[SPAWN_ERROR] ${String(err)}\n`);
            logStream.end();
            await new Promise(r => logStream.on('finish', r));
            resolve({ success: false, code: -1, logFile, error: String(err) });
        });
    });
}

/**
 * 检测项目中是否存在 HSP 模块
 */
function hasHspModules(projectPath) {
    try {
        const buildProfile = path.join(projectPath, 'build-profile.json5');
        if (!fs.existsSync(buildProfile)) return false;
        const content = fs.readFileSync(buildProfile, 'utf-8');
        // build-profile.json5 中 HSP 模块的 type 为 "shared"
        return content.includes('"shared"');
    } catch {
        return false;
    }
}

/**
 * 执行构建：自动检测 HSP/HAP，智能选择构建策略
 */
async function runBuild(projectPath) {
    const outputPath = path.join(projectPath, CONFIG.outputDir);
    const totalLogFile = path.join(outputPath, 'build_log.txt');
    const hspLogFile = path.join(outputPath, 'hsp-build.log');
    const hapLogFile = path.join(outputPath, 'hap-build.log');

    if (!fs.existsSync(outputPath)) {
        fs.mkdirSync(outputPath, { recursive: true });
    }

    console.log('[BUILD] 开始构建...');
    console.log(`[BUILD] 项目: ${projectPath}`);

    const projectHasHsp = hasHspModules(projectPath);
    console.log(`[BUILD] 检测 HSP 模块: ${projectHasHsp ? '存在' : '不存在'}`);

    let hspResult = { success: true, code: 0, skipped: true, logFile: hspLogFile };

    // 仅当项目包含 HSP 模块时才执行 assembleHsp
    if (projectHasHsp) {
        const hspArgs = [
            'assembleHsp',
            '--parallel',
            '--incremental',
            '--no-daemon',
            '-p', 'debuggable=true'
        ];

        hspResult = await runOneBuild({
            projectPath,
            args: hspArgs,
            logFile: hspLogFile,
            stepName: 'HSP'
        });
    } else {
        console.log('[BUILD] 跳过 HSP 构建（项目无 HSP 模块）');
    }

    let hapResult = {
        success: false,
        code: null,
        skipped: true,
        logFile: hapLogFile
    };

    // HSP 成功（或跳过）后执行 HAP
    if (hspResult.success || hspResult.skipped) {
        const hapArgs = [
            'assembleHap',
            '--mode', 'module',
            '-p', 'product=default',
            '-p', 'debuggable=true',
            '--parallel',
            '--incremental',
            '--no-daemon'
        ];

        hapResult = await runOneBuild({
            projectPath,
            args: hapArgs,
            logFile: hapLogFile,
            stepName: 'HAP'
        });
    }

    const hspLog = fs.existsSync(hspLogFile) ? fs.readFileSync(hspLogFile, 'utf-8') : '';
    const hapLog = fs.existsSync(hapLogFile) ? fs.readFileSync(hapLogFile, 'utf-8') : '[SKIPPED]';

    const logParts = [];
    if (!hspResult.skipped) {
        logParts.push('==================== HSP BUILD LOG ====================');
        logParts.push(hspLog);
        logParts.push('');
    }
    logParts.push('==================== HAP BUILD LOG ====================');
    logParts.push(hapLog);

    const combinedLog = logParts.join('\n');
    fs.writeFileSync(totalLogFile, combinedLog, 'utf-8');

    // 检查 HAP 构建是否仅因签名失败（编译本身成功）
    let compilationSuccess = hapResult.success;
    if (!hapResult.success && fs.existsSync(hapLogFile)) {
        const hapLog = fs.readFileSync(hapLogFile, 'utf-8');
        const hasSignError = /Failed\s+:\w+:default@SignHap/i.test(hapLog);
        const hasCompileError = /ArkTS:ERROR/i.test(hapLog);
        if (hasSignError && !hasCompileError) {
            console.log('[BUILD] 签名失败但编译成功，视为编译通过');
            compilationSuccess = true;
        }
    }

    return {
        success: (hspResult.success || hspResult.skipped) && compilationSuccess,
        hsp: hspResult,
        hap: hapResult,
        logFile: totalLogFile,
        hspLogFile,
        hapLogFile
    };
}

/**
 * 主函数
 */
async function main(projectPath) {
    const buildResult = await runBuild(projectPath);

    const logContent = fs.readFileSync(buildResult.logFile, 'utf-8');
    const { issues, errorCount, warnCount } = parseErrors(logContent);

    console.log(`[PARSE] 解析完成:`);
    console.log(`  - ERROR: ${errorCount} 个`);
    console.log(`  - WARN: ${warnCount} 个`);
    console.log(`  - 去重后: ${issues.length} 个`);

    const stats = {
        total: issues.length,
        errors: errorCount,
        warnings: warnCount,
        byType: {},
        bySeverity: { ERROR: 0, WARN: 0 },
        withFile: issues.filter(e => e.file).length,
        withCode: issues.filter(e => e.code).length,
        hspPassed: buildResult.hsp.success,
        hapPassed: buildResult.hap.success === true,
        buildPassed: buildResult.success
    };

    issues.forEach(e => {
        stats.bySeverity[e.severity]++;
        const type = e.type || 'Unknown';
        stats.byType[type] = (stats.byType[type] || 0) + 1;
    });

    console.log('[PARSE] 类型统计:', stats.byType);

    const errorFile = path.join(projectPath, CONFIG.outputDir, 'errors.json');
    fs.writeFileSync(errorFile, JSON.stringify({
        timestamp: new Date().toISOString(),
        stats,
        build: {
            success: buildResult.success,
            hsp: buildResult.hsp,
            hap: buildResult.hap,
            logFile: buildResult.logFile,
            hspLogFile: buildResult.hspLogFile,
            hapLogFile: buildResult.hapLogFile
        },
        issues
    }, null, 2));

    console.log(`[SAVE] 报错已保存到: ${errorFile}`);

    const totalBatches = Math.ceil(issues.length / CONFIG.batchSize);
    console.log(`[INFO] 共 ${totalBatches} 批，每批最多 ${CONFIG.batchSize} 个`);
    console.log(`[INFO] 下一步: node scripts/prepare_context.js --errors "${errorFile}" --batch 1`);
}

const args = process.argv.slice(2);
const projectPath = args.find((_, i) => args[i - 1] === '--project') || process.cwd();

main(projectPath).catch(err => {
    console.error('[FATAL]', err);
    process.exit(1);
});