# Vibe-Trading（HKUDS / 中国香港大学）参考调研

> 调研日期：2026-07-18 ｜ 仓库：github.com/HKUDS/Vibe-Trading ｜ ⭐24.7k ｜ MIT ｜ Python3.11+ / FastAPI / React
> 触发：用户问"港大开源的 vibe trading 有没有可参考的 / 有没有数据库"
> 验证等级：🟢 主参考（高星学术团队、工程成熟、数据层设计可直接借鉴）

---

## 一、结论速览

1. **有"数据库"，而且是两层**：
   - **Local Data Bridge**（`local_loader.py`）：配置文件驱动，读 **CSV / Parquet / DuckDB** 本地文件 → 这才是真正的"本地库"。`~/.vibe-trading/data-bridge/config.yaml` 里把 symbol 映射到本地数据文件，支持列名重映射、日期格式、DuckDB SQL 查询、任意周期重采样（1m→1D）。
   - **本地缓存开关** `VIBE_TRADING_DATA_CACHE`：所有 7 个回测 loader（tushare/akshare/mootdx/yfinance/futu/okx/ccxt …）可缓存"已结算历史K线"到本地，重跑不再打网络。
2. **数据层 22 个源**，A股 fallback 链 = `tencent → mootdx → eastmoney → baostock → akshare → tushare → local`。**腾讯排第一**——独立验证了我们在沙箱"腾讯/新浪可达、东财被挡"的结论。
3. **461 因子库（factors/zoo）= 日频量化 alpha（Alpha101 / 国泰君安191 / Qlib158 / 学术）**，**与涨停板 T+1 超短正交**，不是本系统的缺口补丁（这点必须说清，别被星数带偏）。

---

## 二、有没有数据库？（直接回答）

**有，且设计得正好契合我们的痛点。**

### 2.1 Local Data Bridge（最值得借鉴的"本地库"）
源码 `agent/backtest/loaders/local_loader.py`：
- 支持三种本地存储：**CSV / Parquet / DuckDB**（DuckDB 只读连接 + 自定义 SQL）。
- 配置 `config.yaml` 把每个 symbol 映射到本地文件，可指定列名映射、日期格式。
- 自带 `_resample_to_interval`：本地文件任意粒度 → 请求周期（1m/5m/1D…），粗→细降采样用标准 OHLCV 聚合。
- `markets` 覆盖 us/a_share/hk/crypto/futures/forex/macro/fund，**A股可用**。

**与本系统的映射**：本地分钟 K 线库 + 聚合脚本的输出，**直接对齐成 Parquet/DuckDB + 一份 config.yaml**，就能用同一套"本地库"范式喂回测——比散装的 urllib 取数更稳、可缓存、可复现。

### 2.2 本地缓存（VIBE_TRADING_DATA_CACHE）
README 明确：所有回测 loader 可 opt-in 缓存已结算历史K线到本地。**这正是本项目取数层想做的事的"工程级正解"**——应抽象成统一本地缓存层，而非每个脚本各写缓存。

---

## 三、数据可达性对照（沙箱关键结论，被独立验证）

`agent/backtest/loaders/registry.py` 的 `FALLBACK_CHAINS`：

```python
"a_share": ["tencent", "mootdx", "eastmoney", "baostock", "akshare", "tushare", "local"]
```

- **A股默认首选 `tencent`**（即 `qt.gtimg.cn` 腾讯行情）→ 与我们沙箱实测"腾讯零鉴权可达"完全一致。
- 注释明确：eastmoney/sina/stooq/yahoo 是"unauthenticated public，必须礼貌限流（politely throttled）"→ 对应我们"东财 push2 被代理间歇挡、新浪可达"的体感。
- `mootdx` 排第二但**依赖本地装了通达信客户端**——沙箱环境没有，不可直接搬。

**结论**：我们在沙箱"腾讯/新浪为骨、东财靠运气"的取数策略，被这个 24.7k★ 学术项目从架构层面背书了。继续保持，**不要因为看到 tushare/akshare 就想切主源**。

---

## 四、有什么可以参考（按价值排序，诚实边界）

| 优先级 | 可借鉴点 | 对应系统缺口 | 落地动作 |
|---|---|---|---|
| 🟢 P0 | **Local Data Bridge 范式**（CSV/Parquet/DuckDB + config.yaml + 重采样） | 深历史分钟库接入散装、无统一本地库 | 聚合脚本输出对齐该格式；取数层加"本地库优先"开关 |
| 🟢 P1 | **A股腾讯优先 + 多级 fallback + 本地缓存** 工程范式 | 取数不稳、各脚本重复缓存 | 把"腾讯优先"写进取数规范；抽象统一本地缓存层替换散装缓存 |
| 🟡 P2 | `rsshub_events.py`（RSSHub 新闻/事件 loader） | 国内政策/题材舆情源缺口 | 探 RSSHub 可达性，若可达可补政策源 |
| ⚪ 仅参考 | 461 因子库（alpha101/gtja191/qlib158/学术） | **不直接补缺口** | 与涨停板T+1正交，仅作日后扩日频alpha的备查 |
| ⚪ 架构灵感 | 64个 SKILL.md / AST沙箱 / shadow_account（自身交易行为分析） | 无直接缺口 | 偶可翻 SKILL.md 结构；不跑AI生成回测代码，沙箱/影子账户暂不需要 |

---

## 五、诚实边界（必看，防被星数带偏）

1. **这是全栈 agent 平台（FastAPI+React+LLM+Swarm），很重**。**不整体搬**——只借"数据层设计"和"取数规范"两个具体点。
2. **factor zoo 不是本系统的菜**：Alpha101/GTJA191/Qlib158 全是**日频量化 alpha**（动量/价值/波动），与"涨停板/连板/封板质量/情绪周期"的 T+1 超短范式**正交**。别误以为 461 因子能补选股——它补的是另一种策略。
3. **mootdx 需本地通达信客户端**；akshare/eastmoney 在受限环境仍受代理限制，所以 A股实际可用的还是 **tencent/sina/local** 三件套。
4. **RSSHub 新闻源需另测可达性**，未验证前不写入核心路径。
5. 阈值/因子均**未经样本校准**，借鉴的是"架构口径"不是"数字"。

---

## 六、下一步的具体建议

1. **把聚合脚本的输出格式对齐 Local Data Bridge**：分钟库 → Parquet（或 DuckDB）+ `config.yaml` → 回测/regime 直接吃本地库，彻底解决"深历史"依赖网络的问题。
2. **取数规范加一条铁律**：A股 symbol → 腾讯为首选源，失败再降级新浪，最后本地库；东财仅作补充且加限流。
3. **抽象统一本地缓存层**（替换各脚本散装缓存），缓存键 = (symbol, interval, date_range)。

---

## 七、与已落地的对照

- 本系统 P0 封板质量因子用的是**涨停池快照字段**（炸板次数/封板资金/首封时间），与 Vibe-Trading 无关——它不含涨停板专用字段，故本仓库**不影响 P0 落地**。
- Vibe-Trading 的价值在**数据基础设施层**（本地库 + 取数规范），不在选股信号层。

---

## 八、深度补挖（2026-07-18 下午，全局 grep + 读 3 关键文件，未整库克隆）

> 方式：GitHub 服务器端 code search（等于全局 grep `limit_up`）+ 直接读 `behavioral-finance/SKILL.md`、`打板专题数据/同花顺涨跌停榜单.md`、`rsshub_events.py`。**未整库克隆**（57MB 沙箱太慢，且全局搜索已覆盖结论）。

### 8.1 全局 grep 结论：没有隐藏的涨停/连板/炸板因子
整库搜 `limit_up` 仅 **7 处命中**，且 **factors/zoo 因子库零命中**。7 处分布在：
- `skills/behavioral-finance/SKILL.md`（情绪指标用了 `limit_up_count`）
- `skills/tushare/references/股票数据/打板专题数据/`（打板数据 schema 文档）
- `skills/regulatory-knowledge/SKILL.md`（回测引擎的涨跌停不可成交规则）
- `tests/` 里 3 个价格限制单元测试

**→ 证伪"461 因子库里有专门涨停因子"的假设。** 那些因子全是通用日频 alpha，与涨停板 T+1 正交。克隆整库不会挖出隐藏信号。

### 8.2 🟢 行为金融复合情绪指标（直接验证 + 扩展我们的 sentiment_gauge / regime）
`agent/src/skills/behavioral-finance/SKILL.md` 给出**权重化的市场情绪分（0-100，50=中性）**：

```python
sentiment_components = {
    'turnover_ratio':    normalize(全市场换手率,       历史分位),  # 25%
    'margin_growth':     normalize(融资余额月增长,     历史分位),  # 25%
    'new_high_ratio':    normalize(创新高个股占比,     历史分位),  # 20%
    'limit_up_count':    normalize(涨停家数,          历史分位),  # 15%
    'fund_discount':     normalize(封基折价,          历史分位),  # 15% (反向)
}
# >80 极端贪婪→仓位<60%; 60-80 乐观; 40-60 中性; 20-40 悲观→逐步加仓; <20 极端恐惧→仓位>80%
```

**极端阈值（Vibe-Trading 公开披露，可作通用参考）**：
- 极端贪婪卖出（≥3 条）：上证 RSI(5)>90 / 全市场换手>3% / 融资周增>10% / **涨停家数>150** / 新开户周增>100%
- 极端恐惧买入（≥3 条）：上证 RSI(5)<15 / 全市场换手<0.5% / 融资周降>5% / **涨停<10 且跌停>50** / 封基折价>15%

**可借鉴映射**：
- 涨停家数 / 前5%成交占比等是情绪分的可量化输入，可作为情绪分框架的通用参考维度。
- 融资余额、创新高占比、封基折价等维度需额外数据源，当前环境未必可达。
- 任何阈值均须用自己样本自校准，不能直接照搬。

### 8.3 🟢 tushare `limit_list_ths`（同花顺涨跌停榜单）— 打板数据 schema（P0 封板率概念来源）
接口字段（每只票每日一行）：
| 字段 | 含义 | 我们现状 |
|---|---|---|
| `open_num` | 打开次数（=开板次数） | ✅ 东财涨停池 `zbcs` 已有 |
| `first_lu_time` / `last_lu_time` | 首次/最后涨停时间 | ✅ `fbrq` 已有 |
| `lu_desc` | 涨停原因/题材 | 🟡 同花顺板块近似 |
| `tag` / `status` | 涨停标签 / N连板·一字板 | ✅ 连板数已有 |
| `limit_order` / `limit_amount` | 封单量 / 封单额 | ✅ 封板资金/流通市值=封板比已有 |
| `lu_limit_order` | 最大封单 | 🟡 近似 |
| **`limit_up_suc_rate`** | **近一年涨停封板率** | ❌ **我们没有，最值钱** |

**最值钱的发现 = `limit_up_suc_rate`（个股级"历史上涨停封板成功率"）**：这正是我们 P0 `seal_quality_score` 想要的**历史校准维度**（目前是启发值分档）。dragon-quant 给的是**截面**封板质量，这个给的是**时间序列**封板率（该股一贯封得住吗）。
- **但需 tushare（8000 积分 token）— 沙箱不可达**。→ 概念参考：等用户发 2023 前 1-min 库 + 我们已有东财涨停池（~30天）后，可自己从历史算**粗略封板率**；若用户有 tushare token 则直接接该字段升级 P0。

### 8.4 🟡 `rsshub_events.py` — 确认是"基础设施"不是开箱新闻源
- `DEFAULT_FEEDS` 为**空**：源码注释"A built-in feed catalogue is intentionally omitted — RSSHub routes change and break, so feeds are always supplied explicitly in config"。→ **不提供现成新闻源**，必须自建 RSSHub 实例 + 配路由 + 中文 lexicon/LLM scorer（默认 lexicon 只认英文 beat/surge/soar…）。
- 值得学的**范式**：point-in-time-safe（盘后发布的事件顺延到下一交易日）+ 指数衰减 `event_score` 富化到价格帧。这是严谨的工程实践。
- **结论**：**不能开箱补我们的国内政策/题材舆情源**。我们坚持新浪 HTML 公告 + 频道流更实际；RSSHub 仅作远期"事件富化范式"参考。

### 8.5 本次深挖后的最终二分类
| 真正可复用 | 仅重/不可复用 |
|---|---|
| 🟢 行为金融复合情绪指标（权重+阈值）→ 校准 sentiment_gauge/regime | ⚪ 461 因子库（无涨停因子，正交） |
| 🟢 `limit_up_suc_rate` 概念 → P0 封板率历史校准方向 | ⚪ 整库克隆本身（无隐藏信号，勿浪费带宽） |
| 🟡 RSSHub 事件富化范式（point-in-time + 衰减） | 🔴 RSSHub 现成新闻源（需自建+中文scorer，不开箱） |
