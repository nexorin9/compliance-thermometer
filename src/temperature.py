"""合规温度计算模块 - 医保结算合规温度计"""
import logging
import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Any, Optional

from src.logger import get_logger

# 获取温度计算模块的日志器
logger = get_logger('temperature')


# 温度阈值定义
FEVER_THRESHOLD = 70  # 发热阈值
LOW_TEMP_THRESHOLD = 30  # 低温阈值
NORMAL_THRESHOLD_LOW = 40  # 正常下限
NORMAL_THRESHOLD_HIGH = 60  # 正常上限

# 统计可靠性最低样本量
MIN_SAMPLE_SIZE = 10


def calc_compliance_rate(df: pd.DataFrame, group_by: str) -> pd.DataFrame:
    """计算指定维度的合规率

    Args:
        df: 结算数据 DataFrame
        group_by: 分组字段 ('科室', '病区', 'DRG编码', '月份')

    Returns:
        DataFrame with group names, compliance rates, settlement amounts, rejection amounts, sample counts
    """
    if group_by not in df.columns:
        raise ValueError(f"无效的分组字段: {group_by}")

    # 计算每个分组的结算金额合计和拒付金额合计
    grouped = df.groupby(group_by).agg({
        '结算金额': 'sum',
        '拒付金额': 'sum',
        '月份': 'count'  # 记录数作为样本量
    }).rename(columns={'月份': '样本量'})

    # 计算合规率 = 1 - (拒付金额 / 结算金额)
    # 处理结算金额为0的情况
    grouped['合规率'] = np.where(
        grouped['结算金额'] > 0,
        1 - (grouped['拒付金额'] / grouped['结算金额']),
        1.0  # 如果结算金额为0，视为完全合规
    )

    # 限制合规率在 [0, 1] 范围内
    grouped['合规率'] = grouped['合规率'].clip(0, 1)

    # 重置索引，将分组字段转为列
    result = grouped.reset_index()

    return result


def calc_department_temperature(
    df: pd.DataFrame,
    baseline_months: int = 3,
    verbose: bool = False
) -> Tuple[Dict[str, float], pd.DataFrame]:
    """计算每个科室的合规温度

    合规温度公式: T = 50 + (current_rate - baseline_rate) / baseline_rate * 50

    温度解读:
    - T > 70: 发热（合规异常，需要关注）
    - T < 30: 低温（极度合规）
    - T 在 40-60 之间: 正常范围

    Args:
        df: 结算数据 DataFrame
        baseline_months: 基线期月份数（取最近N个月作为当前期，之前的作为基线）
        verbose: 是否输出详细日志

    Returns:
        (温度字典 {科室名: 温度}, 原始合规率数据 DataFrame)
    """
    if verbose:
        logger.setLevel(logging.DEBUG)

    logger.info('开始计算科室合规温度...')
    if '月份' not in df.columns:
        logger.error("数据中缺少'月份'字段")
        raise ValueError("数据中缺少'月份'字段")

    # 获取所有月份并排序
    months = sorted(df['月份'].unique())
    if len(months) < 2:
        raise ValueError("月份数据不足，无法进行基线对比分析（至少需要2个月数据）")

    # 确定基线期和当前期
    # 当前期 = 最近 baseline_months 个月
    # 基线期 = 当前期之前的月份
    current_period_months = months[-baseline_months:] if len(months) >= baseline_months else months[:-1]
    baseline_period_months = months[:-baseline_months] if len(months) >= baseline_months else months[:-baseline_months]

    # 如果基线期为空，使用全部历史数据作为基线
    if not baseline_period_months and len(months) > baseline_months:
        baseline_period_months = months[:-baseline_months]

    # 分离当前期和基线期数据
    df_current = df[df['月份'].isin(current_period_months)]
    df_baseline = df[df['月份'].isin(baseline_period_months)]

    if df_current.empty:
        raise ValueError("当前期数据为空，无法计算温度")
    if df_baseline.empty:
        raise ValueError("基线期数据为空，无法计算温度")

    # 计算当前期各科室合规率
    current_rates = calc_compliance_rate(df_current, '科室')
    current_rates = current_rates.rename(columns={
        '合规率': '当前合规率',
        '结算金额': '当前结算金额',
        '拒付金额': '当前拒付金额',
        '样本量': '当前样本量'
    })

    # 计算基线期各科室合规率
    baseline_rates = calc_compliance_rate(df_baseline, '科室')
    baseline_rates = baseline_rates.rename(columns={
        '合规率': '基线合规率',
        '结算金额': '基线结算金额',
        '拒付金额': '基线拒付金额',
        '样本量': '基线样本量'
    })

    # 合并基线和当前期数据
    merged = pd.merge(
        current_rates[['科室', '当前合规率', '当前结算金额', '当前拒付金额', '当前样本量']],
        baseline_rates[['科室', '基线合规率', '基线结算金额', '基线拒付金额', '基线样本量']],
        on='科室',
        how='outer'
    )

    # 填充缺失值（某些科室可能只在当前期或基线期出现）
    merged = merged.fillna({
        '当前合规率': 1.0,
        '基线合规率': 1.0,
        '当前结算金额': 0,
        '基线结算金额': 0,
        '当前样本量': 0,
        '基线样本量': 0
    })

    # 过滤样本量过小的科室（当前期样本量 < MIN_SAMPLE_SIZE）
    merged['样本量警告'] = merged['当前样本量'] < MIN_SAMPLE_SIZE

    # 计算合规温度
    # T = 50 + (current_rate - baseline_rate) / baseline_rate * 50
    def calc_temp(row):
        baseline_rate = row['基线合规率']
        current_rate = row['当前合规率']

        if baseline_rate <= 0:
            # 基线合规率为0时，无法计算相对变化
            # 使用绝对合规率估算
            if current_rate >= 0.95:
                return 30.0  # 极度合规
            elif current_rate >= 0.85:
                return 50.0  # 正常
            else:
                return 70.0  # 异常

        temp = 50 + (current_rate - baseline_rate) / baseline_rate * 50

        # 限制温度在合理范围 [0, 100]
        return max(0, min(100, temp))

    merged['合规温度'] = merged.apply(calc_temp, axis=1)

    # 添加温度状态标签
    def get_temp_status(temp):
        if temp > FEVER_THRESHOLD:
            return '发热'
        elif temp < LOW_TEMP_THRESHOLD:
            return '低温'
        else:
            return '正常'

    merged['温度状态'] = merged['合规温度'].apply(get_temp_status)

    # 构建返回的温度字典
    department_temps = {
        row['科室']: round(row['合规温度'], 1)
        for _, row in merged.iterrows()
    }

    # 按温度降序排序，便于查看最需要关注的科室
    merged_sorted = merged.sort_values('合规温度', ascending=False)

    # 记录发热科室信息
    fever_depts = [dept for dept, temp in department_temps.items() if temp > FEVER_THRESHOLD]
    low_temp_depts = [dept for dept, temp in department_temps.items() if temp < LOW_TEMP_THRESHOLD]
    logger.info(f'科室合规温度计算完成: 共 {len(department_temps)} 个科室')
    if fever_depts:
        logger.warning(f'发现 {len(fever_depts)} 个发热科室: {", ".join(fever_depts)}')
    if low_temp_depts:
        logger.info(f'发现 {len(low_temp_depts)} 个低温科室（极度合规）')

    return department_temps, merged_sorted


def get_temperature_summary(department_temps: Dict[str, float]) -> Dict[str, Any]:
    """获取温度摘要信息

    Args:
        department_temps: 科室温度字典

    Returns:
        摘要信息字典
    """
    temps = list(department_temps.values())

    if not temps:
        return {
            '平均温度': 50.0,
            '最高温度': 50.0,
            '最低温度': 50.0,
            '发热科室数': 0,
            '低温科室数': 0,
            '正常科室数': 0
        }

    fever_count = sum(1 for t in temps if t > FEVER_THRESHOLD)
    low_temp_count = sum(1 for t in temps if t < LOW_TEMP_THRESHOLD)
    normal_count = len(temps) - fever_count - low_temp_count

    return {
        '平均温度': round(np.mean(temps), 1),
        '最高温度': round(max(temps), 1),
        '最低温度': round(min(temps), 1),
        '发热科室数': fever_count,
        '低温科室数': low_temp_count,
        '正常科室数': normal_count
    }


def calc_ward_temperature(
    df: pd.DataFrame,
    baseline_months: int = 3,
    verbose: bool = False
) -> Tuple[Dict[str, float], pd.DataFrame]:
    """计算每个病区的合规温度

    以科室为单位计算病区在同科室内的偏离度作为温度计算基础。
    病区温度反映该病区在其所属科室中的相对表现。

    合规温度公式: T = 50 + (current_rate - baseline_rate) / baseline_rate * 50

    温度解读:
    - T > 70: 发热（合规异常，需要关注）
    - T < 30: 低温（极度合规）
    - T 在 40-60 之间: 正常范围

    Args:
        df: 结算数据 DataFrame
        baseline_months: 基线期月份数
        verbose: 是否输出详细日志

    Returns:
        (温度字典 {病区名: 温度}, 原始合规率数据 DataFrame)
    """
    if '月份' not in df.columns or '病区' not in df.columns or '科室' not in df.columns:
        raise ValueError("数据中缺少必要的字段（'月份'、'病区'、'科室'）")

    # 获取所有月份并排序
    months = sorted(df['月份'].unique())
    if len(months) < 2:
        raise ValueError("月份数据不足，无法进行基线对比分析（至少需要2个月数据）")

    # 确定基线期和当前期
    current_period_months = months[-baseline_months:] if len(months) >= baseline_months else months[:-1]
    baseline_period_months = months[:-baseline_months] if len(months) >= baseline_months else months[:-baseline_months]

    if not baseline_period_months and len(months) > baseline_months:
        baseline_period_months = months[:-baseline_months]

    # 分离当前期和基线期数据
    df_current = df[df['月份'].isin(current_period_months)]
    df_baseline = df[df['月份'].isin(baseline_period_months)]

    if df_current.empty:
        raise ValueError("当前期数据为空，无法计算温度")
    if df_baseline.empty:
        raise ValueError("基线期数据为空，无法计算温度")

    # 计算当前期各病区的合规率
    current_ward_rates = calc_compliance_rate(df_current, '病区')
    current_ward_rates = current_ward_rates.rename(columns={
        '合规率': '当前合规率',
        '结算金额': '当前结算金额',
        '拒付金额': '当前拒付金额',
        '样本量': '当前样本量'
    })

    # 计算当前期各科室的合规率（作为病区的基线）
    current_dept_rates = calc_compliance_rate(df_current, '科室')
    current_dept_rates = current_dept_rates.rename(columns={
        '合规率': '科室当前合规率'
    })

    # 计算基线期各科室的合规率
    baseline_dept_rates = calc_compliance_rate(df_baseline, '科室')
    baseline_dept_rates = baseline_dept_rates.rename(columns={
        '合规率': '科室基线合规率'
    })

    # 合并病区数据与科室数据，建立病区-科室关联
    # 需要从原始数据获取病区对应的科室信息
    ward_dept_map = df[['病区', '科室']].drop_duplicates().set_index('病区')['科室'].to_dict()

    # 将病区关联到科室
    current_ward_rates['科室'] = current_ward_rates['病区'].map(ward_dept_map)

    # 合并科室当前合规率
    merged = pd.merge(
        current_ward_rates,
        current_dept_rates[['科室', '科室当前合规率']],
        on='科室',
        how='left'
    )

    # 合并科室基线合规率
    merged = pd.merge(
        merged,
        baseline_dept_rates[['科室', '科室基线合规率']],
        on='科室',
        how='left'
    )

    # 填充缺失值
    merged = merged.fillna({
        '当前合规率': 1.0,
        '科室当前合规率': 1.0,
        '科室基线合规率': 1.0,
        '当前结算金额': 0,
        '当前拒付金额': 0,
        '当前样本量': 0
    })

    # 过滤样本量过小的病区
    merged['样本量警告'] = merged['当前样本量'] < MIN_SAMPLE_SIZE

    # 计算合规温度（以科室基线合规率为基准）
    def calc_temp(row):
        baseline_rate = row['科室基线合规率']
        current_rate = row['当前合规率']

        if baseline_rate <= 0:
            if current_rate >= 0.95:
                return 30.0
            elif current_rate >= 0.85:
                return 50.0
            else:
                return 70.0

        temp = 50 + (current_rate - baseline_rate) / baseline_rate * 50
        return max(0, min(100, temp))

    merged['合规温度'] = merged.apply(calc_temp, axis=1)

    # 添加温度状态标签
    def get_temp_status(temp):
        if temp > FEVER_THRESHOLD:
            return '发热'
        elif temp < LOW_TEMP_THRESHOLD:
            return '低温'
        else:
            return '正常'

    merged['温度状态'] = merged['合规温度'].apply(get_temp_status)

    # 构建返回的温度字典
    ward_temps = {
        row['病区']: round(row['合规温度'], 1)
        for _, row in merged.iterrows()
    }

    # 按温度降序排序
    merged_sorted = merged.sort_values('合规温度', ascending=False)

    # 记录发热病区信息
    fever_wards = [ward for ward, temp in ward_temps.items() if temp > FEVER_THRESHOLD]
    low_temp_wards = [ward for ward, temp in ward_temps.items() if temp < LOW_TEMP_THRESHOLD]
    logger.info(f'病区合规温度计算完成: 共 {len(ward_temps)} 个病区')
    if fever_wards:
        logger.warning(f'发现 {len(fever_wards)} 个发热病区: {", ".join(fever_wards[:5])}')
    if low_temp_wards:
        logger.info(f'发现 {len(low_temp_wards)} 个低温病区（极度合规）')

    return ward_temps, merged_sorted


def get_ward_temperature_summary(ward_temps: Dict[str, float]) -> Dict[str, Any]:
    """获取病区温度摘要信息

    Args:
        ward_temps: 病区温度字典

    Returns:
        摘要信息字典
    """
    temps = list(ward_temps.values())

    if not temps:
        return {
            '平均温度': 50.0,
            '最高温度': 50.0,
            '最低温度': 50.0,
            '发热病区数': 0,
            '低温病区数': 0,
            '正常病区数': 0
        }

    fever_count = sum(1 for t in temps if t > FEVER_THRESHOLD)
    low_temp_count = sum(1 for t in temps if t < LOW_TEMP_THRESHOLD)
    normal_count = len(temps) - fever_count - low_temp_count

    return {
        '平均温度': round(np.mean(temps), 1),
        '最高温度': round(max(temps), 1),
        '最低温度': round(min(temps), 1),
        '发热病区数': fever_count,
        '低温病区数': low_temp_count,
        '正常病区数': normal_count
    }


def calc_time_temperature(
    df: pd.DataFrame,
    baseline_months: int = 3,
    verbose: bool = False
) -> Tuple[Dict[str, float], pd.DataFrame, Dict[str, Any]]:
    """计算每月的合规温度，生成时序温度曲线数据

    合规温度公式: T = 50 + (current_rate - baseline_rate) / baseline_rate * 50

    温度解读:
    - T > 70: 发热（合规异常，需要关注）
    - T < 30: 低温（极度合规）
    - T 在 40-60 之间: 正常范围

    异常模式识别:
    - 持续发热：连续3个月以上高温
    - 突发高热：单月异常高温

    Args:
        df: 结算数据 DataFrame
        baseline_months: 基线期月份数
        verbose: 是否输出详细日志
        baseline_months: 基线期月份数

    Returns:
        (月份温度字典 {月份: 温度}, 月度合规率数据 DataFrame, 时序分析摘要 Dict)
    """
    if '月份' not in df.columns:
        raise ValueError("数据中缺少'月份'字段")

    # 获取所有月份并排序
    months = sorted(df['月份'].unique())
    if len(months) < 2:
        raise ValueError("月份数据不足，无法进行基线对比分析（至少需要2个月数据）")

    # 确定基线期和当前期
    # 基线期 = 所有月份的综合合规率作为基线
    # 当前期 = 每月单独计算
    allsettlement = df['结算金额'].sum()
    allrejection = df['拒付金额'].sum()
    baseline_rate = 1 - (allrejection / allsettlement) if allsettlement > 0 else 1.0

    # 计算每个月的合规率
    monthly_rates = calc_compliance_rate(df, '月份')

    # 准备合并数据
    monthly_data = monthly_rates.rename(columns={
        '合规率': '当期合规率',
        '结算金额': '结算金额',
        '拒付金额': '拒付金额',
        '样本量': '样本量'
    })

    # 添加基线合规率
    monthly_data['基线合规率'] = baseline_rate

    # 计算每月合规温度
    def calc_temp(row):
        baseline_rate = row['基线合规率']
        current_rate = row['当期合规率']

        if baseline_rate <= 0:
            if current_rate >= 0.95:
                return 30.0
            elif current_rate >= 0.85:
                return 50.0
            else:
                return 70.0

        temp = 50 + (current_rate - baseline_rate) / baseline_rate * 50
        return max(0, min(100, temp))

    monthly_data['合规温度'] = monthly_data.apply(calc_temp, axis=1)

    # 添加温度状态标签
    def get_temp_status(temp):
        if temp > FEVER_THRESHOLD:
            return '发热'
        elif temp < LOW_TEMP_THRESHOLD:
            return '低温'
        else:
            return '正常'

    monthly_data['温度状态'] = monthly_data['合规温度'].apply(get_temp_status)

    # 温度变化（与上月相比）
    monthly_data = monthly_data.sort_values('月份')
    monthly_data['上月合规率'] = monthly_data['当期合规率'].shift(1)
    monthly_data['上月温度'] = monthly_data['合规温度'].shift(1)
    monthly_data['温度变化'] = monthly_data['合规温度'] - monthly_data['上月温度']
    monthly_data['合规率变化'] = monthly_data['当期合规率'] - monthly_data['上月合规率']

    # 构建返回的月份温度字典
    month_temps = {
        str(row['月份']): round(row['合规温度'], 1)
        for _, row in monthly_data.iterrows()
    }

    # 识别异常模式
    fever_months = monthly_data[monthly_data['合规温度'] > FEVER_THRESHOLD]['月份'].tolist()

    # 持续发热：连续3个月以上高温
    persistent_fever = []
    if len(fever_months) >= 3:
        # 检查是否有连续3个月以上发热
        sorted_fever = sorted([str(m) for m in fever_months])
        consecutive_count = 1
        max_consecutive = 1
        last_month = None
        for m in sorted_fever:
            if last_month is not None:
                # 简单检查月份是否连续（假设格式如 2024-01）
                parts = m.split('-')
                last_parts = last_month.split('-')
                if len(parts) == 2 and len(last_parts) == 2:
                    year_diff = int(parts[0]) - int(last_parts[0])
                    month_diff = int(parts[1]) - int(last_parts[1])
                    if year_diff == 0 and month_diff == 1:
                        consecutive_count += 1
                        max_consecutive = max(max_consecutive, consecutive_count)
                    else:
                        consecutive_count = 1
            last_month = m

        if max_consecutive >= 3:
            persistent_fever = sorted_fever  # 全部发热月份

    # 突发高热：单月异常（当前月发热但前两月不发热）
    sudden_fever = []
    sorted_months = sorted(monthly_data['月份'].tolist())
    for i, m in enumerate(sorted_months):
        if monthly_data[monthly_data['月份'] == m]['合规温度'].values[0] > FEVER_THRESHOLD:
            if i >= 2:
                prev1_temp = monthly_data[monthly_data['月份'] == sorted_months[i-1]]['合规温度'].values[0]
                prev2_temp = monthly_data[monthly_data['月份'] == sorted_months[i-2]]['合规温度'].values[0]
                if prev1_temp <= FEVER_THRESHOLD and prev2_temp <= FEVER_THRESHOLD:
                    sudden_fever.append(str(m))
            elif i == 1:
                prev1_temp = monthly_data[monthly_data['月份'] == sorted_months[i-1]]['合规温度'].values[0]
                if prev1_temp <= FEVER_THRESHOLD:
                    sudden_fever.append(str(m))

    # 构建摘要
    summary = {
        '基线合规率': round(baseline_rate * 100, 2),  # 转换为百分比
        '平均温度': round(monthly_data['合规温度'].mean(), 1),
        '最高温度': round(monthly_data['合规温度'].max(), 1),
        '最低温度': round(monthly_data['合规温度'].min(), 1),
        '发热月数': len(fever_months),
        '低温月数': len(monthly_data[monthly_data['合规温度'] < LOW_TEMP_THRESHOLD]),
        '持续发热月': persistent_fever,
        '突发高热月': sudden_fever,
        '温度趋势': '上升' if monthly_data['温度变化'].iloc[-1] > 2 else ('下降' if monthly_data['温度变化'].iloc[-1] < -2 else '平稳')
    }

    return month_temps, monthly_data, summary


def get_time_temperature_summary(time_temps: Dict[str, float], monthly_data: pd.DataFrame) -> Dict[str, Any]:
    """获取时间维度温度摘要信息

    Args:
        time_temps: 月份温度字典
        monthly_data: 月度合规率数据 DataFrame

    Returns:
        摘要信息字典
    """
    if not time_temps or monthly_data.empty:
        return {
            '平均温度': 50.0,
            '最高温度': 50.0,
            '最低温度': 50.0,
            '发热月数': 0,
            '低温月数': 0,
            '持续发热月': [],
            '突发高热月': []
        }

    temps = list(time_temps.values())
    fever_months = [m for m, t in time_temps.items() if t > FEVER_THRESHOLD]
    low_temp_months = [m for m, t in time_temps.items() if t < LOW_TEMP_THRESHOLD]

    return {
        '平均温度': round(np.mean(temps), 1),
        '最高温度': round(max(temps), 1),
        '最低温度': round(min(temps), 1),
        '发热月数': len(fever_months),
        '低温月数': len(low_temp_months)
    }


def calc_drg_temperature(
    df: pd.DataFrame,
    baseline_months: int = 3,
    verbose: bool = False
) -> Tuple[Dict[str, float], pd.DataFrame]:
    """计算每个DRG病组的合规温度

    合规温度公式: T = 50 + (current_rate - baseline_rate) / baseline_rate * 50

    温度解读:
    - T > 70: 发热（合规异常，高风险病组）
    - T < 30: 低温（极度合规）
    - T 在 40-60 之间: 正常范围

    Args:
        df: 结算数据 DataFrame
        baseline_months: 基线期月份数
        verbose: 是否输出详细日志

    Returns:
        (温度字典 {DRG编码: 温度}, 原始合规率数据 DataFrame)
    """
    if '月份' not in df.columns or 'DRG编码' not in df.columns:
        raise ValueError("数据中缺少必要的字段（'月份'、'DRG编码'）")

    # 获取所有月份并排序
    months = sorted(df['月份'].unique())
    if len(months) < 2:
        raise ValueError("月份数据不足，无法进行基线对比分析（至少需要2个月数据）")

    # 确定基线期和当前期
    current_period_months = months[-baseline_months:] if len(months) >= baseline_months else months[:-1]
    baseline_period_months = months[:-baseline_months] if len(months) >= baseline_months else months[:-baseline_months]

    if not baseline_period_months and len(months) > baseline_months:
        baseline_period_months = months[:-baseline_months]

    # 分离当前期和基线期数据
    df_current = df[df['月份'].isin(current_period_months)]
    df_baseline = df[df['月份'].isin(baseline_period_months)]

    if df_current.empty:
        raise ValueError("当前期数据为空，无法计算温度")
    if df_baseline.empty:
        raise ValueError("基线期数据为空，无法计算温度")

    # 计算当前期各DRG病组的合规率
    current_rates = calc_compliance_rate(df_current, 'DRG编码')
    current_rates = current_rates.rename(columns={
        '合规率': '当前合规率',
        '结算金额': '当前结算金额',
        '拒付金额': '当前拒付金额',
        '样本量': '当前样本量'
    })

    # 计算基线期各DRG病组的合规率
    baseline_rates = calc_compliance_rate(df_baseline, 'DRG编码')
    baseline_rates = baseline_rates.rename(columns={
        '合规率': '基线合规率',
        '结算金额': '基线结算金额',
        '拒付金额': '基线拒付金额',
        '样本量': '基线样本量'
    })

    # 合并基线和当前期数据
    merged = pd.merge(
        current_rates[['DRG编码', '当前合规率', '当前结算金额', '当前拒付金额', '当前样本量']],
        baseline_rates[['DRG编码', '基线合规率', '基线结算金额', '基线拒付金额', '基线样本量']],
        on='DRG编码',
        how='outer'
    )

    # 填充缺失值（某些DRG可能只在当前期或基线期出现）
    merged = merged.fillna({
        '当前合规率': 1.0,
        '基线合规率': 1.0,
        '当前结算金额': 0,
        '基线结算金额': 0,
        '当前样本量': 0,
        '基线样本量': 0
    })

    # 过滤样本量过小的DRG病组（当前期样本量 < MIN_SAMPLE_SIZE）
    merged['样本量警告'] = merged['当前样本量'] < MIN_SAMPLE_SIZE

    # 计算合规温度
    # T = 50 + (current_rate - baseline_rate) / baseline_rate * 50
    def calc_temp(row):
        baseline_rate = row['基线合规率']
        current_rate = row['当前合规率']

        if baseline_rate <= 0:
            # 基线合规率为0时，无法计算相对变化
            # 使用绝对合规率估算
            if current_rate >= 0.95:
                return 30.0  # 极度合规
            elif current_rate >= 0.85:
                return 50.0  # 正常
            else:
                return 70.0  # 异常

        temp = 50 + (current_rate - baseline_rate) / baseline_rate * 50

        # 限制温度在合理范围 [0, 100]
        return max(0, min(100, temp))

    merged['合规温度'] = merged.apply(calc_temp, axis=1)

    # 添加温度状态标签
    def get_temp_status(temp):
        if temp > FEVER_THRESHOLD:
            return '发热'
        elif temp < LOW_TEMP_THRESHOLD:
            return '低温'
        else:
            return '正常'

    merged['温度状态'] = merged['合规温度'].apply(get_temp_status)

    # 识别高风险病组（发热）
    high_risk_drg = merged[merged['合规温度'] > FEVER_THRESHOLD]['DRG编码'].tolist()

    # 添加高风险标记
    merged['高风险病组'] = merged['DRG编码'].isin(high_risk_drg)

    # 构建返回的温度字典
    drg_temps = {
        row['DRG编码']: round(row['合规温度'], 1)
        for _, row in merged.iterrows()
    }

    # 按温度降序排序，便于查看最需要关注的病组
    merged_sorted = merged.sort_values('合规温度', ascending=False)

    # 记录高风险病组信息
    fever_drgs = [drg for drg, temp in drg_temps.items() if temp > FEVER_THRESHOLD]
    low_temp_drgs = [drg for drg, temp in drg_temps.items() if temp < LOW_TEMP_THRESHOLD]
    logger.info(f'DRG病组合规温度计算完成: 共 {len(drg_temps)} 个病组')
    if fever_drgs:
        logger.warning(f'发现 {len(fever_drgs)} 个高风险病组（发热）')
    if low_temp_drgs:
        logger.info(f'发现 {len(low_temp_drgs)} 个低温病组（极度合规）')

    return drg_temps, merged_sorted


def get_drg_temperature_summary(drg_temps: Dict[str, float], drg_data: pd.DataFrame) -> Dict[str, Any]:
    """获取DRG病组温度摘要信息

    Args:
        drg_temps: DRG温度字典
        drg_data: DRG合规率数据 DataFrame

    Returns:
        摘要信息字典
    """
    temps = list(drg_temps.values())

    if not temps:
        return {
            '平均温度': 50.0,
            '最高温度': 50.0,
            '最低温度': 50.0,
            '发热病组数': 0,
            '低温病组数': 0,
            '正常病组数': 0,
            '高风险病组': []
        }

    fever_count = sum(1 for t in temps if t > FEVER_THRESHOLD)
    low_temp_count = sum(1 for t in temps if t < LOW_TEMP_THRESHOLD)
    normal_count = len(temps) - fever_count - low_temp_count

    # 获取高风险病组列表（发热温度 > 70）
    high_risk = drg_data[drg_data['合规温度'] > FEVER_THRESHOLD]['DRG编码'].tolist()

    return {
        '平均温度': round(np.mean(temps), 1),
        '最高温度': round(max(temps), 1),
        '最低温度': round(min(temps), 1),
        '发热病组数': fever_count,
        '低温病组数': low_temp_count,
        '正常病组数': normal_count,
        '高风险病组': high_risk
    }


# 综合温度分类阈值
ALERT_THRESHOLD = 60  # 警戒阈值
HIGH_FEVER_THRESHOLD = 80  # 高热阈值


def calc_overall_temperature(
    df: pd.DataFrame,
    baseline_months: int = 3,
    verbose: bool = False
) -> Tuple[float, Dict[str, Any]]:
    """计算医院整体的综合合规温度，作为'体温计读数'

    综合温度基于医院整体合规率计算，结合各维度（科室、病区、DRG）的
    温度分布情况进行加权调整。

    合规温度公式: T = 50 + (current_rate - baseline_rate) / baseline_rate * 50

    温度分类:
    - T < 40: 低温（极度合规）
    - T 40-60: 正常
    - T 60-70: 警戒
    - T 70-80: 发热
    - T > 80: 高热

    Args:
        df: 结算数据 DataFrame
        baseline_months: 基线期月份数
        verbose: 是否输出详细日志

    Returns:
        (综合温度值, 诊断摘要 Dict)
    """
    logger.info('开始计算综合合规温度...')
    if '月份' not in df.columns:
        raise ValueError("数据中缺少'月份'字段")

    # 获取所有月份并排序
    months = sorted(df['月份'].unique())
    if len(months) < 2:
        raise ValueError("月份数据不足，无法进行基线对比分析（至少需要2个月数据）")

    # 确定基线期和当前期
    current_period_months = months[-baseline_months:] if len(months) >= baseline_months else months[:-1]
    baseline_period_months = months[:-baseline_months] if len(months) >= baseline_months else months[:-baseline_months]

    if not baseline_period_months and len(months) > baseline_months:
        baseline_period_months = months[:-baseline_months]

    # 分离当前期和基线期数据
    df_current = df[df['月份'].isin(current_period_months)]
    df_baseline = df[df['月份'].isin(baseline_period_months)]

    if df_current.empty:
        raise ValueError("当前期数据为空，无法计算温度")
    if df_baseline.empty:
        raise ValueError("基线期数据为空，无法计算温度")

    # 计算当前期医院整体合规率
    current_settlement = df_current['结算金额'].sum()
    current_rejection = df_current['拒付金额'].sum()
    current_rate = 1 - (current_rejection / current_settlement) if current_settlement > 0 else 1.0

    # 计算基线期医院整体合规率
    baseline_settlement = df_baseline['结算金额'].sum()
    baseline_rejection = df_baseline['拒付金额'].sum()
    baseline_rate = 1 - (baseline_rejection / baseline_settlement) if baseline_settlement > 0 else 1.0

    # 计算综合合规温度
    if baseline_rate <= 0:
        if current_rate >= 0.95:
            overall_temp = 30.0
        elif current_rate >= 0.85:
            overall_temp = 50.0
        else:
            overall_temp = 70.0
    else:
        overall_temp = 50 + (current_rate - baseline_rate) / baseline_rate * 50
        # 限制温度在合理范围 [0, 100]
        overall_temp = max(0, min(100, overall_temp))

    # 分类综合温度状态
    def classify_overall_temp(temp):
        if temp < NORMAL_THRESHOLD_LOW:
            return '低温'
        elif temp < NORMAL_THRESHOLD_HIGH:
            return '正常'
        elif temp < ALERT_THRESHOLD:
            return '正常'  # 60以下都算正常
        elif temp < FEVER_THRESHOLD:
            return '警戒'
        elif temp < HIGH_FEVER_THRESHOLD:
            return '发热'
        else:
            return '高热'

    temp_status = classify_overall_temp(overall_temp)

    # 计算各维度的温度分布，用于诊断摘要
    try:
        dept_temps, dept_data = calc_department_temperature(df, baseline_months)
        dept_summary = get_temperature_summary(dept_temps)
    except Exception:
        dept_summary = {'发热科室数': 0, '低温科室数': 0, '正常科室数': 0, '平均温度': 50.0}

    try:
        ward_temps, ward_data = calc_ward_temperature(df, baseline_months)
        ward_summary = get_ward_temperature_summary(ward_temps)
    except Exception:
        ward_summary = {'发热病区数': 0, '低温病区数': 0, '正常病区数': 0, '平均温度': 50.0}

    try:
        drg_temps, drg_data = calc_drg_temperature(df, baseline_months)
        drg_summary = get_drg_temperature_summary(drg_temps, drg_data)
    except Exception:
        drg_summary = {'发热病组数': 0, '低温病组数': 0, '正常病组数': 0, '高风险病组': [], '平均温度': 50.0}

    # 计算各维度发热比例
    total_depts = dept_summary['发热科室数'] + dept_summary['低温科室数'] + dept_summary['正常科室数']
    total_wards = ward_summary['发热病区数'] + ward_summary['低温病区数'] + ward_summary['正常病区数']
    total_drgs = drg_summary['发热病组数'] + drg_summary['低温病组数'] + drg_summary['正常病组数']

    fever_dept_ratio = dept_summary['发热科室数'] / total_depts if total_depts > 0 else 0
    fever_ward_ratio = ward_summary['发热病区数'] / total_wards if total_wards > 0 else 0
    fever_drg_ratio = drg_summary['发热病组数'] / total_drgs if total_drgs > 0 else 0

    # 生成诊断摘要
    diagnosis = {
        '综合温度': round(overall_temp, 1),
        '温度状态': temp_status,
        '当前合规率': round(current_rate * 100, 2),  # 百分比
        '基线合规率': round(baseline_rate * 100, 2),  # 百分比
        '合规率变化': round((current_rate - baseline_rate) * 100, 2),  # 百分点变化
        '科室维度': {
            '平均温度': dept_summary['平均温度'],
            '发热数': dept_summary['发热科室数'],
            '低温数': dept_summary['低温科室数'],
            '发热比例': round(fever_dept_ratio * 100, 1)
        },
        '病区维度': {
            '平均温度': ward_summary['平均温度'],
            '发热数': ward_summary['发热病区数'],
            '低温数': ward_summary['低温病区数'],
            '发热比例': round(fever_ward_ratio * 100, 1)
        },
        'DRG维度': {
            '平均温度': drg_summary['平均温度'],
            '发热数': drg_summary['发热病组数'],
            '低温数': drg_summary['低温病组数'],
            '发热比例': round(fever_drg_ratio * 100, 1),
            '高风险病组': drg_summary['高风险病组'][:5]  # 最多5个
        },
        '诊断建议': _generate_diagnosis_suggestion(temp_status, current_rate, baseline_rate,
                                                     dept_summary, ward_summary, drg_summary)
    }

    logger.info(f'综合合规温度计算完成: {overall_temp:.1f} (状态: {diagnosis.get("温度状态", "未知")})')
    return round(overall_temp, 1), diagnosis


def _generate_diagnosis_suggestion(
    temp_status: str,
    current_rate: float,
    baseline_rate: float,
    dept_summary: Dict[str, Any],
    ward_summary: Dict[str, Any],
    drg_summary: Dict[str, Any]
) -> str:
    """生成诊断建议

    Args:
        temp_status: 温度状态
        current_rate: 当前合规率
        baseline_rate: 基线合规率
        dept_summary: 科室摘要
        ward_summary: 病区摘要
        drg_summary: DRG摘要

    Returns:
        诊断建议字符串
    """
    suggestions = []

    # 基于温度状态的建议
    if temp_status == '高热':
        suggestions.append('⚠️ 医院整体合规温度过高，需要立即开展自查')
    elif temp_status == '发热':
        suggestions.append('🔴 医院整体合规温度偏高，建议重点关注高发热科室和病区')
    elif temp_status == '警戒':
        suggestions.append('🟡 医院整体合规温度处于警戒区间，建议加强监控')
    elif temp_status == '低温':
        suggestions.append('✅ 医院整体合规温度偏低，显示极度合规状态')
    else:
        suggestions.append('✅ 医院整体合规温度正常')

    # 基于合规率变化
    rate_change = current_rate - baseline_rate
    if rate_change < -0.05:  # 合规率下降超过5%
        suggestions.append(f'⚠️ 合规率较基线下降 {abs(round(rate_change * 100, 1))}%，需重点关注')
    elif rate_change < 0:
        suggestions.append(f'📉 合规率较基线轻微下降 {abs(round(rate_change * 100, 1))}%')

    # 基于各维度发热情况
    if dept_summary['发热科室数'] > 0:
        suggestions.append(f'📊 {dept_summary["发热科室数"]} 个科室存在合规异常')

    if ward_summary['发热病区数'] > 0:
        suggestions.append(f'📋 {ward_summary["发热病区数"]} 个病区存在合规异常')

    if len(drg_summary.get('高风险病组', [])) > 0:
        high_risk_count = len(drg_summary['高风险病组'])
        suggestions.append(f'💊 {high_risk_count} 个DRG病组为高风险，请重点审核')

    # 综合建议
    if not suggestions:
        suggestions.append('医院整体运营平稳，继续保持')

    return '; '.join(suggestions)


def get_overall_temperature_summary(overall_temp: float, diagnosis: Dict[str, Any]) -> Dict[str, Any]:
    """获取综合温度摘要信息

    Args:
        overall_temp: 综合温度值
        diagnosis: 诊断摘要

    Returns:
        摘要信息字典
    """
    return {
        '综合温度': overall_temp,
        '温度状态': diagnosis.get('温度状态', '正常'),
        '当前合规率': diagnosis.get('当前合规率', 0),
        '基线合规率': diagnosis.get('基线合规率', 0),
        '合规率变化': diagnosis.get('合规率变化', 0),
        '发热科室数': diagnosis.get('科室维度', {}).get('发热数', 0),
        '发热病区数': diagnosis.get('病区维度', {}).get('发热数', 0),
        '高风险病组数': len(diagnosis.get('DRG维度', {}).get('高风险病组', []))
    }
