# -*- coding: utf-8 -*-
"""合规匿名化层（默认开启）

法律风控：开源版**默认不输出具体证券代码与名称**，仅以稳定匿名标签（标的001…）
呈现方法论指标与聚合统计，避免构成「荐股 / 个券买卖建议」。

- 同一运行内，同一真实代码始终映射到同一标签（便于单份报告内跨表对照，但仍不含真实身份）。
- 本地自用需查看真实代码时，设置环境变量 `T1_SHOW_TICKERS=1`（仅限个人研究，
  请勿将含具体代码的输出公开传播）。

设计原则：只改「展示值」，绝不改动脚本内部的代码/名称作为字典键或跨表关联的逻辑，
因此不影响选股/打分/风控计算的正确性。
"""
import os

# 本地自用开关：设置 T1_SHOW_TICKERS=1 即关闭匿名化（显示真实代码）
_SHOW = os.environ.get("T1_SHOW_TICKERS", "") in ("1", "true", "True", "yes", "YES")

# 稳定映射：真实代码/名称 -> 匿名标签（同一运行内一致）
_MAP = {}
_SEQ = 0


def anon_on() -> bool:
    """当前是否处于匿名化模式（默认 True）。"""
    return not _SHOW


def _label(key) -> str:
    global _SEQ
    if key in _MAP:
        return _MAP[key]
    _SEQ += 1
    _MAP[key] = f"标的{_SEQ:03d}"
    return _MAP[key]


def anon_code(code) -> str:
    """返回代码的匿名标签；匿名关闭时原样返回。"""
    if not anon_on():
        return str(code)
    return _label(str(code))


def anon_candidates(cands):
    """对候选列表就地脱敏：将 代码/名称(code/name) 键的值统一替换为同一匿名标签，
    保留其余方法论字段。匿名关闭时原样返回。返回同一列表（便于链式调用）。"""
    if not anon_on() or not cands:
        return cands
    for c in cands:
        if not isinstance(c, dict):
            continue
        # 以代码为稳定标识；无代码时用名称
        identity = c.get("code") or c.get("代码") or c.get("name") or c.get("名称")
        if identity is None:
            continue
        label = _label(str(identity))
        for k in ("代码", "名称", "code", "name"):
            if k in c:
                c[k] = label
    return cands
