/**
 * sdk_fs_patch.js
 *
 * 通过 NODE_OPTIONS=--require 预加载此脚本。
 * 实现 macOS .app 包的可写 overlay：
 *   - 当向 .app 包内写文件遇到 EPERM 时，自动重定向到 ~/.deveco-sdk-overlay/
 *   - 当读取 .app 包内文件时，优先从 overlay 读取
 *   - 这样 hvigorconfig.ts 的 SDK 文件 patch 钩子可以正常工作
 */

const fs = require('fs');
const path = require('path');
const os = require('os');

const APP_BUNDLE_MARKER = 'DevEco-Studio.app';
const OVERLAY_ROOT = path.join(os.homedir(), '.deveco-sdk-overlay');

function isAppBundlePath(p) {
    return typeof p === 'string' && p.includes(APP_BUNDLE_MARKER);
}

/**
 * 将 .app 包内的路径映射到 overlay 路径
 * 例如: /Applications/DevEco-Studio.app/Contents/sdk/foo -> ~/.deveco-sdk-overlay/Contents/sdk/foo
 */
function toOverlayPath(originalPath) {
    const idx = originalPath.indexOf(APP_BUNDLE_MARKER);
    if (idx === -1) return null;
    const relativePart = originalPath.substring(idx + APP_BUNDLE_MARKER.length);
    return path.join(OVERLAY_ROOT, relativePart);
}

function ensureOverlayDir(overlayPath) {
    const dir = path.dirname(overlayPath);
    if (!fs.existsSync(dir)) {
        fs.mkdirSync(dir, { recursive: true });
    }
}

// ---- cpSync ----
const origCpSync = fs.cpSync;
fs.cpSync = function (src, dest, options) {
    if (isAppBundlePath(dest)) {
        try {
            return origCpSync.call(fs, src, dest, options);
        } catch (e) {
            if (e.code === 'EPERM') {
                const overlayDest = toOverlayPath(dest);
                ensureOverlayDir(overlayDest);
                origCpSync.call(fs, src, overlayDest, options);
                console.log(`[sdk-patch] Redirected cpSync to overlay: ${overlayDest}`);
                return;
            }
            throw e;
        }
    }
    return origCpSync.call(fs, src, dest, options);
};

// ---- copyFileSync ----
const origCopyFileSync = fs.copyFileSync;
fs.copyFileSync = function (src, dest, mode) {
    if (isAppBundlePath(dest)) {
        try {
            return origCopyFileSync.call(fs, src, dest, mode);
        } catch (e) {
            if (e.code === 'EPERM') {
                const overlayDest = toOverlayPath(dest);
                ensureOverlayDir(overlayDest);
                origCopyFileSync.call(fs, src, overlayDest, mode);
                console.log(`[sdk-patch] Redirected copyFileSync to overlay: ${overlayDest}`);
                return;
            }
            throw e;
        }
    }
    return origCopyFileSync.call(fs, src, dest, mode);
};

// ---- writeFileSync ----
const origWriteFileSync = fs.writeFileSync;
fs.writeFileSync = function (filePath, data, options) {
    if (isAppBundlePath(filePath)) {
        try {
            return origWriteFileSync.call(fs, filePath, data, options);
        } catch (e) {
            if (e.code === 'EPERM') {
                const overlayPath = toOverlayPath(filePath);
                ensureOverlayDir(overlayPath);
                origWriteFileSync.call(fs, overlayPath, data, options);
                console.log(`[sdk-patch] Redirected writeFileSync to overlay: ${overlayPath}`);
                return;
            }
            throw e;
        }
    }
    return origWriteFileSync.call(fs, filePath, data, options);
};

// ---- rmSync ----
const origRmSync = fs.rmSync;
fs.rmSync = function (p, options) {
    if (isAppBundlePath(p)) {
        // 尝试原始删除
        try {
            origRmSync.call(fs, p, options);
        } catch (e) {
            if (e.code === 'EPERM' || e.code === 'ENOENT') {
                // 文件在 .app 中不可删除或不存在，忽略
            } else {
                throw e;
            }
        }
        // 同时删除 overlay 中的对应文件
        const overlayPath = toOverlayPath(p);
        if (overlayPath && origExistsSync.call(fs, overlayPath)) {
            origRmSync.call(fs, overlayPath, options);
            console.log(`[sdk-patch] Removed overlay file: ${overlayPath}`);
        }
        return;
    }
    return origRmSync.call(fs, p, options);
};

// ---- renameSync ----
const origRenameSync = fs.renameSync;
fs.renameSync = function (oldPath, newPath) {
    if (isAppBundlePath(oldPath) || isAppBundlePath(newPath)) {
        try {
            return origRenameSync.call(fs, oldPath, newPath);
        } catch (e) {
            if (e.code === 'EPERM' || e.code === 'ENOENT') {
                // 在 overlay 中做 rename（如 .json -> .json.bak）
                if (isAppBundlePath(oldPath) && isAppBundlePath(newPath)) {
                    const overlaySrc = toOverlayPath(oldPath);
                    const overlayDst = toOverlayPath(newPath);
                    if (overlaySrc && origExistsSync.call(fs, overlaySrc)) {
                        ensureOverlayDir(overlayDst);
                        origRenameSync.call(fs, overlaySrc, overlayDst);
                        console.log(`[sdk-patch] Renamed in overlay: ${overlaySrc} -> ${overlayDst}`);
                    }
                }
                return;
            }
            throw e;
        }
    }
    return origRenameSync.call(fs, oldPath, newPath);
};

// ---- readFileSync: overlay 优先 ----
const origReadFileSync = fs.readFileSync;
fs.readFileSync = function (filePath, options) {
    if (isAppBundlePath(filePath)) {
        const overlayPath = toOverlayPath(filePath);
        if (overlayPath && fs.existsSync(overlayPath)) {
            return origReadFileSync.call(fs, overlayPath, options);
        }
    }
    return origReadFileSync.call(fs, filePath, options);
};

// ---- existsSync: overlay 优先 ----
const origExistsSync = fs.existsSync;
fs.existsSync = function (p) {
    if (isAppBundlePath(p)) {
        const overlayPath = toOverlayPath(p);
        if (overlayPath && origExistsSync.call(fs, overlayPath)) {
            return true;
        }
    }
    return origExistsSync.call(fs, p);
};

// ---- chmodSync: overlay 重定向 ----
const origChmodSync = fs.chmodSync;
fs.chmodSync = function (p, mode) {
    if (isAppBundlePath(p)) {
        const overlayPath = toOverlayPath(p);
        if (overlayPath && origExistsSync.call(fs, overlayPath)) {
            return origChmodSync.call(fs, overlayPath, mode);
        }
        // 原始 .app 路径：尝试并忽略 EPERM/ENOENT
        try {
            return origChmodSync.call(fs, p, mode);
        } catch (e) {
            if (e.code === 'EPERM' || e.code === 'ENOENT') {
                return;
            }
            throw e;
        }
    }
    return origChmodSync.call(fs, p, mode);
};

// ---- lstatSync: overlay 优先 ----
const origLstatSync = fs.lstatSync;
fs.lstatSync = function (p, options) {
    if (isAppBundlePath(p)) {
        const overlayPath = toOverlayPath(p);
        if (overlayPath && origExistsSync.call(fs, overlayPath)) {
            return origLstatSync.call(fs, overlayPath, options);
        }
    }
    return origLstatSync.call(fs, p, options);
};

// ---- statSync: overlay 优先 ----
const origStatSync = fs.statSync;
fs.statSync = function (p, options) {
    if (isAppBundlePath(p)) {
        const overlayPath = toOverlayPath(p);
        if (overlayPath && origExistsSync.call(fs, overlayPath)) {
            return origStatSync.call(fs, overlayPath, options);
        }
    }
    return origStatSync.call(fs, p, options);
};
