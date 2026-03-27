"""数据加载模块单元测试"""
import pytest
import pandas as pd
import numpy as np
from pathlib import Path
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.data_loader import (
    load_settlement_data,
    validate_data,
    convert_data_types,
    clean_data,
    get_data_summary,
    DataValidationError,
    DataLoadError,
    REQUIRED_FIELDS
)


class TestValidateData:
    """测试 validate_data 函数"""

    def test_valid_data_passes(self):
        """有效数据应通过验证"""
        df = pd.DataFrame({
            '科室': ['内科', '外科'],
            '病区': ['内科病区1', '外科病区1'],
            '月份': ['2024-01', '2024-01'],
            'DRG编码': ['FM11', 'FB19'],
            '结算金额': [1000.0, 2000.0],
            '拒付金额': [100.0, 200.0]
        })
        # 不应抛出异常
        validate_data(df)

    def test_missing_required_field_raises_error(self):
        """缺少必需字段应抛出错误"""
        df = pd.DataFrame({
            '科室': ['内科'],
            '病区': ['内科病区1'],
            # 缺少其他必需字段
        })
        with pytest.raises(DataValidationError) as exc_info:
            validate_data(df)
        assert '缺少必需字段' in str(exc_info.value)

    def test_empty_dataframe_raises_error(self):
        """空数据框应抛出错误"""
        df = pd.DataFrame()
        with pytest.raises(DataValidationError) as exc_info:
            validate_data(df)
        assert '数据为空' in str(exc_info.value)


class TestConvertDataTypes:
    """测试 convert_data_types 函数"""

    def test_amount_fields_converted_to_numeric(self):
        """金额字段应转换为数值型"""
        df = pd.DataFrame({
            '科室': ['内科'],
            '病区': ['内科病区1'],
            '月份': ['2024-01'],
            'DRG编码': ['FM11'],
            '结算金额': ['1000'],  # 字符串
            '拒付金额': ['100']    # 字符串
        })
        result = convert_data_types(df)
        assert pd.api.types.is_numeric_dtype(result['结算金额'])
        assert pd.api.types.is_numeric_dtype(result['拒付金额'])

    def test_non_numeric_converted_to_nan(self):
        """无法转换为数值的字段应变为NaN"""
        df = pd.DataFrame({
            '科室': ['内科'],
            '病区': ['内科病区1'],
            '月份': ['2024-01'],
            'DRG编码': ['FM11'],
            '结算金额': ['invalid'],
            '拒付金额': ['100']
        })
        result = convert_data_types(df)
        assert pd.isna(result.loc[0, '结算金额'])


class TestCleanData:
    """测试 clean_data 函数"""

    def test_negative_amounts_set_to_zero(self):
        """负数金额应设为0"""
        df = pd.DataFrame({
            '科室': ['内科', '外科'],
            '病区': ['内科病区1', '外科病区1'],
            '月份': ['2024-01', '2024-01'],
            'DRG编码': ['FM11', 'FB19'],
            '结算金额': [-100.0, 1000.0],
            '拒付金额': [50.0, -50.0]
        })
        result = clean_data(df)
        assert result.loc[0, '结算金额'] == 0
        assert result.loc[1, '拒付金额'] == 0

    def test_missing_key_fields_rows_removed(self):
        """关键字段为空的行应被删除"""
        df = pd.DataFrame({
            '科室': ['内科', None, '外科'],
            '病区': ['内科病区1', '内科病区2', None],
            '月份': ['2024-01', '2024-01', '2024-01'],
            'DRG编码': ['FM11', 'FB19', 'FC21'],
            '结算金额': [1000.0, 2000.0, 3000.0],
            '拒付金额': [100.0, 200.0, 300.0]
        })
        result = clean_data(df)
        assert len(result) == 1  # 只有第一行保留

    def test_missing_amount_filled_with_zero(self):
        """缺失的金额字段应填充为0"""
        df = pd.DataFrame({
            '科室': ['内科', '外科'],
            '病区': ['内科病区1', '外科病区1'],
            '月份': ['2024-01', '2024-01'],
            'DRG编码': ['FM11', 'FB19'],
            '结算金额': [1000.0, None],
            '拒付金额': [100.0, None]
        })
        result = clean_data(df)
        assert result.loc[1, '结算金额'] == 0
        assert result.loc[1, '拒付金额'] == 0


class TestGetDataSummary:
    """测试 get_data_summary 函数"""

    def test_summary_contains_correct_keys(self):
        """摘要应包含所有必需的键"""
        df = pd.DataFrame({
            '科室': ['内科', '外科', '内科'],
            '病区': ['内科病区1', '外科病区1', '内科病区2'],
            '月份': ['2024-01', '2024-01', '2024-02'],
            'DRG编码': ['FM11', 'FB19', 'FM11'],
            '结算金额': [1000.0, 2000.0, 1500.0],
            '拒付金额': [100.0, 200.0, 150.0]
        })
        summary = get_data_summary(df)

        expected_keys = [
            'total_records', 'departments', 'wards',
            'drg_codes', 'months', 'total_amount', 'total_rejection'
        ]
        for key in expected_keys:
            assert key in summary

    def test_summary_values_correct(self):
        """摘要数值应正确"""
        df = pd.DataFrame({
            '科室': ['内科', '外科'],
            '病区': ['内科病区1', '外科病区1'],
            '月份': ['2024-01', '2024-01'],
            'DRG编码': ['FM11', 'FB19'],
            '结算金额': [1000.0, 2000.0],
            '拒付金额': [100.0, 200.0]
        })
        summary = get_data_summary(df)

        assert summary['total_records'] == 2
        assert summary['departments'] == 2
        assert summary['wards'] == 2
        assert summary['drg_codes'] == 2
        assert summary['months'] == 1
        assert summary['total_amount'] == 3000.0
        assert summary['total_rejection'] == 300.0


class TestLoadSettlementData:
    """测试 load_settlement_data 函数"""

    def test_file_not_found_raises_error(self):
        """文件不存在应抛出错误"""
        with pytest.raises(DataLoadError) as exc_info:
            load_settlement_data('/nonexistent/path/file.csv')
        assert '文件不存在' in str(exc_info.value)

    def test_non_csv_file_raises_error(self):
        """非CSV文件应抛出错误"""
        import tempfile
        with tempfile.NamedTemporaryFile(suffix='.txt', delete=False) as f:
            f.write(b'test content')
            temp_path = f.name

        try:
            with pytest.raises(DataLoadError) as exc_info:
                load_settlement_data(temp_path)
            assert '文件格式错误' in str(exc_info.value)
        finally:
            os.unlink(temp_path)

    def test_valid_csv_loaded_successfully(self):
        """有效CSV应成功加载"""
        import tempfile

        content = """科室,病区,月份,DRG编码,结算金额,拒付金额
内科,内科病区1,2024-01,FM11,1000,100
外科,外科病区1,2024-01,FB19,2000,200
"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(content)
            temp_path = f.name

        try:
            result = load_settlement_data(temp_path)
            assert isinstance(result, pd.DataFrame)
            assert len(result) == 2
            assert '内科' in result['科室'].values
        finally:
            os.unlink(temp_path)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
