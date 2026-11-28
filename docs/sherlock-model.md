# sherlock 的判定模型

理解这个模型，就知道为什么大部分国内站点收不进去。

---

## 一次请求，一张表

sherlock 对每个站点**只发一次请求**，然后按 `errorType` 判：

```python
# sherlock_project/sherlock.py 的核心逻辑（简化）
if "status_code" in error_type:
    query_status = QueryStatus.CLAIMED
    if error_codes and r.status_code in error_codes:
        query_status = QueryStatus.AVAILABLE
    elif r.status_code >= 300 or r.status_code < 200:
        query_status = QueryStatus.AVAILABLE

if "message" in error_type:
    if any(err in r.text for err in error_msgs):
        query_status = QueryStatus.AVAILABLE
    else:
        query_status = QueryStatus.CLAIMED

if "response_url" in error_type:
    if 200 <= r.status_code < 300:
        query_status = QueryStatus.CLAIMED
    else:
        query_status = QueryStatus.AVAILABLE
```

**没有 JS 执行，没有等页面渲染，没有二次请求（`urlProbe` 那个是唯一例外——
它替换掉主 URL，仍然只有一次）。**

请求方法自动选：

| errorType | 方法 |
|---|---|
| 纯 `status_code` | `HEAD`（省流量） |
| 含 `message` | `GET`（要正文） |
| 含 `response_url` | `GET`，且 `allow_redirects=False` |

一条 `request_method` 可以强制指定。知乎 API 对 HEAD 返 405，所以在 `data/probes.json` 里
给 Zhihu 写了 `"request_method": "GET"`。

---

## 为什么国内站点大多不行

### 1. SPA：真假账号返回同一个壳

```
Juejin   https://juejin.cn/user/712139234359182  → 200, 72,914 字节
         https://juejin.cn/user/9999999999119    → 200, 72,914 字节   ← 完全一致
```

72,914 字节里没有任何和用户名有关的信息，全在 JS 里渲染。
`status_code` 判不了（都 200），`message` 判不了（差异里没有固定句子）。

### 2. 签名：裸请求直接被拒

抖音 `a_bogus`、小红书 `x-s`/`x-t`、快手 `sig4`、汽水 `X-Argus`。
sherlock 不会算这些签名，请求要么 403，要么返回一句「请先登录」。

### 3. 轻松验/验证码：根本不是 HTTP 层的事

库街区用极验第四代（`gt4.js`），小黑盒要腾讯验证码 ticket。
服务端校验的是浏览器里解出来的 token，命令行没法凭空造。

### 4. 数字 ID：随机名会命中真人

```
AcFun    /u/28052619          中文站常见做法：用数字 UID 当路径
随机数字 8472015 → 真实用户
```

官方 F+ 校验要连续 2 次随机名都判「不存在」。数字 ID 型的站点基本做不到 ——
不是判定逻辑错，是测试方法对它们不适用。

---

## 那什么样的站能进

三个条件同时满足：

1. **服务端渲染**，或者有个免签名的 JSON 接口
2. **真假账号的响应有可判差异**（状态码 / 一句固定文案 / 跳转目标）
3. **URL 里是自定义用户名**，不是自增数字 ID

本仓库通过的 7 个站，全都是这个形状：

```
Cnblogs   https://www.cnblogs.com/dudu/          → 200  / 404
Coolapk   https://www.coolapk.com/u/coolapk      → 200  / 400
Dev.to    https://dev.to/ben                     → 200  / 404
Douban    https://www.douban.com/people/ahbei/   → 200  / 404
LOFTER    https://www.lofter.com/front/blog/home-page/laofanqie → 200 / 404
Yuque     https://www.yuque.com/yuque            → 200  / 404
NGA       https://bbs.nga.cn/nuke.php?func=ucp&username=laofanqie
                                                 → 200 有内容 / 200 含「找不到用户」
```

---

## 两个特殊机制

### urlProbe：展示页判不出来，但接口能判

```json
"url": "https://space.bilibili.com/{}",
"urlProbe": "https://api.bilibili.com/x/web-interface/card?mid={}"
```

用户点进去看到的是 `space.bilibili.com`，但判定用的是 API。
sherlock 只会请求 `urlProbe`，`url` 纯粹是给结果里显示用的。

### response_url：不存在时跳到别处

```json
"errorType": "response_url",
"errorUrl": "https://packagist.org/search/?q={}&reason=vendor_not_found"
```

这种情况下 sherlock 会 `allow_redirects=False`，看有没有跳到 `errorUrl`。
用它的时候注意：**不能同时用 status_code**，因为阻止了重定向之后状态码语义会变。

---

## WAF 指纹

sherlock 里硬编码了一组 WAF 指纹（Cloudflare / AWS / PerimeterX），
命中就标成 `WAF` 而不是 `AVAILABLE`，避免把「被墙了」当成「账号不存在」：

```python
WAFHitMsgs = [
    r'.loading-spinner{visibility:hidden}body.no-js .challenge-running...',  # 2024-05-13 Cloudflare
    r'<span id="challenge-error-text">',                                    # 2024-11-11 Cloudflare
    r'AwsWafIntegration.forceRefreshToken',                                 # 2024-11-11 Cloudfront
    r'{return l.onPageView}}),Object.defineProperty(r,"perimeterxIdentifiers",{enumerable:',
]
```

所以一个站如果老是返回 `WAF`，那不是数据写错了，是站点在挡你。
国内站点的风控页（豆瓣的 `sec.douban.com`、知乎的 403 页）**不在**这个列表里，
所以表现为「判断结果正常但偶尔抽风」——这是本仓库把豆瓣标注为「别批量扫」的原因。
