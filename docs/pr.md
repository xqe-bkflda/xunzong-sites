# 提交给 sherlock 的 PR 说明

**已提交：https://github.com/sherlock-project/sherlock/pull/3259**
（`add-cn-sites` → `master`，+51/−0 行，1 个文件）

CI 状态：`action_required` —— 首次贡献者的 workflow 要维护者点一下才跑，属正常。
维护者批准后会跑 `validate_modified_targets`（自动 F−/F+ 校验）和
`update-site-list`（重新生成 sites.mdx）。

这份文档保留了完整的提交流程，便于后续追加站点时复用。
配套的 patch 在 [`0001-add-cn-sites.patch`](0001-add-cn-sites.patch)（51 行新增，0 行删除）。

---

## 一、先决条件

- 7 条规则全部通过官方 **F−/F+** 双校验（`scripts/merge_into_sherlock.py` 实测输出）
- schema 校验通过（本地 + 远端）
- diff 只新增 51 行，没有动任何已有条目（文本级插入，不重新序列化）
- 每条都写了中文 `__comment__`，说明为什么这么写

---

## 二、操作步骤

```bash
git clone --depth 1 https://github.com/sherlock-project/sherlock.git /tmp/sherlock
cd /tmp/sherlock
git switch -c add-cn-sites

# 合并（会自动做 schema 校验 + F-/F+ 校验）
cd /root/workspace/xunzong-sites
python scripts/merge_into_sherlock.py --sherlock /tmp/sherlock

# 或者直接打 patch（等价）
cd /tmp/sherlock
git apply /root/workspace/xunzong-sites/docs/0001-add-cn-sites.patch

# 确认 diff
git diff --stat
#  sherlock_project/resources/data.json | 51 ++++++++++++++++++++++
#  1 file changed, 51 insertions(+)

git commit -am "Add 7 Chinese sites (Cnblogs, Coolapk, Douban, LOFTER, NGA, Yuque, Dev.to)"
git push -u origin add-cn-sites
```

然后开 PR。

---

## 三、PR 标题

```
Add 7 Chinese sites (Cnblogs, Coolapk, Douban, LOFTER, NGA, Yuque, Dev.to)
```

---

## 四、PR 正文（直接粘）

```markdown
## Added sites

All seven use a single unauthenticated request — no JS execution, no login, no signature.

| Site | Method | Claimed | Exists / Missing |
|---|---|---|---|
| Cnblogs 博客园 | `status_code` | `dudu` | 200 / 404 |
| Coolapk 酷安 | `status_code` | `coolapk` | 200 / **400** |
| Dev.to | `status_code` | `ben` | 200 / 404 |
| Douban 豆瓣 | `status_code` | `ahbei` | 200 / 404 |
| LOFTER 乐乎 | `status_code` | `laofanqie` | 200 / 404 |
| NGA | `message` | `laofanqie` | 200 / 200, `找不到用户` |
| Yuque 语雀 | `status_code` | `yuque` | 200 / 404 |

### Notes on the non-obvious ones

- **Coolapk** returns **400** (not 404) for a missing user. `errorCode: 400` is set explicitly,
  both numeric UIDs and custom usernames resolve.
- **Douban** requires the trailing slash. Official account `douban` itself returns 404
  (verified 2026-11-28), so `username_claimed` is `ahbei` instead. Under rate limiting the
  site 302s to `sec.douban.com`; with redirects followed the final status is still non-200,
  so detection stays correct.
- **LOFTER** must use the `front/blog/home-page/` SSR entry. `{username}.lofter.com`
  redirects to a login wall where both real and fake usernames look identical.
- **NGA** is a GBK page and returns 200 in both cases. `errorMsg: "找不到用户"` matches the body;
  the existing response contains `__UCPUSER`. `requests` decodes per the `Content-Type` header,
  so the Chinese substring matches without extra handling.
- **Cnblogs** and **Douban** need the trailing slash; without it real accounts 301 first.

## Validation

- [x] `pytest tests/test_manifest.py` — local + remote schema pass
- [x] **F− check**: all `username_claimed` values resolve to CLAIMED
- [x] **F+ check**: 4 random usernames per site, all resolve to AVAILABLE
- [x] Diff is +51/−0 — text-level insertion, no re-serialisation of existing entries
- [x] Tested from mainland China, no proxy, desktop UA, 2026-11-28

Validation output:

```
Coolapk      PASS     4/4      OK
Dev.to       PASS     4/4      OK
Douban       PASS     4/4      OK
LOFTER       PASS     4/4      OK
NGA          PASS     4/4      OK
Yuque        PASS     4/4      OK
Cnblogs      PASS     4/4      OK
```

## Sites considered but NOT included

I tested a wider set; these were excluded on purpose, not overlooked.

| Site | Why not |
|---|---|
| AcFun / Douyu / Bilibili | URL path is an auto-increment numeric UID, not a username. Random numeric probes hit real users, so F+ cannot pass (verified: 0–2 of 4 random probes returned AVAILABLE). |
| Tieba 百度贴吧 | Existing user → 200 with JSON body; missing user → 200 with 0-byte body. Same status code, and there is no `empty response` predicate in the current schema. |
| Zhihu 知乎 | Already listed in `docs/removed-sites.md`. Profile pages return byte-identical 403 for both real and fake users. The v4 API does distinguish (200 vs 500) but 403 rate limiting is frequent. |
| Juejin / Jianshu / CSDN / SegmentFault / Weibo | SPA or blanket WAF. Real and fake usernames return byte-identical shells (Juejin: both exactly 72,914 bytes). |

## `__comment__` fields

Every entry carries a Chinese `__comment__` explaining the specific pitfall
(400 vs 404, trailing slash, SSR entry, GBK body). Happy to translate them to English
if that is preferred for the manifest.
```

---

## 五、可能被问到的问题

**Q: 为什么 `__comment__` 写中文？**
schema 里写明这个字段「只给人看，sherlock 不解析」，没有语言要求。
如果维护者希望英文，`docs/verification.md` 里有每条规则对应的英文说明，替换即可。

**Q: 为什么 Coolapk 用 `errorCode: 400`？**
`sherlock.py` 的 `status_code` 分支里 `r.status_code >= 300` 本来也算不存在，
所以不写也能判对。写上是为了：
1. 表达意图（明确知道它返 400）
2. 防止站点以后改成 401/403 时行为漂移

**Q: 能加更多吗？**
能，但需要满足同一套模型。判断流程见
[`contributing.md`](contributing.md)，被剔除站点的实测数据见
[`verification.md`](verification.md)。

**Q: 为什么不把 bilibili 用 `urlProbe` 提上去？**
`urlProbe` 机制本身支持（`space.bilibili.com` 展示 + `api.bilibili.com/x/web-interface/card`
判定）。卡在 F+：mid 是数字，随机数字频繁命中真实用户。本仓库的
`data/probes.json` 里保留了这条规则，可以随时用 `scripts/verify.py` 复现失败过程。
