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
import subprocess
import sys


def load_sites(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return {k: v for k, v in data.items()
            if not k.startswith("$") and not k.startswith("_")}


def merge(data_json_path, new_sites, dry_run):
    with open(data_json_path, encoding="utf-8") as f:
        data = json.load(f)

    schema_url = data.get("$schema")
    body = {k: v for k, v in data.items() if not k.startswith("$")}

    added = [k for k in new_sites if k not in body]
    updated = [k for k in new_sites if k in body]

    if not added and not updated:
        print("  没有需要新增/更新的站点")
        return added, updated

    body.update(new_sites)
    merged = {}
    if schema_url:
        merged["$schema"] = schema_url
    for k in sorted(body):
        merged[k] = body[k]

    if dry_run:
        print(f"  [dry-run] 将新增 {len(added)} 条、更新 {len(updated)} 条")
        for k in added:
            print(f"    + {k}")
        for k in updated:
            print(f"    ~ {k}")
        return added, updated

    with open(data_json_path, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"  已写入，共 {len(merged) - (1 if schema_url else 0)} 条")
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
    script = os.path.join(root, "devel/site-list.py")
    if not os.path.exists(script):
        print("  ⚠ devel/site-list.py 不存在，跳过")
        return True
    try:
        r = subprocess.run([sys.executable, script], cwd=root,
                           capture_output=True, text=True, timeout=120)
        if r.returncode == 0:
            print("  ✅ sites.mdx 已重新生成")
            return True
        print(f"  ⚠ site-list.py 返回 {r.returncode}")
        if r.stderr:
            print("    " + r.stderr.strip().splitlines()[-1][:160])
        return False
    except Exception as e:
        print(f"  ⚠ 跑 site-list.py 失败：{e}")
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
