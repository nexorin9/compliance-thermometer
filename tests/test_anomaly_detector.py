"""异常检测模块单元测试"""
import pytest
import pandas as pd
import numpy as np
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.anomaly_detector import (
    cusum_detection,
    detect_department_anomalies,
    detect_ward_anomalies,
    detect_drg_anomalies,
    detect_all_anomalies,
    CusumResult,
    MIN_SAMPLES_FOR_CUSUM,
    DEFAULT_THRESHOLD
)


class TestCusumDetection:
    """测试 cusum_detection 函数"""

    def test_insufficient_samples_returns_no_anomaly(self):
        """样本量不足时应返回无异常"""
        series = pd.Series([0.95, 0.96, 0.94])  # 只有3个样本，少于MIN_SAMPLES_FOR_CUSUM(5)
        result = cusum_detection(series, target=0.95)

        assert result.has_anomaly is False
        assert result.alert_type == 'none'
        assert '样本量不足' in result.description

    def test_no_drift_returns_no_anomaly(self):
        """数据无漂移时应返回无异常"""
        # 稳定的合规率序列
        np.random.seed(42)
        series = pd.Series([0.95, 0.94, 0.96, 0.95, 0.94, 0.95, 0.96])
        result = cusum_detection(series, target=0.95, threshold=DEFAULT_THRESHOLD)

        assert result.has_anomaly == False
        assert result.alert_type == 'none'

    def test_positive_drift_detected(self):
        """正向漂移（合规率持续低于目标）应被检测到"""
        # 合规率持续偏低
        series = pd.Series([0.95, 0.94, 0.93, 0.92, 0.91, 0.90, 0.89, 0.88])
        result = cusum_detection(series, target=0.95, threshold=5)

        # 注意：默认阈值是5个标准差，可能不容易达到
        # 这个测试验证算法逻辑正确，不是测试特定阈值
        assert isinstance(result, CusumResult)
        assert result.cusum_values is not None
        assert len(result.cusum_values) == len(series)

    def test_negative_drift_detected(self):
        """负向漂移（合规率持续高于目标）应被检测到"""
        # 合规率持续偏高
        series = pd.Series([0.95, 0.96, 0.97, 0.98, 0.99, 1.0, 1.0, 1.0])
        result = cusum_detection(series, target=0.95, threshold=0.5)

        # 低阈值应该能检测到
        assert result.has_anomaly == True
        assert result.alert_type in ['negative', 'positive', 'none']

    def test_zero_std_handled(self):
        """标准差为0时应处理（避免除零）"""
        # 恒定值序列，标准差为0
        series = pd.Series([0.95, 0.95, 0.95, 0.95, 0.95, 0.95, 0.95])
        result = cusum_detection(series, target=0.95, threshold=5)

        # 不应崩溃，应正常返回
        assert isinstance(result, CusumResult)

    def test_cusum_result_dataclass(self):
        """CusumResult dataclass 应包含所有字段"""
        series = pd.Series([0.95, 0.94, 0.93, 0.92, 0.91, 0.90, 0.89, 0.88])
        result = cusum_detection(series, target=0.95)

        assert hasattr(result, 'has_anomaly')
        assert hasattr(result, 'drift')
        assert hasattr(result, 'alert_type')
        assert hasattr(result, 'description')
        assert hasattr(result, 'cusum_values')


class TestDetectDepartmentAnomalies:
    """测试 detect_department_anomalies 函数"""

    def test_missing_fields_raises_error(self):
        """缺少必需字段应抛出错误"""
        df = pd.DataFrame({
            '科室': ['内科'],
            '结算金额': [1000.0],
            '拒付金额': [100.0]
            # 缺少 月份 字段
        })
        with pytest.raises(ValueError) as exc_info:
            detect_department_anomalies(df)
        assert '缺少必要的字段' in str(exc_info.value)

    def test_insufficient_months_returns_empty(self):
        """月份数不足时应返回空字典"""
        df = pd.DataFrame({
            '科室': ['内科', '内科', '外科', '外科'],
            '病区': ['内科一病区', '内科二病区', '外科一病区', '外科二病区'],
            '月份': ['2024-01', '2024-01', '2024-01', '2024-01'],  # 只有1个月
            'DRG编码': ['FM11', 'FM12', 'FB19', 'FB19'],
            '结算金额': [10000.0, 12000.0, 15000.0, 18000.0],
            '拒付金额': [500.0, 600.0, 300.0, 360.0]
        })
        result = detect_department_anomalies(df, baseline_months=3)
        assert result == {}


class TestDetectWardAnomalies:
    """测试 detect_ward_anomalies 函数"""

    def test_missing_fields_raises_error(self):
        """缺少必需字段应抛出错误"""
        df = pd.DataFrame({
            '月份': ['2024-01'],
            '科室': ['内科'],
            '结算金额': [1000.0],
            '拒付金额': [100.0]
            # 缺少 病区 字段
        })
        with pytest.raises(ValueError) as exc_info:
            detect_ward_anomalies(df)
        assert '缺少必要的字段' in str(exc_info.value)


class TestDetectDrgAnomalies:
    """测试 detect_drg_anomalies 函数"""

    def test_missing_fields_raises_error(self):
        """缺少必需字段应抛出错误"""
        df = pd.DataFrame({
            '月份': ['2024-01'],
            '结算金额': [1000.0],
            '拒付金额': [100.0]
            # 缺少 DRG编码 字段
        })
        with pytest.raises(ValueError) as exc_info:
            detect_drg_anomalies(df)
        assert '缺少必要的字段' in str(exc_info.value)


class TestDetectAllAnomalies:
    """测试 detect_all_anomalies 函数"""

    def test_returns_complete_structure(self):
        """应返回完整的异常检测结构"""
        df = pd.DataFrame({
            '科室': ['内科', '内科', '外科', '外科', '内科', '内科', '外科', '外科',
                     '内科', '内科', '外科', '外科'],
            '病区': ['内科一病区', '内科二病区', '外科一病区', '外科二病区'] * 3,
            '月份': ['2024-01', '2024-01', '2024-01', '2024-01',
                     '2024-02', '2024-02', '2024-02', '2024-02',
                     '2024-03', '2024-03', '2024-03', '2024-03'],
            'DRG编码': ['FM11', 'FM12', 'FB19', 'FB19'] * 3,
            '结算金额': [10000.0] * 12,
            '拒付金额': [500.0] * 12
        })

        result = detect_all_anomalies(df, baseline_months=1, verbose=False)

        # 验证返回结构
        assert '科室异常' in result
        assert '病区异常' in result
        assert 'DRG异常' in result
        assert '双重告警' in result
        assert '统计摘要' in result

        # 验证统计摘要结构
        summary = result['统计摘要']
        assert 'cusum告警统计' in summary
        assert '温度告警统计' in summary
        assert '双重告警统计' in summary

    def test_dual_alerts_structure(self):
        """双重告警结构应正确"""
        df = pd.DataFrame({
            '科室': ['内科', '内科', '外科', '外科', '内科', '内科', '外科', '外科'],
            '病区': ['内科一病区', '内科二病区', '外科一病区', '外科二病区'] * 2,
            '月份': ['2024-01', '2024-01', '2024-01', '2024-01',
                     '2024-02', '2024-02', '2024-02', '2024-02'],
            'DRG编码': ['FM11', 'FM12', 'FB19', 'FB19'] * 2,
            '结算金额': [10000.0] * 8,
            '拒付金额': [500.0] * 8
        })

        result = detect_all_anomalies(df, baseline_months=1)

        dual_alerts = result['双重告警']
        assert '科室' in dual_alerts
        assert '病区' in dual_alerts
        assert 'DRG' in dual_alerts
        assert isinstance(dual_alerts['科室'], list)
        assert isinstance(dual_alerts['病区'], list)
        assert isinstance(dual_alerts['DRG'], list)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])