"""完整流程集成测试"""
import pytest
import pandas as pd
import numpy as np
import tempfile
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.data_loader import load_settlement_data, DataLoadError
from src.temperature import (
    calc_department_temperature,
    calc_ward_temperature,
    calc_time_temperature,
    calc_drg_temperature,
    calc_overall_temperature
)
from src.anomaly_detector import detect_all_anomalies
from src.analyzer import analyze_settlement


def create_test_csv():
    """创建测试用临时CSV文件"""
    content = """科室,病区,月份,DRG编码,结算金额,拒付金额
内科,内科一病区,2024-01,FM11,10000.0,500.0
内科,内科二病区,2024-01,FM12,12000.0,600.0
外科,外科一病区,2024-01,FB19,15000.0,300.0
外科,外科二病区,2024-01,FB19,18000.0,360.0
内科,内科一病区,2024-02,FM11,11000.0,550.0
内科,内科二病区,2024-02,FM12,13000.0,650.0
外科,外科一病区,2024-02,FB19,16000.0,320.0
外科,外科二病区,2024-02,FB19,19000.0,380.0
内科,内科一病区,2024-03,FM11,10500.0,500.0
内科,内科二病区,2024-03,FM12,12500.0,580.0
外科,外科一病区,2024-03,FB19,15500.0,310.0
外科,外科二病区,2024-03,FB19,18500.0,350.0
"""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
        f.write(content)
        return f.name


class TestEndToEndPipeline:
    """端到端流程测试"""

    def test_load_data_and_calculate_temperatures(self):
        """加载数据并计算所有温度"""
        csv_path = create_test_csv()
        try:
            # 1. 加载数据
            df = load_settlement_data(csv_path)
            assert len(df) == 12
            assert '内科' in df['科室'].values

            # 2. 计算各维度温度
            dept_temps, dept_data = calc_department_temperature(df, baseline_months=1)
            assert isinstance(dept_temps, dict)
            assert len(dept_temps) >= 2  # 至少有内科和外科

            ward_temps, ward_data = calc_ward_temperature(df, baseline_months=1)
            assert isinstance(ward_temps, dict)
            assert len(ward_temps) >= 4  # 至少有4个病区

            month_temps, monthly_data, time_summary = calc_time_temperature(df, baseline_months=1)
            assert isinstance(month_temps, dict)
            assert len(month_temps) == 3  # 3个月

            drg_temps, drg_data = calc_drg_temperature(df, baseline_months=1)
            assert isinstance(drg_temps, dict)
            assert len(drg_temps) >= 3  # 至少3个DRG编码

            overall_temp, diagnosis = calc_overall_temperature(df, baseline_months=1)
            assert isinstance(overall_temp, float)
            assert 0 <= overall_temp <= 100
            assert '温度状态' in diagnosis

        finally:
            os.unlink(csv_path)

    def test_full_analyze_settlement_pipeline(self):
        """完整分析流程"""
        csv_path = create_test_csv()
        try:
            with tempfile.NamedTemporaryFile(suffix='.html', delete=False) as out:
                output_path = out.name

            try:
                # 完整分析流程
                result = analyze_settlement(
                    csv_path=csv_path,
                    baseline_months=1,
                    output_path=output_path,
                    quiet=True
                )

                # 验证返回结果结构
                assert 'overall_temperature' in result
                assert 'department_temps' in result
                assert 'ward_temps' in result
                assert 'month_temps' in result
                assert 'drg_temps' in result
                assert 'anomaly_result' in result
                assert 'diagnosis' in result

                # 验证数据摘要
                assert 'total_records' in result['data_summary']
                assert result['data_summary']['departments'] == 2

                # 验证发热区域
                assert 'fever_zones' in result

                # 验证生成的报告文件
                assert os.path.exists(output_path)

            finally:
                if os.path.exists(output_path):
                    os.unlink(output_path)

        finally:
            os.unlink(csv_path)

    def test_cusum_anomaly_detection_in_pipeline(self):
        """CUSUM异常检测集成"""
        csv_path = create_test_csv()
        try:
            df = load_settlement_data(csv_path)
            result = detect_all_anomalies(df, baseline_months=1, verbose=False)

            # 验证结构
            assert '统计摘要' in result
            summary = result['统计摘要']
            assert 'cusum告警统计' in summary
            assert '双重告警统计' in summary

        finally:
            os.unlink(csv_path)


class TestDataValidationEdgeCases:
    """数据验证边界情况"""

    def test_empty_csv_raises_error(self):
        """空CSV应抛出错误"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write('')  # 空文件
            csv_path = f.name

        try:
            with pytest.raises(DataLoadError):
                load_settlement_data(csv_path)
        finally:
            os.unlink(csv_path)

    def test_missing_required_columns(self):
        """缺少必需列应抛出错误"""
        content = """科室,结算金额
内科,10000.0
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(content)
            csv_path = f.name

        try:
            with pytest.raises(Exception):  # DataLoadError or DataValidationError
                load_settlement_data(csv_path)
        finally:
            os.unlink(csv_path)


class TestTemperatureThresholds:
    """温度阈值测试"""

    def test_fever_threshold_is_70(self):
        """发热阈值应为70"""
        from src.temperature import FEVER_THRESHOLD
        assert FEVER_THRESHOLD == 70

    def test_low_temp_threshold_is_30(self):
        """低温阈值应为30"""
        from src.temperature import LOW_TEMP_THRESHOLD
        assert LOW_TEMP_THRESHOLD == 30


if __name__ == '__main__':
    pytest.main([__file__, '-v'])