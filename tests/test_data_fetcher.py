# -*- coding: utf-8 -*-
"""
DataFetcher 数据完整性校验测试
覆盖：akshare 股票列表必需列校验、数据源优先级与 akshare_enabled 开关
"""
import unittest
import pandas as pd
import sys
import os
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.data_fetcher import DataFetcher


class TestStockListAkshareIntegrity(unittest.TestCase):
    """_get_stock_list_akshare 必需列校验（2026-11 事故防护层 1）"""

    def _fetcher(self, spot_df):
        f = DataFetcher(data_source="auto", akshare_enabled=True)
        with mock.patch.object(
            sys.modules["utils.data_fetcher"].ak, "stock_zh_a_spot_em",
            return_value=spot_df,
        ):
            return f._get_stock_list_akshare()

    def test_missing_industry_column_returns_empty(self):
        """缺"所属行业"列时必须视为获取失败（返回空），让上层降级到 tushare"""
        spot = pd.DataFrame({
            "代码": ["000001"], "名称": ["平安银行"],
            "总市值": [5e10], "最新价": [10.0],
        })
        result = self._fetcher(spot)
        self.assertTrue(result.empty)

    def test_missing_market_cap_returns_empty(self):
        """缺"总市值"列时同样视为获取失败"""
        spot = pd.DataFrame({
            "代码": ["000001"], "名称": ["平安银行"],
            "所属行业": ["银行"], "最新价": [10.0],
        })
        result = self._fetcher(spot)
        self.assertTrue(result.empty)

    def test_complete_columns_returned(self):
        """必需列齐全时正常返回"""
        spot = pd.DataFrame({
            "代码": ["000001"], "名称": ["平安银行"],
            "所属行业": ["银行"], "总市值": [5e10], "最新价": [10.0],
        })
        result = self._fetcher(spot)
        self.assertEqual(len(result), 1)
        self.assertIn("所属行业", result.columns)


class TestSourcePriorityAndToggle(unittest.TestCase):
    """数据源优先级（tushare > akshare）与 akshare_enabled 开关"""

    def _stub_fetcher(self, data_source, akshare_enabled):
        calls = []

        class Stub(DataFetcher):
            def _get_stock_list_tushare(self):
                calls.append("tushare")
                return pd.DataFrame()

            def _get_stock_list_akshare(self):
                calls.append("akshare")
                return pd.DataFrame({"代码": ["1"]})

            def _get_mock_stock_list(self):
                calls.append("mock")
                return pd.DataFrame()

        return Stub(data_source=data_source,
                    akshare_enabled=akshare_enabled), calls

    def test_auto_tushare_first_when_akshare_enabled(self):
        f, calls = self._stub_fetcher("auto", True)
        f.get_stock_list()
        self.assertEqual(calls, ["tushare", "akshare"])

    def test_auto_skips_akshare_when_disabled(self):
        f, calls = self._stub_fetcher("auto", False)
        f.get_stock_list()
        self.assertNotIn("akshare", calls)

    def test_explicit_akshare_falls_back_to_tushare_when_disabled(self):
        f, calls = self._stub_fetcher("akshare", False)
        f.get_stock_list()
        self.assertNotIn("akshare", calls)
        self.assertIn("tushare", calls)


class TestBriefingAkshareRename(unittest.TestCase):
    """akshare 1.20.41 将 stock_info_global_* 更名为 stock_news_global_*，
    四个全球快讯源需兼容新旧命名（2026-12-11 AI 宏观解读消失根因）"""

    def _em_df(self):
        return pd.DataFrame({
            "标题": ["半导体景气度上行"],
            "摘要": ["中芯国际三季报超预期"],
            "发布时间": ["2026-12-11 08:00:00"],
            "链接": ["http://example.com"],
        })

    def test_new_names_used(self):
        from types import SimpleNamespace
        fake_ak = SimpleNamespace(
            stock_news_global_em=lambda: self._em_df(),
            stock_news_global_sina=lambda: pd.DataFrame(
                {"时间": ["08:00"], "内容": ["美股收涨"]}),
            stock_news_global_ths=lambda: pd.DataFrame(
                {"标题": ["政策利好"], "内容": ["两部门发文"],
                 "发布时间": ["08:00"], "链接": [""]}),
            stock_news_global_futu=lambda: pd.DataFrame(
                {"标题": ["港股动态"], "内容": ["恒指高开"],
                 "发布时间": ["08:00"], "链接": [""]}),
        )
        f = DataFetcher(data_source="tushare")
        with mock.patch("utils.data_fetcher.ak", fake_ak):
            self.assertEqual(f._fetch_em_global()[0]["内容"], "中芯国际三季报超预期")
            self.assertEqual(f._fetch_sina_global()[0]["内容"], "美股收涨")
            self.assertEqual(f._fetch_ths_live()[0]["内容"], "两部门发文")
            self.assertEqual(f._fetch_futu_global()[0]["内容"], "恒指高开")

    def test_legacy_names_fallback(self):
        from types import SimpleNamespace
        fake_ak = SimpleNamespace(stock_info_global_em=lambda: self._em_df())
        f = DataFetcher(data_source="tushare")
        with mock.patch("utils.data_fetcher.ak", fake_ak):
            recs = f._fetch_em_global()
            self.assertEqual(len(recs), 1)
            self.assertEqual(recs[0]["标题"], "半导体景气度上行")

    def test_missing_both_names_raises_for_wrapper_to_log(self):
        # 底层方法抛 AttributeError，由上层 _fetch_briefing_source 捕获并降级为空
        from types import SimpleNamespace
        f = DataFetcher(data_source="tushare")
        with mock.patch("utils.data_fetcher.ak", SimpleNamespace()):
            with self.assertRaises(AttributeError):
                f._fetch_em_global()
            with self.assertRaises(AttributeError):
                f._fetch_sina_global()


if __name__ == "__main__":
    unittest.main()
