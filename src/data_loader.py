"""数据加载和验证模块 - 医保结算合规温度计"""
import logging
import pandas as pd
import numpy as np
from pathlib import Path

from src.logger import DataValidationError, DataLoadError, get_logger, format_business_error

# 获取数据加载模块的日志器
logger = get_logger('data')


# 必需的字段列表
REQUIRED_FIELDS = [
    '科室',
    '病区',
    '月份',
    'DRG编码',
    '结算金额',
    '拒付金额'
]

# 字段中文名称映射（用于错误提示）
FIELD_NAMES = {
    '科室': '科室',
    '病区': '病区',
    '月份': '月份',
    'DRG编码': 'DRG编码',
    '结算金额': '结算金额',
    '拒付金额': '拒付金额'
}


def load_settlement_data(csv_path, verbose: bool = False):
    """加载医保结算明细CSV文件

    Args:
        csv_path: CSV文件路径
        verbose: 是否输出详细日志

    Returns:
        pandas.DataFrame: 加载的数据

    Raises:
        DataLoadError: 文件加载失败
        DataValidationError: 数据验证失败
    """
    if verbose:
        logger.setLevel(logging.DEBUG)

    logger.info(f'开始加载数据文件: {csv_path}')
    path = Path(csv_path)

    if not path.exists():
        logger.error(f'文件不存在: {csv_path}')
        raise DataLoadError(f"文件不存在: {csv_path}")

    if not path.suffix.lower() == '.csv':
        logger.error(f'文件格式错误: 期望CSV文件，实际为 {path.suffix}')
        raise DataLoadError(f"文件格式错误: 期望CSV文件，实际为 {path.suffix}")

    try:
        # 尝试不同编码
        for encoding in ['utf-8', 'gbk', 'gb2312', 'gb18030']:
            try:
                logger.debug(f'尝试使用 {encoding} 编码读取文件...')
                df = pd.read_csv(csv_path, encoding=encoding)
                logger.debug(f'成功使用 {encoding} 编码读取文件')
                break
            except UnicodeDecodeError:
                continue
        else:
            logger.error('无法识别文件编码，请确保文件编码为UTF-8或GBK')
            raise DataLoadError("无法识别文件编码，请确保文件编码为UTF-8或GBK")
    except pd.errors.EmptyDataError:
        logger.error('CSV文件为空')
        raise DataLoadError("CSV文件为空")
    except pd.errors.ParserError as e:
        logger.error(f'CSV格式解析错误: {str(e)}')
        raise DataLoadError(f"CSV格式错误: {str(e)}")

    logger.info('数据文件加载成功，开始验证数据...')
    # 验证数据
    validate_data(df)

    # 数据类型转换
    df = convert_data_types(df)

    # 处理缺失值和异常值
    df = clean_data(df)

    logger.info(f'数据加载完成，共 {len(df)} 条记录')
    return df


def validate_data(df):
    """验证数据框的必要字段和基本结构

    Args:
        df: pandas.DataFrame

    Raises:
        DataValidationError: 验证失败
    """
    logger.debug('开始验证数据字段...')

    if df is None or df.empty:
        logger.error('数据为空或DataFrame未初始化')
        raise DataValidationError("数据为空")

    # 检查必需字段
    missing_fields = []
    for field in REQUIRED_FIELDS:
        if field not in df.columns:
            missing_fields.append(field)
            logger.warning(f'缺少必需字段: {field}')

    if missing_fields:
        error_msg = (
            f"缺少必需字段: {', '.join(missing_fields)}。"
            f"请确保CSV包含以下字段: {', '.join(REQUIRED_FIELDS)}"
        )
        logger.error(error_msg)
        raise DataValidationError(error_msg)

    # 检查是否有数据
    if len(df) == 0:
        logger.error('数据记录数为0')
        raise DataValidationError("数据记录数为0")

    logger.debug('数据字段验证通过')


def convert_data_types(df):
    """转换数据类型

    Args:
        df: pandas.DataFrame

    Returns:
        pandas.DataFrame: 转换后的数据
    """
    # 复制避免修改原数据
    df = df.copy()

    # 金额字段转换为数值型
    amount_fields = ['结算金额', '拒付金额']
    for field in amount_fields:
        if field in df.columns:
            df[field] = pd.to_numeric(df[field], errors='coerce')

    return df


def clean_data(df):
    """清理数据：处理缺失值和异常值

    Args:
        df: pandas.DataFrame

    Returns:
        pandas.DataFrame: 清理后的数据
    """
    logger.debug('开始清理数据...')
    df = df.copy()

    # 处理金额字段的负数（设置为0并记录）
    amount_fields = ['结算金额', '拒付金额']
    for field in amount_fields:
        if field in df.columns:
            # 负数金额设为0
            negative_mask = df[field] < 0
            negative_count = negative_mask.sum()
            if negative_count > 0:
                logger.warning(f'字段 [{field}] 存在 {negative_count} 条负数记录，已自动修正为0')
                df.loc[negative_mask, field] = 0

    # 处理缺失值
    # 科室、病区、月份、DRG编码不能为空
    key_fields = ['科室', '病区', '月份', 'DRG编码']
    for field in key_fields:
        if field in df.columns:
            missing_count = df[field].isna().sum()
            if missing_count > 0:
                logger.warning(f'字段 [{field}] 存在 {missing_count} 条空值记录，已删除这些记录')
                # 删除关键字段为空的行
                df = df[df[field].notna()]

    # 金额字段的缺失值填充为0
    for field in amount_fields:
        if field in df.columns:
            null_count = df[field].isna().sum()
            if null_count > 0:
                logger.debug(f'字段 [{field}] 存在 {null_count} 条空值，已填充为0')
            df[field] = df[field].fillna(0)

    logger.debug(f'数据清理完成，剩余 {len(df)} 条有效记录')
    return df


def get_data_summary(df):
    """获取数据摘要信息

    Args:
        df: pandas.DataFrame

    Returns:
        dict: 摘要信息
    """
    summary = {
        'total_records': len(df),
        'departments': df['科室'].nunique() if '科室' in df.columns else 0,
        'wards': df['病区'].nunique() if '病区' in df.columns else 0,
        'drg_codes': df['DRG编码'].nunique() if 'DRG编码' in df.columns else 0,
        'months': df['月份'].nunique() if '月份' in df.columns else 0,
        'total_amount': float(df['结算金额'].sum()) if '结算金额' in df.columns else 0,
        'total_rejection': float(df['拒付金额'].sum()) if '拒付金额' in df.columns else 0
    }

    return summary
