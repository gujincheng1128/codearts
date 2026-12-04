# -*- coding: utf-8 -*-
"""数据加载 BOM 容错测试（v3.13.28）。

验证本次「健壮性与边界加固」改动：用户经 Excel / 记事本导出的 JSON 常带
UTF-8 BOM（\\xef\\xbb\\xbf），改用 utf-8-sig 读取后应能正常解析，不再崩溃。
"""
import json

from gaokao_app import data_loader


def test_load_user_data_bom(tmp_path, monkeypatch):
    f = tmp_path / "user_admission.json"
    f.write_bytes(b"\xef\xbb\xbf" + json.dumps({"admission": {"黑龙江": {}}}).encode("utf-8"))
    monkeypatch.setattr(data_loader, "USER_DATA_DIR", tmp_path)
    data = data_loader.load_user_data()
    assert isinstance(data, dict)
    assert data.get("admission", {}).get("黑龙江") == {}


def test_load_user_data_plain_still_works(tmp_path, monkeypatch):
    f = tmp_path / "user_admission.json"
    f.write_text(json.dumps({"admission": {"黑龙江": {}}}), encoding="utf-8")
    monkeypatch.setattr(data_loader, "USER_DATA_DIR", tmp_path)
    assert isinstance(data_loader.load_user_data(), dict)


def test_load_extra_json_bom(tmp_path, monkeypatch):
    f = tmp_path / "extra.json"
    f.write_bytes(b"\xef\xbb\xbf" + json.dumps({"name": "示例院校"}).encode("utf-8"))
    monkeypatch.setattr(data_loader, "USER_DATA_DIR", tmp_path)
    recs = data_loader.load_extra_json_files("黑龙江", "物理类",
                                             lambda d, p, c: True)
    assert isinstance(recs, list)


def test_load_extra_json_skips_corrupt(tmp_path, monkeypatch):
    bad = tmp_path / "broken.json"
    bad.write_text("{ this is not valid json", encoding="utf-8")
    monkeypatch.setattr(data_loader, "USER_DATA_DIR", tmp_path)
    # 单文件损坏不应抛异常，应返回空列表（容错）
    assert data_loader.load_extra_json_files("黑龙江", "物理类",
                                             lambda d, p, c: True) == []
