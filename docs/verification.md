# 实测记录

环境：`2026-11-28`，网络为中国大陆家宽，无代理。
UA：`Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36`
方法：`curl`，`status_code` 型看 HEAD，`message` 型看 GET 正文。
所有「通过」的站点都跑了 **3 个真实账号 + 4 个随机名**。

随机名池：`xk9mzq7t2p` `bn4vyw8h3c` `pw3jt6rk9d` `zq8fhv2mws`

---

## 一、通过了官方双校验的 7 站

### Cnblogs（博客园）— status_code

```
https://www.cnblogs.com/{}/        结尾斜杠必需
dudu / AnyKong / cnblogs       → 200
xk9mzq7t2p / bn4vyw8h3c / ... → 404
```

不带斜杠时存在账号返回 301 重定向到带斜杠地址。sherlock 默认 `allow_redirects=True`，
两种写法都能过，写带斜杠的省一次往返。

### Coolapk（酷安）— status_code，errorCode 400

```
https://www.coolapk.com/u/{}
coolapk / 3132551 / alibaba   → 200
随机名 × 3                      → 400
```

**不存在返回 400，不是 404。** sherlock 的 `status_code` 逻辑里 `r.status_code >= 300` 也算不存在，
所以不写 `errorCode` 也能判对；显式写上更稳，避免它哪天改成别的码。
支持数字 UID 和自定义用户名两种形式。

### Dev.to — status_code

```
https://dev.to/{}
ben / thepracticaldev / github → 200
随机名 × 4                      → 404
```

HEAD 与 GET 一致。原本以为是国际站访问不稳，实测 `dev.to` 本机直连正常
（`dns=0.078s`，200）。

### Douban（豆瓣）— status_code

```
https://www.douban.com/people/{}/   结尾斜杠必需
ahbei / mumudancing / 1234567  → 200
随机名 × 4                      → 404
```

两个坑：

1. **官方账号 `douban` 自己返回 404**。一开始拿它当 `username_claimed`，F− 直接挂了。
   换成 `ahbei` 才通过。这类「官方号已注销」的情况在国内站很常见，`username_claimed` 一定要现场验证。
2. **风控**：高频请求会 302 到 `sec.douban.com/c?r=<原址>&_s=<token>&a=0`，
   页面只有「请点击下方按钮继续浏览或登录使用豆瓣」+「点我继续浏览」按钮。
   sherlock 跟随重定向后落到风控页，状态码非 200，判断依然正确。
   但**别拿它批量扫**，会进黑名单。

### LOFTER（网易乐乎）— status_code

```
https://www.lofter.com/front/blog/home-page/{}
laofanqie / qiushui / lost7   → 200（正文含「我发现了个博客」）
随机名 × 4                     → 404
```

**必须走 `front/blog/home-page/` 这个服务端渲染入口。**
直接访问 `{username}.lofter.com` 会 302 到登录墙，真号假号都判不出来：

```
laofanqie.lofter.com  → 302
```

### NGA — message，errorMsg = 找不到用户

```
https://bbs.nga.cn/nuke.php?func=ucp&username={}
laofanqie  → 200，正文含 __UCPUSER，共 11,522 字节
随机名 × 4  → 200，正文「NGA玩家社区 找不到用户」，共 1,904 字节
```

状态码都是 200，只能靠正文。页面 `Content-Type: text/html; charset=GBK`，
requests 会依 Content-Type 自动解码，中文 `errorMsg` 可以正常匹配。

顺带记一个坑：用 `curl` 直接比对时如果按 UTF-8 解会报
`'utf-8' codec can't decode byte 0xcd in position 147`，那是 GBK 的中文字节，
不是页面坏了。

### Yuque（语雀）— status_code

```
https://www.yuque.com/{}
yuque / ant-design / digitalocean → 200
随机名 × 4                          → 404
```

HEAD 与 GET 一致。

---

## 二、实测能用但没提交的站点

### AcFun / Douyu / Bilibili — 数字 UID，F+ 必挂

```
AcFun:   www.acfun.cn/u/28052619   → 200；/u/999999911 → 404
Douyu:   www.douyu.com/9999        → 200；/zznotexist77x8 → 404
Bilibili: api.bilibili.com/x/web-interface/card?mid=546195 → code 0
          ...mid=999999999911 → code -404，「啥都木有」
```

判定本身完全可靠（3 真 3 假全对）。问题在 F+：

```
AcFun    数字随机名 8472015 / 9930177 / 1264830 / 5518902 → Claimed ×3, Available ×1
Douyu    同上                                              → Claimed ×4
Bilibili 同上                                              → Claimed ×4
```

这几个站的 URL 是**自增数字 ID**，随机生成一个 7 位数字有相当概率打到真人。
官方 F+ 校验要求连续 2 次都判 AVAILABLE，过不去。

Bilibili 另有一个问题：`space.bilibili.com` 是 SPA，纯请求判不出来，
必须用 `urlProbe` 打 `web-interface/card` 接口 —— 这个机制 sherlock 支持（`urlProbe` 字段），
所以技术上写得出，只是栽在 F+。

### Tieba（贴吧）— 空正文，sherlock 没有这个判据

```
https://tieba.baidu.com/i/sys/user_json?un={}&ie=utf-8
百度（URL 编码）→ 200，412 字节 JSON，含 "name_show"
随机名          → 200，0 字节
```

状态码都是 200，差异是「正文空不空」。sherlock 的三种 errorType 都不覆盖这种情况：
`message` 判的是「正文含某句话」，而这里是「正文什么都没有」；
`s tatus_code` 判的是状态码。写不进去。

### Zhihu（知乎）— 官方已标注不可收录

```
https://www.zhihu.com/api/v4/members/{}
zhihuadmin  → 200，含 "url_token"
随机名       → 500，InternalServerError
```

API 层面其实是可判的（200 vs 500，连续 3 次稳定）。
但：

1. 主页 `www.zhihu.com/people/{kw}` 真假都是 **403**，逐字节相同（628 字节）
2. 官方 `docs/removed-sites.md` 已写明：

   > As of 24.06.2024, Zhihu returns false positives as they obfuscate the code thats returned.

再提大概率被拒。想推的话得先证明 API 端点长期稳定。

### Juejin / Jianshu / CSDN / SegmentFault / Weibo — 逐字节相同的壳

```
Juejin        https://juejin.cn/user/{id}       真 72,914 / 假 72,914  ← 完全一样
Jianshu       https://www.jianshu.com/u/{id}   403 / 403，39 字节
CSDN          https://blog.csdn.net/{id}       521 / 521（差异 80 字节，是随机 nonce）
SegmentFault  https://segmentfault.com/u/{id}  468 / 468，14,455 字节
Weibo         https://weibo.com/u/{uid}        200 / 200，9,110 字节
```

全部是 SPA 或者整站风控，返回的是同一个空壳，里面没有任何和用户名相关的信息。
CSDN 那 80 字节差异是页面 nonce，不是判定依据。

---

## 三、机场/网络限制说明

这次实测里有相当多国际站返回 `000`（curl 连不上）：

```
reddit.com       000   dns=0.069
telegram.org     000
mastodon.social  000
pinterest.com    000
tumblr.com       000
flickr.com       000
gravatar.com     000
about.me         000
soundcloud.com   000
dribbble.com     000
behance.net      000
hub.docker.com   000
pypi.org         000
npmjs.com        000
crates.io        000
replit.com       000
codepen.io       000
bitbucket.org    000
sourceforge.net  000
```

其中 `dev.to`、`keybase.io`、`packagist.org`、`gitee.com` 可以直连，
说明不是 DNS 层面的整体封锁，而是逐个域名被 RST。

所以这份记录里「不可判」的国际站，有一部分**不是站点的问题，是本机网络到不了**。
`Dev.to` 能进就是因为它恰好通。

---

## 四、复现脚本

`scripts/verify.py` 会把上面每一条重跑一遍：

```bash
# 只测提交的那 7 条
python scripts/verify.py --file sherlock/sites.json

# 连同被剔除的一起测（会看到 F+ 挂掉的过程）
python scripts/verify.py --file data/probes.json --verbose
```

输出形如：

```
Cnblogs    F-=PASS(200)  F+=4/4   ✅
Coolapk    F-=PASS(200)  F+=4/4   ✅
AcFun      F-=PASS(200)  F+=1/4   ❌  F+ 挂了：随机数字命中真实用户
```

---

## 五、直连接口实测（2026-11-28）

这一节是 `data/api-cn.json` 里那些接口的实测结果。跟 sherlock 无关（它们不走单次裸请求判定），
但都是当前可用的，App 侧直接在用。

### 免签名、免登录可用的 13 条

| 接口 | URL | 实测 |
|---|---|---|
| AcFun 用户搜索 | `www.acfun.cn/rest/pc-direct/search/user?keyword=&pageNo=1&pageSize=10` | 200 / 13,943 字节，`userList[].userId` |
| 斗鱼用户搜索 | `www.douyu.com/japi/search/api/searchUser?kw=&page=1&pageSize=10` | 200 / 13,411 字节，`data.relateUser[].anchorInfo` |
| 贴吧用户搜索 | `tieba.baidu.com/mo/q/search/user?word=` | 200 / 27,631 字节，`exactMatch` + `fuzzyMatch` |
| 贴吧 user_json | `tieba.baidu.com/i/sys/user_json?un=&ie=utf-8` | 存在 200 有 JSON / 不存在 200 空正文 |
| 米游社 | `bbs-api.miyoushe.com/user/api/searchUser?keyword=&size=10` | 200 / 4,939 字节，`data.users[].nickname` |
| 掘金搜索 | `api.juejin.cn/search_api/v1/search?query=&search_type=0` | 200 / 93,274 字节，混合结果需按 `result_type` 过滤 |
| 网易云音乐 | `music.163.com/api/cloudsearch/pc?s=&type=1002` | 200 / 5,285 字节，`result.userprofiles` |
| QQ音乐 | `c.y.qq.com/splcloud/fcgi-bin/smartbox_new.fcg?format=json&key=` | 200 / 1,632 字节，`data.singer` |
| 咪咕音乐 | `app.c.nf.migu.cn/MIGUM2.0/v1.0/content/search_all.do?text=` | 200 / 410 字节，需 `searchSwitch` URL 编码 |
| Gitee | `gitee.com/api/v5/search/users?q=` | 200 / 5,409 字节，免 token |
| bilibili card | `api.bilibili.com/x/web-interface/card?mid=` | 200 / code 0，不存在 code -404 |
| bilibili 搜索 | `api.bilibili.com/x/web-interface/wbi/search/type` | 需 wbi 签名（已实现） |
| 酷狗 | `mobilecdn.kugou.com/api/v3/search/singer` | **本机 000**：证书链有问题，必须关 TLS 校验 |

### 需签名 / 验证码 / 浏览器 的 11 条

抖音（a_bogus）、快手（sig4）、小红书（x-s/x-t）、汽水音乐（X-Argus）需要算签名；
小黑盒（腾讯验证码 ticket）、库街区（极验第四代）需要过人机校验；
森空岛、TapTap、优酷、腾讯视频是 SPA，必须跑 JS。

这些在 App 侧走 WebView 跑真页面，在 sherlock 侧无解 —— 这是两套不同的技术路线，
不是能力差距。
