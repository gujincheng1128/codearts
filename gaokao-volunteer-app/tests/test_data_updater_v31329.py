"""v3.13.29 回归测试：data_updater 安全加固验证。

覆盖：
- _parse_score_value / _parse_section_value 合并后语义一致
  （位次把 0 视为缺失，分数 0 视为有效）
- _fetch_eol_json 复用 _safe_json_get 后，抓取/解析失败返回 {} 而非抛异常
- _fetch_eol_json_safe 把「空字典=抓取失败」视为立即失败，不误触发 600s 冷却
均为纯逻辑/离线可跑，不依赖真实网络。
"""

from gaokao_app.data_loader import _empty_data
from gaokao_app.data_updater import DataUpdater


def test_parse_score_value():
    assert DataUpdater._parse_score_value("612") == 612
    assert DataUpdater._parse_score_value(612.9) == 612
    assert DataUpdater._parse_score_value("-") is None
    assert DataUpdater._parse_score_value("") is None
    assert DataUpdater._parse_score_value(None) is None
    assert DataUpdater._parse_score_value("abc") is None
    # 分数 0 视为有效
    assert DataUpdater._parse_score_value(0) == 0


def test_parse_section_value_treats_zero_as_none():
    # 位次把整数 0 视为缺失（与分数不同）；字符串 "0" 仍解析为 0（保留原语义）
    assert DataUpdater._parse_section_value(0) is None
    assert DataUpdater._parse_section_value("0") == 0
    assert DataUpdater._parse_section_value("12345") == 12345
    assert DataUpdater._parse_section_value("-") is None
    assert DataUpdater._parse_section_value("") is None
    assert DataUpdater._parse_section_value(None) is None


def test_fetch_eol_json_returns_dict_on_failure():
    # 离线/坏 URL 下复用 _safe_json_get，应返回 {} 而非抛异常（去重 + 容错）
    u = DataUpdater(_empty_data())
    data = u._fetch_eol_json("http://127.0.0.1:1/nonexistent")
    assert isinstance(data, dict)


def test_fetch_eol_json_safe_empty_dict_is_failure_not_blocked():
    # 空字典（抓取失败）应被视为立即失败返回 None，不触发 600s 冷却
    u = DataUpdater(_empty_data())
    result = u._fetch_eol_json_safe("http://127.0.0.1:1/nonexistent")
    assert result is None
