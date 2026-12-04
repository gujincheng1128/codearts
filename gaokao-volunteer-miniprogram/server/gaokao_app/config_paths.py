"""
高考志愿填报助手 - 路径与版本配置
"""
from __future__ import annotations

__all__ = [
    "__version__", "__app_name__", "APP_DIR", "DATA_FILE", "USER_DATA_DIR",
    "HLJ_PROVINCE_CODE", "HLJ_PROVINCE_ID", "CRAWL_BASE_URLS",
    "DEFAULT_PROVINCE", "SSL_VERIFY_ENABLED",
    "DEFAULT_YEAR", "DEFAULT_UPPER_OFFSET", "DEFAULT_LOWER_OFFSET",
    "MAX_COMPARE_SCHOOLS", "TIER_COLORS", "SELECTED_BG_COLOR", "VOL_SELECTED_BG_COLOR",
]

import os
import sys
from pathlib import Path

__version__ = "3.13.85"
__app_name__ = "星空有你人生规划师 · 高考志愿填报助手"

DEFAULT_PROVINCE = "黑龙江"

SSL_VERIFY_ENABLED = os.environ.get("GAOKAO_SSL_VERIFY", "1") == "1"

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

USER_DATA_DIR = APP_DIR / ".gaokao-volunteer"

HLJ_PROVINCE_CODE = "23"
HLJ_PROVINCE_ID = "23"

CRAWL_BASE_URLS = {
    "kzhiyuan": "https://www.kzhiyuan.com",
    "kzhiyuan_api": "https://www.kzhiyuan.com/mobile/school/searching",
    # access_token 须从环境变量 EOL_ACCESS_TOKEN 获取，避免硬编码空值导致 API 请求失败。
    # 生产环境请在构建/运行前设置：set EOL_ACCESS_TOKEN=你的实际token
    "eol_api": "https://api.eol.cn/gkcx/api/?access_token={}&signsafe=".format(
        os.environ.get("EOL_ACCESS_TOKEN", "")
    ),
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
