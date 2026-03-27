"""异常检测模块 - CUSUM控制图检测医保结算合规异常"""
import logging
import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Any, Optional
from dataclasses import dataclass

from src.logger import get_logger

# 获取异常检测模块的日志器
logger = get_logger('anomaly')


# CUSUM 检测阈值（以标准差为单位）
DEFAULT_THRESHOLD = 5
# 最小样本量要求
MIN_SAMPLES_FOR_CUSUM = 5


@dataclass
class CusumResult:
    """CUSUM检测结果"""
    has_anomaly: bool
    drift: float  # 累积漂移量
    alert_type: str  # 'positive' (合规率下降) / 'negative' (合规率上升) / 'none'
    description: str
    cusum_values: List[float]  # 累积和序列


def cusum_detection(
    series: pd.Series,
    target: float,
    threshold: float = DEFAULT_THRESHOLD
) -> CusumResult:
    """CUSUM控制图异常检测

    CUSUM通过累积每个数据点相对于目标值的偏差，来检测微小的但持续的漂移。
    当累积偏差超过阈值时，判定为异常。

    算法说明：
    - 计算每个点相对于目标值的标准化偏差：S_i = (x_i - target) / sigma
    - CUSUM+ 累积正向偏差（数据低于目标，合规率下降 = 拒付增加）
    - CUSUM- 累积负向偏差（数据高于目标，合规率上升）
    - 当 |CUSUM| > threshold 时触发告警

    Args:
        series: 数据序列（如月度合规率）
        target: 目标值（如基线合规率）
        threshold: 检测阈值（默认为5，对应5个标准差）

    Returns:
        CusumResult: 包含检测结果的 dataclass
    """
    if len(series) < MIN_SAMPLES_FOR_CUSUM:
        return CusumResult(
            has_anomaly=False,
            drift=0.0,
            alert_type='none',
            description=f'样本量不足（{len(series)} < {MIN_SAMPLES_FOR_CUSUM}），无法进行CUSUM检测',
            cusum_values=[]
        )

    values = series.values.astype(float)

    # 计算标准差用于归一化
    sigma = np.std(values)
    if sigma == 0:
        sigma = 1e-6  # 避免除零

    # 标准化偏差
    standardized = (values - target) / sigma

    # 计算CUSUM（正向：检测合规率下降趋势）
    cusum_pos = np.cumsum(standardized)

    # 计算CUSUM（负向：检测合规率上升趋势）
    cusum_neg = np.cumsum(-standardized)

    # 取最大CUSUM值
    cusum_max = np.max(np.abs(cusum_pos))

    # 判断告警类型
    alert_type = 'none'
    drift = float(cusum_max)
    description = ''

    if cusum_max > threshold:
        # 确定是正向还是负向漂移
        if np.max(cusum_pos) >= np.max(cusum_neg):
            alert_type = 'positive'
            description = f'合规率持续低于目标值，检测到显著负向漂移（CUSUM={drift:.2f} > {threshold}）'
        else:
            alert_type = 'negative'
            description = f'合规率持续高于目标值，检测到显著正向漂移（CUSUM={drift:.2f} > {threshold}）'

    return CusumResult(
        has_anomaly=cusum_max > threshold,
        drift=drift,
        alert_type=alert_type,
        description=description,
        cusum_values=cusum_pos.tolist()  # 返回正向CUSUM序列用于可视化
    )


def detect_department_anomalies(
    df: pd.DataFrame,
    baseline_months: int = 3,
    threshold: float = DEFAULT_THRESHOLD
) -> Dict[str, Dict[str, Any]]:
    """检测各科室的累积偏移异常

    使用全部月份的月度合规率序列进行CUSUM检测，
    基线期合规率作为目标值，检测是否有持续偏离。

    Args:
        df: 结算数据 DataFrame
        baseline_months: 基线期月份数
        threshold: CUSUM检测阈值

    Returns:
        科室异常字典 {科室名: {温度告警, cusum告警, 描述}}
    """
    if '月份' not in df.columns or '科室' not in df.columns:
        raise ValueError("数据中缺少必要的字段")

    months = sorted(df['月份'].unique())
    if len(months) < MIN_SAMPLES_FOR_CUSUM:
        return {}

    # 确定基线期（用于计算目标值）
    baseline_period_months = months[:-baseline_months] if len(months) > baseline_months else months[:-1]

    if len(baseline_period_months) == 0:
        return {}

    # 计算基线期各科室合规率（作为CUSUM的目标值）
    df_baseline = df[df['月份'].isin(baseline_period_months)]
    baseline_rates = df_baseline.groupby('科室').apply(
        lambda x: 1 - (x['拒付金额'].sum() / x['结算金额'].sum()) if x['结算金额'].sum() > 0 else 1.0,
        include_groups=False
    ).to_dict()

    # 对全部科室进行CUSUM检测（使用全部月份的数据）
    department_anomalies = {}

    for dept in df['科室'].unique():
        # 使用全部月份的数据计算月度合规率序列
        dept_data = df[df['科室'] == dept].sort_values('月份')
        if len(dept_data) < MIN_SAMPLES_FOR_CUSUM:
            continue

        # 计算月度合规率序列
        monthly_rates = []
        for month in sorted(dept_data['月份'].unique()):
            month_data = dept_data[dept_data['月份'] == month]
            rate = 1 - (month_data['拒付金额'].sum() / month_data['结算金额'].sum()) \
                if month_data['结算金额'].sum() > 0 else 1.0
            monthly_rates.append(rate)

        series = pd.Series(monthly_rates)
        target = baseline_rates.get(dept, 0.95)  # 默认目标95%

        cusum_result = cusum_detection(series, target, threshold)

        if cusum_result.has_anomaly:
            department_anomalies[dept] = {
                '维度': '科室',
                '温度告警': False,  # 温度告警由temperature模块判断
                'cusum告警': True,
                '告警类型': cusum_result.alert_type,
                '漂移量': cusum_result.drift,
                '描述': f'{dept}: {cusum_result.description}',
                'cusum序列': cusum_result.cusum_values
            }

    return department_anomalies


def detect_ward_anomalies(
    df: pd.DataFrame,
    baseline_months: int = 3,
    threshold: float = DEFAULT_THRESHOLD
) -> Dict[str, Dict[str, Any]]:
    """检测各病区的累积偏移异常

    使用全部月份的月度合规率序列进行CUSUM检测。

    Args:
        df: 结算数据 DataFrame
        baseline_months: 基线期月份数
        threshold: CUSUM检测阈值

    Returns:
        病区异常字典 {病区名: {维度, 告警类型, 描述}}
    """
    if '月份' not in df.columns or '病区' not in df.columns or '科室' not in df.columns:
        raise ValueError("数据中缺少必要的字段")

    months = sorted(df['月份'].unique())
    if len(months) < MIN_SAMPLES_FOR_CUSUM:
        return {}

    # 确定基线期
    baseline_period_months = months[:-baseline_months] if len(months) > baseline_months else months[:-1]

    if len(baseline_period_months) == 0:
        return {}

    # 计算基线期各病区合规率（作为CUSUM的目标值）
    df_baseline = df[df['月份'].isin(baseline_period_months)]
    baseline_rates = df_baseline.groupby('病区').apply(
        lambda x: 1 - (x['拒付金额'].sum() / x['结算金额'].sum()) if x['结算金额'].sum() > 0 else 1.0,
        include_groups=False
    ).to_dict()

    ward_anomalies = {}

    # 对全部病区进行CUSUM检测
    for ward in df['病区'].unique():
        ward_data = df[df['病区'] == ward].sort_values('月份')
        if len(ward_data) < MIN_SAMPLES_FOR_CUSUM:
            continue

        monthly_rates = []
        for month in sorted(ward_data['月份'].unique()):
            month_data = ward_data[ward_data['月份'] == month]
            rate = 1 - (month_data['拒付金额'].sum() / month_data['结算金额'].sum()) \
                if month_data['结算金额'].sum() > 0 else 1.0
            monthly_rates.append(rate)

        series = pd.Series(monthly_rates)
        target = baseline_rates.get(ward, 0.95)

        cusum_result = cusum_detection(series, target, threshold)

        if cusum_result.has_anomaly:
            ward_anomalies[ward] = {
                '维度': '病区',
                '温度告警': False,
                'cusum告警': True,
                '告警类型': cusum_result.alert_type,
                '漂移量': cusum_result.drift,
                '描述': f'{ward}: {cusum_result.description}',
                'cusum序列': cusum_result.cusum_values
            }

    return ward_anomalies


def detect_drg_anomalies(
    df: pd.DataFrame,
    baseline_months: int = 3,
    threshold: float = DEFAULT_THRESHOLD
) -> Dict[str, Dict[str, Any]]:
    """检测各DRG病组的累积偏移异常

    使用全部月份的月度合规率序列进行CUSUM检测。

    Args:
        df: 结算数据 DataFrame
        baseline_months: 基线期月份数
        threshold: CUSUM检测阈值

    Returns:
        DRG异常字典 {DRG编码: {维度, 告警类型, 描述}}
    """
    if '月份' not in df.columns or 'DRG编码' not in df.columns:
        raise ValueError("数据中缺少必要的字段")

    months = sorted(df['月份'].unique())
    if len(months) < MIN_SAMPLES_FOR_CUSUM:
        return {}

    # 确定基线期
    baseline_period_months = months[:-baseline_months] if len(months) > baseline_months else months[:-1]

    if len(baseline_period_months) == 0:
        return {}

    # 计算基线期各DRG合规率（作为CUSUM的目标值）
    df_baseline = df[df['月份'].isin(baseline_period_months)]
    baseline_rates = df_baseline.groupby('DRG编码').apply(
        lambda x: 1 - (x['拒付金额'].sum() / x['结算金额'].sum()) if x['结算金额'].sum() > 0 else 1.0,
        include_groups=False
    ).to_dict()

    drg_anomalies = {}

    # 对全部DRG进行CUSUM检测
    for drg in df['DRG编码'].unique():
        drg_data = df[df['DRG编码'] == drg].sort_values('月份')
        if len(drg_data) < MIN_SAMPLES_FOR_CUSUM:
            continue

        monthly_rates = []
        for month in sorted(drg_data['月份'].unique()):
            month_data = drg_data[drg_data['月份'] == month]
            rate = 1 - (month_data['拒付金额'].sum() / month_data['结算金额'].sum()) \
                if month_data['结算金额'].sum() > 0 else 1.0
            monthly_rates.append(rate)

        series = pd.Series(monthly_rates)
        target = baseline_rates.get(drg, 0.95)

        cusum_result = cusum_detection(series, target, threshold)

        if cusum_result.has_anomaly:
            drg_anomalies[drg] = {
                '维度': 'DRG',
                '温度告警': False,
                'cusum告警': True,
                '告警类型': cusum_result.alert_type,
                '漂移量': cusum_result.drift,
                '描述': f'{drg}: {cusum_result.description}',
                'cusum序列': cusum_result.cusum_values
            }

    return drg_anomalies


def detect_all_anomalies(
    df: pd.DataFrame,
    baseline_months: int = 3,
    threshold: float = DEFAULT_THRESHOLD,
    verbose: bool = False
) -> Dict[str, Any]:
    """执行全维度异常检测，结合温度超标和CUSUM告警

    Args:
        df: 结算数据 DataFrame
        baseline_months: 基线期月份数
        threshold: CUSUM检测阈值
        verbose: 是否输出详细日志

    Returns:
        完整异常检测结果，包含：
        - 科室异常、病区异常、DRG异常
        - 双重判断结果（温度+CUSUM均告警）
        - 统计摘要
    """
    if verbose:
        logger.setLevel(logging.DEBUG)

    logger.info('开始CUSUM异常检测...')
    from src.temperature import (
        calc_department_temperature,
        calc_ward_temperature,
        calc_drg_temperature,
        FEVER_THRESHOLD
    )

    # CUSUM异常检测
    logger.debug('检测科室CUSUM异常...')
    dept_cusum = detect_department_anomalies(df, baseline_months, threshold)
    logger.debug(f'科室CUSUM异常检测完成，发现 {len(dept_cusum)} 个异常')

    logger.debug('检测病区CUSUM异常...')
    ward_cusum = detect_ward_anomalies(df, baseline_months, threshold)
    logger.debug(f'病区CUSUM异常检测完成，发现 {len(ward_cusum)} 个异常')

    logger.debug('检测DRG CUSUM异常...')
    drg_cusum = detect_drg_anomalies(df, baseline_months, threshold)
    logger.debug(f'DRG CUSUM异常检测完成，发现 {len(drg_cusum)} 个异常')

    # 温度异常检测
    logger.debug('获取各维度温度数据用于双重判断...')
    dept_temps, _ = calc_department_temperature(df, baseline_months)
    ward_temps, _ = calc_ward_temperature(df, baseline_months)
    drg_temps, _ = calc_drg_temperature(df, baseline_months)

    # 标记温度异常
    fever_depts = {d for d, t in dept_temps.items() if t > FEVER_THRESHOLD}
    fever_wards = {w for w, t in ward_temps.items() if t > FEVER_THRESHOLD}
    fever_drgs = {d for d, t in drg_temps.items() if t > FEVER_THRESHOLD}

    # 更新CUSUM结果，添加温度告警标记
    for dept in dept_cusum:
        dept_cusum[dept]['温度告警'] = dept in fever_depts

    for ward in ward_cusum:
        ward_cusum[ward]['温度告警'] = ward in fever_wards

    for drg in drg_cusum:
        drg_cusum[drg]['温度告警'] = drg in fever_drgs

    # 双重判断：温度超标 + CUSUM告警
    dual_alerts = {
        '科室': [],
        '病区': [],
        'DRG': []
    }

    for dept, info in dept_cusum.items():
        if info['温度告警'] and info['cusum告警']:
            dual_alerts['科室'].append({
                '名称': dept,
                '告警类型': info['告警类型'],
                '描述': info['描述']
            })

    for ward, info in ward_cusum.items():
        if info['温度告警'] and info['cusum告警']:
            dual_alerts['病区'].append({
                '名称': ward,
                '告警类型': info['告警类型'],
                '描述': info['描述']
            })

    for drg, info in drg_cusum.items():
        if info['温度告警'] and info['cusum告警']:
            dual_alerts['DRG'].append({
                '编码': drg,
                '告警类型': info['告警类型'],
                '描述': info['描述']
            })

    # 汇总统计
    summary = {
        'cusum告警统计': {
            '科室': len(dept_cusum),
            '病区': len(ward_cusum),
            'DRG': len(drg_cusum)
        },
        '温度告警统计': {
            '科室': len(fever_depts),
            '病区': len(fever_wards),
            'DRG': len(fever_drgs)
        },
        '双重告警统计': {
            '科室': len(dual_alerts['科室']),
            '病区': len(dual_alerts['病区']),
            'DRG': len(dual_alerts['DRG'])
        }
    }

    return {
        '科室异常': dept_cusum,
        '病区异常': ward_cusum,
        'DRG异常': drg_cusum,
        '双重告警': dual_alerts,
        '统计摘要': summary
    }
