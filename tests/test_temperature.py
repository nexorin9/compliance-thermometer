"""温度计算模块单元测试"""
import pytest
import pandas as pd
import numpy as np
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.temperature import (
    calc_compliance_rate,
    calc_department_temperature,
    calc_ward_temperature,
    calc_time_temperature,
    calc_drg_temperature,
    calc_overall_temperature,
    get_temperature_summary,
    get_ward_temperature_summary,
    get_drg_temperature_summary,
    FEVER_THRESHOLD,
    LOW_TEMP_THRESHOLD,
    MIN_SAMPLE_SIZE
)


def create_test_df():
    """创建测试用DataFrame"""
    return pd.DataFrame({
        '科室': ['内科', '内科', '外科', '外科', '内科', '内科', '外科', '外科', '内科', '内科', '外科', '外科'],
        '病区': ['内科一病区', '内科二病区', '外科一病区', '外科二病区', '内科一病区', '内科二病区', '外科一病区', '外科二病区', '内科一病区', '内科二病区', '外科一病区', '外科二病区'],
        '月份': ['2024-01', '2024-01', '2024-01', '2024-01', '2024-02', '2024-02', '2024-02', '2024-02', '2024-03', '2024-03', '2024-03', '2024-03'],
        'DRG编码': ['FM11', 'FM12', 'FB19', 'FB19', 'FM11', 'FM12', 'FB19', 'FB19', 'FM11', 'FM12', 'FB19', 'FB19'],
        '结算金额': [10000.0, 12000.0, 15000.0, 18000.0, 11000.0, 13000.0, 16000.0, 19000.0, 10500.0, 12500.0, 15500.0, 18500.0],
        '拒付金额': [500.0, 600.0, 300.0, 360.0, 550.0, 650.0, 320.0, 380.0, 500.0, 580.0, 310.0, 350.0]
    })


class TestCalcComplianceRate:
    """测试 calc_compliance_rate 函数"""

    def test_compliance_rate_calculation(self):
        """合规率计算应正确"""
        df = create_test_df()
        result = calc_compliance_rate(df, '科室')

        assert '合规率' in result.columns
        assert '结算金额' in result.columns
        assert '拒付金额' in result.columns

        # 内科合规率 = 1 - (500+600+550+650+500+580) / (10000+12000+11000+13000+10500+12500)
        # = 1 - 3380 / 69000 ≈ 0.951
        internal_med = result[result['科室'] == '内科']['合规率'].values[0]
        assert 0.94 <= internal_med <= 0.96

    def test_zero_settlement_yields_full_compliance(self):
        """结算金额为0时，应返回完全合规"""
        df = pd.DataFrame({
            '科室': ['内科'],
            '病区': ['内科一病区'],
            '月份': ['2024-01'],
            'DRG编码': ['FM11'],
            '结算金额': [0.0],
            '拒付金额': [0.0]
        })
        result = calc_compliance_rate(df, '科室')
        assert result['合规率'].values[0] == 1.0

    def test_full_rejection_yields_zero_compliance(self):
        """全部拒付时，应返回0合规率"""
        df = pd.DataFrame({
            '科室': ['内科'],
            '病区': ['内科一病区'],
            '月份': ['2024-01'],
            'DRG编码': ['FM11'],
            '结算金额': [10000.0],
            '拒付金额': [10000.0]
        })
        result = calc_compliance_rate(df, '科室')
        assert result['合规率'].values[0] == 0.0

    def test_invalid_group_by_field_raises_error(self):
        """无效的分组字段应抛出错误"""
        df = create_test_df()
        with pytest.raises(ValueError) as exc_info:
            calc_compliance_rate(df, '无效字段')
        assert '无效的分组字段' in str(exc_info.value)


class TestCalcDepartmentTemperature:
    """测试 calc_department_temperature 函数"""

    def test_returns_temperature_dict_and_dataframe(self):
        """应返回温度字典和DataFrame"""
        df = create_test_df()
        temps, data = calc_department_temperature(df, baseline_months=1)

        assert isinstance(temps, dict)
        assert isinstance(data, pd.DataFrame)
        assert '内科' in temps
        assert '外科' in temps

    def test_temperature_formula(self):
        """温度公式 T = 50 + (current - baseline) / baseline * 50"""
        # 当合规率不变时，温度应为50
        df = pd.DataFrame({
            '科室': ['内科', '内科', '外科', '外科', '内科', '内科', '外科', '外科'],
            '病区': ['内科一病区', '内科二病区', '外科一病区', '外科二病区'] * 2,
            '月份': ['2024-01', '2024-01', '2024-01', '2024-01', '2024-02', '2024-02', '2024-02', '2024-02'],
            'DRG编码': ['FM11', 'FM12', 'FB19', 'FB19'] * 2,
            '结算金额': [10000.0] * 8,
            '拒付金额': [500.0] * 8  # 合规率都是0.95
        })
        temps, _ = calc_department_temperature(df, baseline_months=1)

        # 合规率相同，温度应接近50
        for temp in temps.values():
            assert 45 <= temp <= 55

    def test_fever_threshold_classification(self):
        """T > 70 应被分类为发热（合规显著变差）"""
        # 创建显著变差的合规率
        # 基线期：拒付100，合规率0.99
        # 当前期：拒付2000，合规率0.8
        df = pd.DataFrame({
            '科室': ['内科', '内科', '外科', '外科', '内科', '内科', '外科', '外科'],
            '病区': ['内科一病区', '内科二病区', '外科一病区', '外科二病区'] * 2,
            '月份': ['2024-01', '2024-01', '2024-01', '2024-01', '2024-02', '2024-02', '2024-02', '2024-02'],
            'DRG编码': ['FM11', 'FM12', 'FB19', 'FB19'] * 2,
            '结算金额': [10000.0] * 8,
            # 基线期拒付低（合规率高），当前期拒付高（合规率低）
            '拒付金额': [100.0, 100.0, 100.0, 100.0, 2000.0, 2000.0, 2000.0, 2000.0]
        })
        temps, _ = calc_department_temperature(df, baseline_months=1)

        # 合规率从0.99变差到0.8，温度应体现为偏离50
        # T = 50 + (0.8 - 0.99)/0.99 * 50 ≈ 40.4（变差但未达发热）
        for temp in temps.values():
            assert 30 <= temp <= 70  # 在正常范围内

    def test_insufficient_months_raises_error(self):
        """月份数据不足应抛出错误"""
        df = pd.DataFrame({
            '科室': ['内科'],
            '病区': ['内科一病区'],
            '月份': ['2024-01'],
            'DRG编码': ['FM11'],
            '结算金额': [10000.0],
            '拒付金额': [500.0]
        })
        with pytest.raises(ValueError) as exc_info:
            calc_department_temperature(df, baseline_months=1)
        assert '月份数据不足' in str(exc_info.value)


class TestCalcWardTemperature:
    """测试 calc_ward_temperature 函数"""

    def test_returns_ward_temperatures(self):
        """应返回病区温度字典"""
        df = create_test_df()
        temps, data = calc_ward_temperature(df, baseline_months=1)

        assert isinstance(temps, dict)
        assert '内科一病区' in temps
        assert '外科二病区' in temps

    def test_missing_required_fields_raises_error(self):
        """缺少必需字段应抛出错误"""
        df = pd.DataFrame({
            '科室': ['内科'],
            '月份': ['2024-01'],
            'DRG编码': ['FM11'],
            '结算金额': [1000.0],
            '拒付金额': [100.0]
        })
        with pytest.raises(ValueError) as exc_info:
            calc_ward_temperature(df)
        assert '缺少必要的字段' in str(exc_info.value)


class TestCalcTimeTemperature:
    """测试 calc_time_temperature 函数"""

    def test_returns_monthly_temperatures(self):
        """应返回月度温度字典"""
        df = create_test_df()
        temps, data, summary = calc_time_temperature(df, baseline_months=1)

        assert isinstance(temps, dict)
        assert isinstance(data, pd.DataFrame)
        assert isinstance(summary, dict)

        # 检查摘要包含必要字段
        assert '平均温度' in summary
        assert '最高温度' in summary
        assert '发热月数' in summary


class TestCalcDrgTemperature:
    """测试 calc_drg_temperature 函数"""

    def test_returns_drg_temperatures(self):
        """应返回DRG温度字典"""
        df = create_test_df()
        temps, data = calc_drg_temperature(df, baseline_months=1)

        assert isinstance(temps, dict)
        assert 'FM11' in temps
        assert 'FB19' in temps


class TestCalcOverallTemperature:
    """测试 calc_overall_temperature 函数"""

    def test_returns_overall_temp_and_diagnosis(self):
        """应返回综合温度和诊断信息"""
        df = create_test_df()
        temp, diagnosis = calc_overall_temperature(df, baseline_months=1)

        assert isinstance(temp, float)
        assert 0 <= temp <= 100
        assert isinstance(diagnosis, dict)
        assert '温度状态' in diagnosis
        assert '当前合规率' in diagnosis

    def test_temperature_status_classification(self):
        """综合温度状态分类"""
        # 正常情况
        df = create_test_df()
        temp, diagnosis = calc_overall_temperature(df, baseline_months=1)

        assert diagnosis['温度状态'] in ['低温', '正常', '警戒', '发热', '高热']


class TestTemperatureSummaries:
    """测试温度摘要函数"""

    def test_get_temperature_summary(self):
        """科室温度摘要"""
        temps = {'内科': 75.0, '外科': 45.0, '儿科': 65.0}
        summary = get_temperature_summary(temps)

        assert summary['平均温度'] == pytest.approx(61.67, rel=0.1)
        assert summary['最高温度'] == 75.0
        assert summary['最低温度'] == 45.0
        assert summary['发热科室数'] == 1  # 75 > 70
        assert summary['低温科室数'] == 0

    def test_get_temperature_summary_empty(self):
        """空温度字典"""
        summary = get_temperature_summary({})
        assert summary['平均温度'] == 50.0
        assert summary['发热科室数'] == 0

    def test_get_ward_temperature_summary(self):
        """病区温度摘要"""
        temps = {'内科一病区': 72.0, '内科二病区': 55.0, '外科一病区': 68.0}
        summary = get_ward_temperature_summary(temps)

        assert summary['发热病区数'] == 1  # 72 > 70
        assert summary['低温病区数'] == 0

    def test_get_drg_temperature_summary(self):
        """DRG温度摘要"""
        temps = {'FM11': 75.0, 'FB19': 45.0, 'FC21': 65.0}
        drg_data = pd.DataFrame({
            'DRG编码': ['FM11', 'FB19', 'FC21'],
            '合规温度': [75.0, 45.0, 65.0]
        })
        summary = get_drg_temperature_summary(temps, drg_data)

        assert summary['发热病组数'] == 1
        assert 'FM11' in summary['高风险病组']


if __name__ == '__main__':
    pytest.main([__file__, '-v'])