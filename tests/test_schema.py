"""离线数据校验：不联网，只检查格式。

    python -m pytest tests/ -v
"""

import json
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITES = os.path.join(ROOT, "sherlock", "sites.json")
PROBES = os.path.join(ROOT, "data", "probes.json")


def _load(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return {k: v for k, v in data.items()
            if not k.startswith("$") and not k.startswith("_")}


def _schema():
    """优先用仓库内的 schema 副本；没有就拉远端。"""
    local = os.path.join(ROOT, "schema", "data.schema.json")
    if os.path.exists(local):
        with open(local, encoding="utf-8") as f:
            return json.load(f)
    pytest.skip("没有本地 schema 副本（见 schema/README.md）")


# ------------------------------------------------------------------ 格式

@pytest.mark.parametrize("path", [SITES, PROBES])
def test_is_valid_json(path):
    data = _load(path)
    assert data, f"{path} 是空的"


@pytest.mark.parametrize("path", [SITES, PROBES])
def test_required_fields(path):
    for name, rule in _load(path).items():
        for field in ("url", "urlMain", "errorType", "username_claimed"):
            assert field in rule, f"{name} 缺 {field}"
        assert "{}" in rule["url"], f"{name} 的 url 没有 {{}} 占位符"
        assert rule["url"].startswith("https://"), f"{name} 不是 https"
        assert rule["urlMain"].endswith("/"), f"{name} 的 urlMain 应该以 / 结尾"


@pytest.mark.parametrize("path", [SITES, PROBES])
def test_error_type_valid(path):
    for name, rule in _load(path).items():
        et = rule["errorType"]
        ets = [et] if isinstance(et, str) else list(et)
        for e in ets:
            assert e in ("message", "status_code", "response_url"), \
                f"{name} 的 errorType={e} 不合法"


def test_message_type_has_error_msg():
    for path in (SITES, PROBES):
        for name, rule in _load(path).items():
            et = rule["errorType"]
            ets = [et] if isinstance(et, str) else list(et)
            if "message" in ets:
                assert rule.get("errorMsg"), f"{name} 是 message 型但没写 errorMsg"


def test_response_url_type_has_error_url():
    for path in (SITES, PROBES):
        for name, rule in _load(path).items():
            et = rule["errorType"]
            ets = [et] if isinstance(et, str) else list(et)
            if "response_url" in ets:
                assert rule.get("errorUrl"), f"{name} 是 response_url 型但没写 errorUrl"


def test_regex_check_compiles():
    for path in (SITES, PROBES):
        for name, rule in _load(path).items():
            pat = rule.get("regexCheck")
            if pat:
                re.compile(pat)  # 编译不过就抛


def test_url_probe_shape():
    for path in (SITES, PROBES):
        for name, rule in _load(path).items():
            probe = rule.get("urlProbe")
            if probe:
                assert "{}" in probe, f"{name} 的 urlProbe 没有 {{}} 占位符"


# ------------------------------------------------------------------ schema

def test_schema_sites():
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.validate(instance=_load(SITES), schema=_schema())


def test_schema_probes():
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.validate(instance=_load(PROBES), schema=_schema())


# ------------------------------------------------------------------ 业务约束

def test_submittable_have_no_rejected_marker():
    """sherlock/sites.json 是准备提 PR 的，不能混进标了「未提交」的站点。"""
    for name, rule in _load(SITES).items():
        comment = rule.get("__comment__") or ""
        assert "【未提交】" not in comment, \
            f"{name} 标了未提交，不该放进 sites.json"


def test_no_numeric_regex_in_submittable():
    """数字 ID 型 URL 过不了官方 F+ 校验，不该出现在可提交清单里。"""
    for name, rule in _load(SITES).items():
        pat = rule.get("regexCheck") or ""
        if re.search(r"\[0-9\]|\[\\d\]|\\d", pat):
            pytest.fail(f"{name} 的 regexCheck={pat!r} 是纯数字，F+ 会挂")


def test_claimed_is_not_placeholder():
    """username_claimed 必须是真实存在的账号。

    注意：官方号反而是好选择（比小号更不容易被注销），所以这里只挡
    user / test / example 这类占位符，不挡 official。
    """
    bad = {"user", "test", "example", "username", "someone", "foo", "bar"}
    for name, rule in _load(SITES).items():
        claimed = rule["username_claimed"].strip().lower()
        assert claimed not in bad, f"{name} 的 username_claimed={claimed!r} 像占位符"
        assert len(claimed) >= 2, f"{name} 的 username_claimed 太短"


def test_no_duplicate_urls():
    seen = {}
    for path in (SITES, PROBES):
        for name, rule in _load(path).items():
            key = rule["url"].split("{}")[0]
            if key in seen and seen[key] != name:
                pytest.fail(f"{name} 与 {seen[key]} 用了同一个 URL 前缀 {key}")
            seen[key] = name


def test_sites_subset_of_probes():
    """可提交清单应该是完整语料的子集。"""
    sites = _load(SITES)
    probes = _load(PROBES)
    for name in sites:
        assert name in probes, f"{name} 在 sites.json 但不在 probes.json"
