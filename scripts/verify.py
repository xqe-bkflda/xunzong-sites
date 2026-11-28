#!/usr/bin/env python3
"""对站点规则跑 sherlock 官方的 F- / F+ 双校验，不依赖 sherlock 引擎。

F- (false negative)：username_claimed 必须判成"存在"。
F+ (false positive)：随机生成的用户名必须判成"不存在"。

两种规则都支持：
  status_code  —— 存在与不存在的状态码不同（或命中 errorCode）
  message      —— 状态码相同，但正文里有一句固定的错误提示

用法：
    python scripts/verify.py --file sherlock/sites.json
    python scripts/verify.py --file data/probes.json --verbose
    python scripts/verify.py --file sherlock/sites.json --only Cnblogs,Coolapk
    python scripts/verify.py --file sherlock/sites.json --json result.json
"""

import argparse
import json
import random
import re
import string
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

try:
    import requests
except ImportError:
    sys.exit("需要 requests：pip install requests")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

DEFAULT_REGEX = r"^[a-zA-Z0-9]{7,20}$"
TIMEOUT = 15
RETRIES = 2

# 固定随机名池：保证结果可复现，不用随机数
FIXED_RANDOMS = ["xk9mzq7t2p", "bn4vyw8h3c", "pw3jt6rk9d", "zq8fhv2mws"]


# ---------------------------------------------------------------- 随机名

def random_from_regex(pattern, rng):
    """从 regexCheck 生成一个合法用户名。够用就行，不是完整 regex 引擎。

    长度按 rstr.xeger 的语义取满区间（官方测试也是这样），否则数字 ID 型站点
    会因为生成的名字太短而"侥幸"通过，掩盖真实的 F+ 风险。
    """
    # 常见形态：^[0-9]{1,12}$ / ^[a-zA-Z0-9._-]{3,30}$
    m = re.fullmatch(r"\^?\[([^\]]+)\]\{(\d+)(?:,(\d+))?\}\$?", pattern)
    if m:
        charset, lo, hi = m.group(1), int(m.group(2)), int(m.group(3) or m.group(2))
        chars = _expand_charset(charset)
        n = rng.randint(lo, min(hi, max(lo, 12)))
        # 数字 ID 型：首位不给 1，避免生成成手机号格式被站点特殊处理
        if set(chars) <= set("0123456789"):
            return str(rng.randint(10 ** (n - 1), 10 ** n - 1))
        head = rng.choice(string.ascii_lowercase)
        tail = "".join(rng.choice(chars) for _ in range(max(1, n - 1)))
        return head + tail
    m = re.fullmatch(r"\^?\[([^\]]+)\]\+\$?", pattern)
    if m:
        chars = _expand_charset(m.group(1))
        return rng.choice(string.ascii_lowercase) + "".join(
            rng.choice(chars) for _ in range(9))
    # 兜底
    return "".join(rng.choice(string.ascii_lowercase + string.digits)
                   for _ in range(10))


def _expand_charset(spec):
    out = []
    i = 0
    while i < len(spec):
        if i + 2 < len(spec) and spec[i + 1] == "-":
            out.extend(chr(c) for c in range(ord(spec[i]), ord(spec[i + 2]) + 1))
            i += 3
        else:
            out.append(spec[i])
            i += 1
    return "".join(out) or string.ascii_lowercase


# ---------------------------------------------------------------- HTTP

def fetch(session, url, method="GET"):
    last = None
    for _ in range(RETRIES):
        try:
            r = session.request(method, url, timeout=TIMEOUT, allow_redirects=True)
            return r
        except requests.RequestException as e:
            last = e
            time.sleep(0.6)
    return last


# ---------------------------------------------------------------- 判定

def judge(session, rule, username):
    """返回 (exists: bool|None, status, detail)。None = 判不出来。"""
    url = rule["url"].replace("{}", quote(username, safe=""))
    probe = rule.get("urlProbe")
    if probe:
        url = probe.replace("{}", quote(username, safe=""))

    etype = rule["errorType"]
    etypes = [etype] if isinstance(etype, str) else list(etype)
    method = rule.get("request_method") or (
        "HEAD" if "status_code" in etypes and "message" not in etypes else "GET")

    headers = {"User-Agent": UA}
    headers.update(rule.get("headers") or {})

    r = fetch(session, url, method)
    if isinstance(r, Exception):
        return None, "ERR", str(r)[:80]

    code = r.status_code

    # HTTP 429 / 503 之类：不是站点逻辑，别当结论
    if code in (429, 503, 520, 521, 522, 524):
        return None, code, "疑似限流/风控"

    if "status_code" in etypes:
        codes = rule.get("errorCode")
        if isinstance(codes, int):
            codes = [codes]
        if codes and code in codes:
            return False, code, f"命中 errorCode {codes}"
        if code >= 300 or code < 200:
            return False, code, ""
        if "message" not in etypes:
            return True, code, ""

    if "message" in etypes:
        msgs = rule.get("errorMsg")
        if isinstance(msgs, str):
            msgs = [msgs]
        if not msgs:
            return None, code, "message 型缺 errorMsg"
        text = r.text
        for m in msgs:
            if m in text:
                return False, code, f"命中 errorMsg: {m!r}"
        return True, code, ""

    if "response_url" in etypes:
        eurl = rule.get("errorUrl", "")
        if eurl and eurl.split("?")[0] in r.url:
            return False, code, "跳到 errorUrl"
        return 200 <= code < 300, code, eurl

    return None, code, f"未知 errorType {etype}"


# ---------------------------------------------------------------- 单站校验

def verify_site(name, rule, n_randoms, verbose):
    session = requests.Session()
    session.headers["User-Agent"] = UA

    claimed = rule.get("username_claimed")
    if not claimed:
        return dict(name=name, ok=False, reason="缺 username_claimed")

    exists, code, detail = judge(session, rule, claimed)
    f_minus = exists is True
    f_minus_txt = f"PASS({code})" if f_minus else f"FAIL({code}{', ' + detail if detail else ''})"

    rng = random.Random(hash(name) & 0xFFFF)
    pattern = rule.get("regexCheck") or DEFAULT_REGEX
    if rule.get("regexCheck"):
        pool = [random_from_regex(pattern, rng) for _ in range(n_randoms)]
    else:
        pool = FIXED_RANDOMS[:n_randoms]

    f_plus_ok = 0
    f_plus_notes = []
    for u in pool:
        e, c, d = judge(session, rule, u)
        if e is False:
            f_plus_ok += 1
        else:
            f_plus_notes.append(f"{u}→{'存在' if e else '未知'}({c})")
        if verbose:
            print(f"    F+ {u:16s} → {('AVAILABLE' if e is False else 'CLAIMED' if e is True else 'UNKNOWN')} ({c})")

    ok = f_minus and f_plus_ok == len(pool)
    reason = ""
    if not f_minus:
        reason = "F− 挂了：username_claimed 被判成不存在（账号可能已注销）"
    elif f_plus_ok != len(pool):
        if rule.get("regexCheck") and re.search(r"\[0-9\]|\\d", rule.get("regexCheck", "")):
            reason = "F+ 挂了：数字 ID 型 URL，随机数字命中了真实用户"
        else:
            reason = f"F+ 挂了：{'; '.join(f_plus_notes[:2])}"

    return dict(name=name, ok=ok, f_minus=f_minus_txt, f_plus=f"{f_plus_ok}/{len(pool)}",
                reason=reason)


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="sherlock/sites.json")
    ap.add_argument("--only", default="")
    ap.add_argument("--randoms", type=int, default=4)
    ap.add_argument("--verbose", "-v", action="store_true")
    ap.add_argument("--json", default="")
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()

    with open(args.file, encoding="utf-8") as f:
        data = json.load(f)
    sites = {k: v for k, v in data.items()
             if not k.startswith("$") and not k.startswith("_")}
    if args.only:
        want = {s.strip() for s in args.only.split(",")}
        sites = {k: v for k, v in sites.items() if k in want}

    if not sites:
        sys.exit("没有要校验的站点")

    print(f"校验 {len(sites)} 个站点，每个 {args.randoms} 个随机名\n")
    print(f"{'站点':<12} {'F−(claimed)':<22} {'F+':<8} 结果")
    print("-" * 70)

    results = []
    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        futs = [ex.submit(verify_site, n, r, args.randoms, args.verbose)
                for n, r in sites.items()]
        for fu in futs:
            res = fu.result()
            results.append(res)
            mark = "✅" if res["ok"] else "❌"
            print(f"{res['name']:<12} {res.get('f_minus',''):<22} "
                  f"{res.get('f_plus',''):<8} {mark} {res.get('reason','')}")
            sys.stdout.flush()

    passed = sum(1 for r in results if r["ok"])
    print("-" * 70)
    print(f"通过 {passed}/{len(results)}")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        print(f"结果写入 {args.json}")

    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
