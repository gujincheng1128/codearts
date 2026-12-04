"""
高考志愿填报助手 - 路径与版本配置
"""

from __future__ import annotations

__all__ = [
    "__version__",
    "__app_name__",
    "APP_DIR",
    "DATA_FILE",
    "USER_DATA_DIR",
    "HLJ_PROVINCE_CODE",
    "HLJ_PROVINCE_ID",
    "CRAWL_BASE_URLS",
    "DEFAULT_PROVINCE",
    "SSL_VERIFY_ENABLED",
    "DEFAULT_YEAR",
    "DEFAULT_UPPER_OFFSET",
    "DEFAULT_LOWER_OFFSET",
    "MAX_COMPARE_SCHOOLS",
    "TIER_COLORS",
    "SELECTED_BG_COLOR",
    "VOL_SELECTED_BG_COLOR",
]

import os
import sys
from pathlib import Path

__version__ = "3.13.102"
__app_name__ = "星空有你人生规划师 · 高考志愿填报助手"

DEFAULT_PROVINCE = "黑龙江"

SSL_VERIFY_ENABLED = True  # 生产环境强制开启 SSL 证书验证，不允许通过环境变量关闭

if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
else:
    APP_DIR = Path(__file__).resolve().parent.parent

_external_data_file = APP_DIR / "builtin_data.json"
if _external_data_file.exists():
    DATA_FILE = _external_data_file
elif getattr(sys, "frozen", False):
    # PyInstaller onedir 模式下，数据文件可能位于 _internal 子目录
    _internal_data = APP_DIR / "_internal" / "builtin_data.json"
    if _internal_data.exists():
        DATA_FILE = _internal_data
    else:
        # PyInstaller 单文件模式：数据由 bootloader 解压到 _MEIPASS 临时目录
        DATA_FILE = Path(getattr(sys, "_MEIPASS", str(APP_DIR))) / "builtin_data.json"
else:
    # 开发模式回退：基于当前文件位置的相对路径，避免硬编码开发机绝对路径
    _fallback = APP_DIR / "builtin_data.json"
    DATA_FILE = _fallback if _fallback.exists() else _external_data_file

# v3.13.102 修复（问题11）：os.environ.get("APPDATA", 默认值) 的默认值仅在键
# 不存在时生效；APPDATA 存在但为空串时（服务账户/沙箱环境）Path("") 是相对
# 路径，用户数据目录会随进程 cwd 漂移，违反"数据不落 cwd"红线。用 or 兜底空串。
#
# v3.13.102 修复（规则红线）：USER_DATA_DIR 原锚定 %APPDATA%（C 盘），违反
# 工作区硬性规则"所有代码和数据都写在选定目录下（G:/F: 盘），绝不往 C 盘
# 写任何数据"。现优先锚定 exe/项目目录下的 data_user 子目录（便携分发目录
# 内可写）；仅当 APP_DIR 不可写（如误装到 Program Files 只读目录）时才
# 降级回 %APPDATA% 旧行为，并提示用户。旧目录已有数据时自动迁移（只补缺、
# 不覆盖新目录已有文件），保证升级用户的数据平滑过渡。
_LEGACY_USER_DATA_DIR = Path(os.environ.get("APPDATA") or str(Path.home())) / "高考志愿填报助手"


def _dir_writable(path: Path) -> bool:
    """写探针确认目录真实可写（mkdir 成功不代表可写，如只读挂载）。"""
    try:
        probe = path / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def _migrate_legacy_user_data(dst: Path, src: Path) -> None:
    """把旧 %APPDATA% 数据目录的文件迁移到新锚定目录（只补缺，不覆盖）。

    任何失败都不阻塞启动——迁移是增强而非必需，旧数据仍留在原处。
    """
    if not src.is_dir():
        return
    import shutil as _shutil
    for item in src.rglob("*"):
        if item.is_file():
            rel = item.relative_to(src)
            target = dst / rel
            if target.exists():
                continue  # 新目录已有同名文件：保留新目录版本，不覆盖
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                _shutil.copy2(item, target)
            except OSError:
                continue


def _resolve_user_data_dir() -> Path:
    """解析用户数据目录：优先 exe/项目目录 data_user/，不可写才降级 %APPDATA%。"""
    candidate = APP_DIR / "data_user"
    try:
        candidate.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    if _dir_writable(candidate):
        # 一次性迁移旧目录遗留数据（静默、只补缺）
        try:
            _migrate_legacy_user_data(candidate, _LEGACY_USER_DATA_DIR)
        except Exception:
            pass
        return candidate
    return _LEGACY_USER_DATA_DIR


USER_DATA_DIR = _resolve_user_data_dir()

HLJ_PROVINCE_CODE = "23"
HLJ_PROVINCE_ID = "23"

CRAWL_BASE_URLS = {
    "kzhiyuan": "https://www.kzhiyuan.com",
    "kzhiyuan_api": "https://www.kzhiyuan.com/mobile/school/searching",
    # access_token 须从环境变量 EOL_ACCESS_TOKEN 获取，避免硬编码空值导致 API 请求失败。
    # 生产环境请在构建/运行前设置：set EOL_ACCESS_TOKEN=你的实际token
    "eol_api": "https://api.eol.cn/gkcx/api/?access_token={}&signsafe=".format(os.environ.get("EOL_ACCESS_TOKEN", "")),
    "eol_referer": "https://www.gaokao.cn/",
    "chsi_search": "https://gaokao.chsi.com.cn/sch/search.dhtml",
    "chsi_wap_search": "https://gaokao.chsi.com.cn/wap/sch/search",
    "chsi_ajax": "https://gaokao.chsi.com.cn/zyck/ajaxRs",
    "chsi_referer": "https://gaokao.chsi.com.cn/zyck/zycp/",
    "chsi_origin": "https://gaokao.chsi.com.cn",
    "chsi_login": "https://account.chsi.com.cn/passport/login",
    "gk100_base": "https://www.gk100.com",
    "gk100_quanguo": "https://www.gk100.com/luqu/quanguo_23.htm",
    "gk100_liquanguo": "https://www.gk100.com/luqu/liquanguo_23.htm",
}

DEFAULT_YEAR = "2026"
DEFAULT_UPPER_OFFSET = 25
DEFAULT_LOWER_OFFSET = 30
MAX_COMPARE_SCHOOLS = 5
TIER_COLORS = {"冲": "#e74c3c", "稳": "#27ae60", "保": "#2980b9"}
SELECTED_BG_COLOR = "#3498db"
VOL_SELECTED_BG_COLOR = "#e74c3c"
