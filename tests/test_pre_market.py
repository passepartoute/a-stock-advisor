# -*- coding: utf-8 -*-
"""PreMarketPlanner 单元测试：动量门槛（require_positive_momentum）"""
import unittest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from strategies.pre_market import PreMarketPlanner


def make_result(code="600519", name="贵州茅台", advice="关注",
                momentum=0.2, with_factors=True):
    r = {
        "code": code, "name": name, "advice": advice,
        "latest_price": 50.0, "ma20": 48.0,
        "risk": {"stop_loss_price": 47.5, "target_price": 60.0,
                 "position_pct": 20, "support": None},
    }
    if with_factors:
        # 生产结构：analyze_stock 的 result["details"][因子]["score"]
        r["details"] = {
            "fundamental": {"score": 0.5},
            "technical": {"score": 0.3},
            "momentum": {"score": momentum},
            "capital_flow": {"score": 0.1},
            "chip_concentration": {"score": 0.2},
        }
    return r


class TestMomentumGate(unittest.TestCase):
    """动量因子 > 0 才生成挂单（2026-11-18 规则，背景：晶晨股份动量 -0.13
    仍被买入，次日止损 -4.4%）"""

    def _planner(self, enabled=True):
        cfg = {"pre_market_order": {"require_positive_momentum": enabled}}
        return PreMarketPlanner(cfg)

    def test_negative_momentum_skipped_when_enabled(self):
        p = self._planner(enabled=True)
        orders = p.generate_all([make_result(momentum=-0.13)])
        self.assertEqual(orders, [])
        self.assertEqual(len(p.skipped_momentum), 1)
        self.assertEqual(p.skipped_momentum[0]["code"], "600519")
        self.assertEqual(p.skipped_momentum[0]["momentum"], -0.13)

    def test_positive_momentum_passes_when_enabled(self):
        p = self._planner(enabled=True)
        orders = p.generate_all([make_result(momentum=0.2)])
        self.assertEqual(len(orders), 1)
        self.assertEqual(p.skipped_momentum, [])

    def test_zero_momentum_skipped(self):
        # 规则是严格大于 0：动量=0 也不挂单
        p = self._planner(enabled=True)
        orders = p.generate_all([make_result(momentum=0.0)])
        self.assertEqual(orders, [])
        self.assertEqual(len(p.skipped_momentum), 1)

    def test_missing_factors_skipped_when_enabled(self):
        # 缺因子数据时视为不满足（宁可错过，不可盲买）
        p = self._planner(enabled=True)
        orders = p.generate_all([make_result(with_factors=False)])
        self.assertEqual(orders, [])
        self.assertEqual(len(p.skipped_momentum), 1)

    def test_disabled_by_default(self):
        # 未开启时保持旧行为：动量为负照常挂单（向后兼容）
        p = PreMarketPlanner({})
        orders = p.generate_all([make_result(momentum=-0.13)])
        self.assertEqual(len(orders), 1)
        self.assertEqual(p.skipped_momentum, [])

    def test_flat_factors_structure_also_works(self):
        # 兼容扁平结构 result["factors"]["momentum"]（signals 归档格式）
        p = self._planner(enabled=True)
        r = make_result(momentum=-0.2)
        del r["details"]
        r["factors"] = {"momentum": -0.2}
        orders = p.generate_all([r])
        self.assertEqual(orders, [])
        self.assertEqual(len(p.skipped_momentum), 1)

    def test_gate_coexists_with_advice_filter(self):
        # 动量门槛与建议级别过滤独立：观望级股票本来也不挂单
        p = self._planner(enabled=True)
        orders = p.generate_all([
            make_result(code="000001", name="平安银行", advice="观望",
                        momentum=0.5),
            make_result(code="000002", name="万科A", advice="关注",
                        momentum=-0.1),
        ])
        self.assertEqual(orders, [])
        # 只有关注级且动量为负的进跳过名单（观望级走建议过滤，不动量名单）
        self.assertEqual(len(p.skipped_momentum), 1)
        self.assertEqual(p.skipped_momentum[0]["code"], "000002")


if __name__ == "__main__":
    unittest.main()
