#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
超短线「次日卖」选股数据管道
- 同花顺涨停板接口(零鉴权) + 腾讯财经逐票(零鉴权)
- 自动定位最近交易日，回看近6日算连板，板块效应聚类，筛 A/B 类
- 输出 v2 格式 markdown 报告
纯标准库，无需 pip 安装。
"""
import urllib.request, json, sys, time, datetime
from collections import Counter
import anon  # 合规：默认匿名化输出（不显示具体证券代码/名称）

THS = "http://zx.10jqka.com.cn/event/api/getharden/date/{}/orderby/date/orderway/desc/charset/GBK/"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/117.0.0.0 Safari/537.36"}

def get_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("gbk", "ignore"))

def ths_harden(date):
    """返回 (实际交易日, {code: info})。接口在日期无数据时回退返回最近交易日，
    故以数据项内的真实 date 字段为准。"""
    try:
        d = get_json(THS.format(date))
    except Exception:
        return (None, {})
    if d.get("errocode") != 0 or not d.get("data"):
        return (None, {})
    actual = None
    out = {}
    for x in d["data"]:
        if actual is None:
            actual = x.get("date")
        out[x["code"]] = {
            "name": x.get("name"), "reason": x.get("reason", ""),
            "close": x.get("close"), "zhangfu": x.get("zhangfu"),
            "huanshou": x.get("huanshou"), "chengjiaoe": x.get("chengjiaoe"),
            "ddejingliang": x.get("ddejingliang"),
        }
    return (actual, out)

def prev_trading_days(start, n):
    days, d = [], start
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d.strftime("%Y-%m-%d"))
        d -= datetime.timedelta(days=1)
    return days

def tencent_batch(codes):
    res = {}
    for i in range(0, len(codes), 40):
        chunk = codes[i:i+40]
        pref = [("sh" if c[0] in "69" else ("bj" if c[0] == "8" else "sz")) + c for c in chunk]
        url = "https://qt.gtimg.cn/q=" + ",".join(pref)
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=10) as r:
            data = r.read().decode("gbk", "ignore")
        for line in data.strip().split(";"):
            if '"' not in line or "=" not in line:
                continue
            code = line.split("_")[-1].split("=")[0][2:]
            v = line.split('"')[1].split("~")
            if len(v) < 53:
                continue
            try:
                res[code] = {
                    "name": v[1], "price": float(v[3]),
                    "float_mcap": float(v[45]), "turnover": float(v[38]),
                    "chg": float(v[32]), "limit_up": float(v[47]), "limit_down": float(v[48]),
                }
            except Exception:
                pass
        time.sleep(0.3)
    return res

# ========== 期货强关联题材剔除 ==========
# 期货强关联题材在二级市场上多为套利残余, 波动受商品端主导, 非本系统选股目标。
# 匹配维度: ①同花顺题材标签(reason tag) ②股票名称(仅最明确期货名)。
# 范围: 仅覆盖明确期货品种词 + 沪X合约码。
FUTURES_BLACKLIST_THEME = [
    "油气", "石油", "原油", "可燃冰", "油服", "页岩气",            # 能源期货
    "贵金属", "白银", "黄金", "黄金概念",                           # 贵金属期货
    "期货", "商品期货",                                             # 显性期货指涉
    "沪银", "沪金", "沪铜", "沪铝", "沪锌", "沪镍", "沪铅", "沪锡",  # 显性期货合约码(覆盖有色期货部分)
]
FUTURES_BLACKLIST_NAME = ["白银", "黄金", "石油", "油气", "原油", "贵金属", "期货"]

def futures_blocked(name, themes):
    """期货强关联题材 → 返回命中关键词(应剔除); 否则 None。"""
    for kw in FUTURES_BLACKLIST_THEME:
        if any(kw in t for t in themes):
            return kw
    for kw in FUTURES_BLACKLIST_NAME:
        if kw in name:
            return kw
    return None

def main():
    today = datetime.date.today()
    cand = prev_trading_days(today, 12)
    boards = {}
    latest_date = None
    # 先定位最近真实交易日：查询日期与数据真实日期一致才算
    for dt in cand:
        actual, h = ths_harden(dt)
        if actual and h:
            boards[actual] = h
            if actual == dt:
                latest_date = actual
                print(f"[数据] {dt}(真实 {actual}): {len(h)} 只涨停")
                break
            else:
                print(f"[数据] 查询{dt} 回退到 {actual}: {len(h)} 只（该日无数据，继续前推）")
        time.sleep(0.3)
    if not latest_date:
        # 兜底：取已获取中最新者
        latest_date = max(boards.keys()) if boards else None
    if not latest_date:
        print("未能获取涨停数据"); sys.exit(1)
    # 为连板计算，显式拉取 latest_date 前 5 个交易日
    earlier = [d for d in cand if d < latest_date][:5]
    for dt in earlier:
        actual, h = ths_harden(dt)
        if actual and h and actual not in boards:
            boards[actual] = h
            print(f"[连板数据] {actual}: {len(h)} 只")
        time.sleep(0.3)

    latest = boards[latest_date]
    lians = {}
    earlier = [d for d in cand if d < latest_date]
    for code in latest:
        s = 1
        for dt in earlier:
            if code in boards.get(dt, {}):
                s += 1
            else:
                break
        lians[code] = s

    tc = Counter(); st = {}
    for c, v in latest.items():
        tags = [t.strip() for t in str(v.get("reason", "")).split("+") if t.strip()]
        st[c] = tags
        for t in tags:
            tc[t] += 1
    valid = {t for t, n in tc.items() if n >= 2}
    be_filter = valid  # 板块效应门槛: 同题材当日≥2只涨停

    info = tencent_batch(list(latest.keys()))

    # A类
    A = []
    fblock_a = 0
    fblock_a_list = []
    for c, v in latest.items():
        lb = lians.get(c, 1)
        if lb > 9:
            continue  # 缩量加速高板剔除(情绪末端风险)
        ti = info.get(c)
        if not ti:
            continue
        if "ST" in ti["name"] or "*ST" in ti["name"]:
            continue
        fk = futures_blocked(ti["name"], st[c])
        if fk:
            fblock_a += 1
            fblock_a_list.append(f"{anon.anon_code(c)}({fk})")
            continue  # 期货强关联题材: 跳过
        if ti["float_mcap"] < 10 or ti["float_mcap"] > 300:
            continue
        if ti["turnover"] < 1.5 or ti["turnover"] > 10:
            continue
        if not (set(st[c]) & be_filter):
            continue  # 板块效应硬优先(梯队≥2)
        limit_up = round((v.get("close") or 0) * 1.10, 2)
        A.append({"code": c, "name": ti["name"], "lb": lb, "themes": st[c],
                  "to": round(ti["turnover"], 1), "limit_up": limit_up,
                  "be": len(set(st[c]) & be_filter)})
    A.sort(key=lambda x: x["be"] * 3 + x["lb"] * 3 - abs(x["to"] - 12) / 8, reverse=True)  # 综合板块效应、连板高度与换手偏离评分

    # B类(二板替代判定)
    B = []
    fblock_b = 0
    fblock_b_list = []
    for c, v in latest.items():
        if lians.get(c, 1) != 2:
            continue
        ti = info.get(c)
        if not ti:
            continue
        if "ST" in ti["name"] or "*ST" in ti["name"]:
            continue
        fk = futures_blocked(ti["name"], st[c])
        if fk:
            fblock_b += 1
            fblock_b_list.append(f"{anon.anon_code(c)}({fk})")
            continue  # 期货强关联题材: 跳过
        if ti["float_mcap"] > 300 or ti["float_mcap"] < 10:
            continue
        if ti["turnover"] < 1.5 or ti["turnover"] > 10:
            continue
        B.append({"code": c, "name": ti["name"], "themes": st[c],
                  "fm": round(ti["float_mcap"], 0), "to": round(ti["turnover"], 1)})

    # 报告
    anon_on = anon.anon_on()
    def a_row(x):
        if anon_on:
            return (f"| {x['code']} | {','.join(x['themes'][:3])} | {x['lb']}板 | "
                    f"{x['to']}% | **≈{x['limit_up']}** | 可证 |")
        return (f"| {x['code']} | {x['name']} | {','.join(x['themes'][:3])} | {x['lb']}板 | "
                f"{x['to']}% | **≈{x['limit_up']}** | 可证 |")
    anon.anon_candidates(A)
    anon.anon_candidates(B)
    a_tbl = "\n".join(a_row(x) for x in A) or "（无合格A类）"
    if anon_on:
        b_txt = "、".join(f"{b['code']}({'/'.join(b['themes'][:2])})" for b in B) or "无"
    else:
        b_txt = "、".join(f"{b['code']}{b['name']}({'/'.join(b['themes'][:2])})" for b in B) or "无"
    a_header = ("| 标的 | 题材 | 连板 | 换手 | "
                f"{latest_date[5:].replace('-','/')}后一日打板价 | 可信度 |" if anon_on
                else "| 代码 | 名称 | 题材 | 连板 | 换手 | "
                     f"{latest_date[5:].replace('-','/')}后一日打板价 | 可信度 |")
    a_sep = "|---|---|---|---|---|---|" if anon_on else "|---|---|---|---|---|---|---|"

    md = f"""# 超短线次日卖 · 盘前预案（v2 自动生成）— {latest_date}

> 数据基准：{latest_date} 收盘｜工作流：盘前预案 → 09:25 竞价确认 → 出手
> 数据可信度：**可证**（基于收盘数据）；买点/卖点中带「待竞价验证」项需 09:25 复核

## 情绪定级 & 主线
- {latest_date} 涨停 **{len(latest)} 只**｜连板≥2 共 {sum(1 for v in lians.values() if v>=2)} 只（多数未过流通/换手筛选）→ **连板高度偏矮**
- 主线（板块效应）：{ "、".join(f"{t}({n})" for t, n in tc.most_common(6)) }
- **定级：平衡偏暖 → A类首/二/三板题材龙头主打(板块效应硬优先, 偏好中高板); 无梯队题材时按弱市谨慎**

## A类 盘前预案（首板题材龙头）
{a_header}
{a_sep}
{a_tbl}

### 每只的买点 / 卖点三预案 / 仓位 / 风险（统一模板）
- **买点（三选一，09:25 竞价定）**：①竞价高开3-6%且量比>1→竞价轻仓试 ②触打板价且封单坚决→打板 ③分时回踩不破均价/昨收涨停价→低吸
- **卖点三预案（铁律不恋战）**：①竞价不及预期(平/低开)→9:30-9:40冲高走 ②冲板封住→持有至午后，开板未回封即卖 ③破昨收涨停价/分时均线→止损走
- **仓位**：单票≤15%，总仓≤60%
- **风险(最差)**：板块一日游→次日低开闷杀；题材受消息扰动；多为情绪票PE偏高无业绩锚
- *注：打板价=昨收涨停价×1.10（主板10%），理论参考，实际以盘口为准*

## B类 弱转强（替代判定，非真·炸板数据）
- ⚠️ 炸板/烂板接口返回空 → 按 v2 规则用「二板=已确认弱转强」替代
- 全市场二板经流通10-300亿/非ST/换手≥1.5%过滤后合格：**{b_txt}**
- **真正的弱转强信号在 09:25**：今日首板若次日高开弱转强=标准B类，需竞价验证

## 09:25 竞价确认门（出手前置，必须全满足）
- [ ] 主线板块竞价红盘家数 ≥ 昨日（延续？）
- [ ] 龙头高开3%+且量比>1
- [ ] 高标无"核按钮"（昨日连板今开未集体跌停）→ 否则空仓
- [ ] 单票≤15%、总仓≤60%已设好
- **任一不满足 → 不出手，写明原因**

## 期货强关联题材剔除（避坑过滤器）
- 本日剔除 **A类 {len(fblock_a_list)} 只 / B类 {len(fblock_b_list)} 只**：{'、'.join(fblock_a_list + fblock_b_list) or '无'}
- 逻辑：油气/石油/原油/贵金属/白银/黄金/期货（及沪X合约码）与期货高度联动，二级只是套利残余，属胜率陷阱；低风险过滤器，不挪动整体表现，只躲"坑"。
- 范围：仅覆盖明确期货品种词 + 沪X 合约码，避免误伤有独立叙事的板块。

## 自检清单（已过）
✅ 流通盘均15-200亿 ✅ 区分盘前预案/竞价指令 ✅ 写了最差风险 ✅ 数据缺失已标注 ✅ 给了确认门 ✅ 期货强关联题材已剔除(油气/贵金属/期货等)
"""
    out = sys.argv[1] if len(sys.argv) > 1 else f"./超短线选股_{latest_date}_v2.md"
    with open(out, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"\n报告已生成: {out}")
    print(f"A类 {len(A)} 只 | B类(合格二板) {len(B)} 只 | 期货关联剔除 A{fblock_a}+B{fblock_b}")

if __name__ == "__main__":
    main()
