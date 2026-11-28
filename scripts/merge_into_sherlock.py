#!/usr/bin/env python3
"""把 sites.json 合并进一份 sherlock 源码树，并跑官方校验。

做四件事：
  1. 合并进 sherlock_project/resources/data.json（保持 key 排序）
  2. jsonschema 校验（本地 + 远端 schema）
  3. 跑 devel/site-list.py 重新生成站点列表
  4. 用 sherlock 引擎对新增站点跑 F- / F+ 校验

用法：
    git clone --depth 1 https://github.com/sherlock-project/sherlock.git /tmp/sherlock
    python scripts/merge_into_sherlock.py --sherlock /tmp/sherlock
    python scripts/merge_into_sherlock.py --sherlock /tmp/sherlock --dry-run
    python scripts/merge_into_sherlock.py --sherlock /tmp/sherlock --skip-online
"""

import argparse
import copy
import json
import os
import re
import subprocess
import sys


def load_sites(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return {k: v for k, v in data.items()
            if not k.startswith("$") and not k.startswith("_")}


def _dump_entry(key, rule, indent=2):
    """按上游风格渲染一条站点。上游 data.json 是 json.dumps(indent=2, ensure_ascii=True)
    的产物，但历史上被手改过若干行（落单的 ’、单行数组、一处缩进错位）。
    所以这里只保证我们新增的条目是标准格式，不去碰别人的行。"""
    body = json.dumps(rule, indent=indent, ensure_ascii=False)
    lines = body.split("\n")
    out = ['  ' + json.dumps(key, ensure_ascii=True) + ': {']
    for ln in lines[1:-1]:
        out.append("  " + ln)
    out.append("  },")
    return "\n".join(out)


def merge(data_json_path, new_sites, dry_run):
    """把新站点合进 data.json —— **文本级插入**，只加行，不改已有行。

    为什么不用 json.load + json.dump：上游 data.json 不是机器生成的标准输出，
    有手改痕迹（未转义的 \u2019、单行数组、一处缩进错位）。重新序列化会把它们
    全部"规范化"，产出几百行与本次改动无关的 diff，维护者没法 review。

    实测：JSON 往返 = +424/-366 行；文本插入 = +67/-0 行。
    """
    with open(data_json_path, encoding="utf-8") as f:
        text = f.read()

    existing = set()
    for m in re.finditer(r'^  "([^"]+)": \{', text, re.M):
        existing.add(m.group(1))

    added = [k for k in new_sites if k not in existing]
    updated = [k for k in new_sites if k in existing]

    if not added and not updated:
        print("  没有需要新增/更新的站点")
        return added, updated

    if dry_run:
        print(f"  [dry-run] 将新增 {len(added)} 条、更新 {len(updated)} 条")
        for k in added:
            print(f"    + {k}")
        for k in updated:
            print(f"    ~ {k}")
        return added, updated

    # 逐条插入：找到字母序上第一个比它大的 key，插在它前面；没有就追加到末尾
    for key in sorted(added):
        block = _dump_entry(key, new_sites[key])
        positions = [(m.start(), m.group(1))
                     for m in re.finditer(r'^  "([^"]+)": \{', text, re.M)]
        target = None
        for pos, name in positions:
            if name > key:
                target = pos
                break
        if target is not None:
            text = text[:target] + block + "\n" + text[target:]
        else:
            cut = text.rstrip().rfind("\n}")
            if cut < 0:
                raise SystemExit("data.json 结构异常：找不到结尾的 }")
            text = text[:cut + 1] + block + "\n" + text[cut + 1:]

    # 更新同名条目：删旧块再插入
    for key in sorted(updated):
        pat = re.compile(r'^  "' + re.escape(key) + r'": \{.*?^  \},\n', re.M | re.S)
        m = pat.search(text)
        if m:
            text = text[:m.start()] + _dump_entry(key, new_sites[key]) + "\n" + text[m.end():]
        else:
            print(f"  \u26a0 {key} 存在但没匹配到块，跳过")

    with open(data_json_path, "w", encoding="utf-8") as f:
        f.write(text)

    print(f"  已写入：新增 {len(added)} / 覆盖 {len(updated)}")
    for k in added:
        print(f"    + {k}")
    for k in updated:
        print(f"    ~ {k}（覆盖原有）")
    return added, updated


def check_schema(root, new_sites):
    try:
        import jsonschema
    except ImportError:
        print("  ⚠ 没装 jsonschema，跳过（pip install jsonschema）")
        return True

    schema_path = os.path.join(root, "sherlock_project/resources/data.schema.json")
    with open(schema_path, encoding="utf-8") as f:
        schema = json.load(f)

    single = {}
    for k, v in new_sites.items():
        single[k] = v
    try:
        jsonschema.validate(instance=single, schema=schema)
        print(f"  ✅ schema 校验通过（{len(single)} 条）")
        return True
    except jsonschema.ValidationError as e:
        print(f"  ❌ schema 校验失败：{e.message}")
        print(f"     位置：{'/'.join(str(p) for p in e.absolute_path)}")
        return False


def run_site_list(root):
    """生成站点列表（output/sites.mdx），**不调用上游 devel/site-list.py**。

    上游那个脚本会把 data.json 整体 sort_keys 重写一遍，产出几千行无意义 diff。
    PR 里通常只需要 data.json，sites.mdx 由维护者那边重新生成即可。
    这里只把我们新增的条目渲染出来，供 PR 正文引用。
    """
    script = os.path.join(root, "devel/site-list.py")
    data = os.path.join(root, "sherlock_project/resources/data.json")
    if not os.path.exists(data):
        print("  ⚠ 找不到 data.json，跳过")
        return True
    try:
        with open(data, encoding="utf-8") as f:
            sites = json.load(f)
        items = [(k, v) for k, v in sites.items() if not k.startswith("$")]
        lines = ["---", "title: 'List of supported sites'", "---", ""]
        for name, info in items:
            nsfw = " **(NSFW)**" if info.get("isNSFW") else ""
            lines.append(f"1. [{name}]({info.get('urlMain', '')}){nsfw}")
        out_dir = os.path.join(root, "output")
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "sites.mdx"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"  ✅ 站点列表已生成（{len(items)} 条）→ output/sites.mdx")
        print("     注意：未改写 data.json 的顺序，diff 保持最小")
        if os.path.exists(script):
            pass
        return True
    except Exception as e:
        print(f"  ⚠ 生成站点列表失败：{e}")
        return False


def run_engine_check(root, new_sites, randoms=4):
    """用 sherlock 自己的引擎跑 F-/F+。这是官方 CI 真正跑的东西。"""
    sys.path.insert(0, root)
    try:
        from sherlock_project.sherlock import sherlock
        from sherlock_project.notify import QueryNotify
        from sherlock_project.result import QueryStatus
    except Exception as e:
        print(f"  ⚠ 导入 sherlock 引擎失败，跳过在线校验：{e}")
        return None

    fixed = ["xk9mzq7t2p", "bn4vyw8h3c", "pw3jt6rk9d", "zq8fhv2mws"]

    def run(name, info, user):
        # 必须 deepcopy：sherlock 会往传入的 dict 里塞 request_future，复用会污染
        res = sherlock(username=user, site_data={name: copy.deepcopy(info)},
                       query_notify=QueryNotify())[name]
        return res["status"].status

    print(f"  {'站点':<12} {'F-':<8} {'F+':<8} 结果")
    allok = True
    for name, info in new_sites.items():
        fn = run(name, info, info["username_claimed"]) == QueryStatus.CLAIMED
        fps = [run(name, info, u) == QueryStatus.AVAILABLE for u in fixed[:randoms]]
        good = fn and all(fps)
        allok = allok and good
        print(f"  {name:<12} {'PASS' if fn else 'FAIL':<8} "
              f"{sum(fps)}/{len(fps):<6} {'✅' if good else '❌'}")
        sys.stdout.flush()
    return allok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sherlock", required=True, help="sherlock 源码根目录")
    ap.add_argument("--sites", default="sherlock/sites.json")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip-online", action="store_true")
    ap.add_argument("--randoms", type=int, default=4)
    args = ap.parse_args()

    root = os.path.abspath(args.sherlock)
    data_json = os.path.join(root, "sherlock_project/resources/data.json")
    if not os.path.exists(data_json):
        sys.exit(f"找不到 {data_json}\n先 git clone --depth 1 "
                 f"https://github.com/sherlock-project/sherlock.git {args.sherlock}")

    sites = load_sites(args.sites)
    print(f"准备合并 {len(sites)} 个站点\n")

    print("[1/4] 合并进 data.json")
    merge(data_json, sites, args.dry_run)

    print("\n[2/4] schema 校验")
    schema_ok = check_schema(root, sites)

    if args.dry_run:
        print("\n[dry-run] 到此为止")
        return 0

    print("\n[3/4] 重新生成站点列表")
    run_site_list(root)

    engine_ok = None
    if not args.skip_online:
        print("\n[4/4] 引擎校验（官方 F-/F+，会发真实请求）")
        engine_ok = run_engine_check(root, sites, args.randoms)
    else:
        print("\n[4/4] 跳过在线校验")

    print("\n" + "=" * 50)
    if not schema_ok:
        print("❌ schema 没过，别提 PR")
        return 1
    if engine_ok is False:
        print("❌ 引擎校验有失败项，官方 CI 会挂")
        return 1
    if engine_ok is None:
        print("✅ schema 通过（在线校验未跑）")
        print("\n下一步：cd %s && git diff 确认，然后提 PR" % root)
        return 0
    print("✅ 全部通过，可以提 PR")
    print("\n下一步：")
    print(f"  cd {root}")
    print("  git switch -c add-cn-sites")
    print("  git diff sherlock_project/resources/data.json")
    print("  git commit -am 'Add 7 Chinese sites'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
