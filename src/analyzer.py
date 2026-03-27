"""主分析模块 - 整合数据加载、温度计算、异常检测和报告生成"""
import logging
from typing import Dict, Any, Optional, Tuple
from pathlib import Path

from src.logger import setup_logger, get_logger, configure_root_logger, format_business_error
from src.data_loader import load_settlement_data, get_data_summary, DataLoadError, DataValidationError
from src.temperature import (
    calc_department_temperature,
    calc_ward_temperature,
    calc_time_temperature,
    calc_drg_temperature,
    calc_overall_temperature,
    get_temperature_summary,
    get_ward_temperature_summary,
    get_time_temperature_summary,
    get_drg_temperature_summary,
    FEVER_THRESHOLD
)
from src.anomaly_detector import detect_all_anomalies
from src.report_generator import generate_html_report, generate_split_reports
from src.markdown_reporter import generate_markdown_report

# 获取分析器日志器
logger = get_logger('analyzer')


def analyze_settlement(
    csv_path: str,
    baseline_months: int = 3,
    output_path: str = 'report.html',
    split_output: bool = False,
    output_format: str = 'html',
    verbose: bool = False,
    quiet: bool = False
) -> Dict[str, Any]:
    """执行完整的医保结算合规分析

    整合数据加载、温度计算、异常检测和报告生成流程。

    Args:
        csv_path: 医保结算明细CSV文件路径
        baseline_months: 基线期月份数（默认3个月）
        output_path: 输出报告路径（HTML或Markdown）
        split_output: 是否生成分离的多文件报告（仅HTML模式）
        output_format: 输出格式 ('html', 'markdown', 'both')
        verbose: 是否输出详细日志
        quiet: 是否静默模式（不输出日志）

    Returns:
        包含所有分析结果的字典

    Raises:
        DataLoadError: 数据加载失败
        DataValidationError: 数据验证失败
        AnalysisError: 分析过程出错
    """
    # 配置日志
    # quiet模式优先级最高：完全静默
    # 否则根据verbose决定详细程度
    if quiet:
        log_level = 'CRITICAL'  # 最高级别，只输出critical错误
    elif verbose:
        log_level = 'DEBUG'
    else:
        log_level = 'WARNING'  # 默认只显示警告及以上

    configure_root_logger(level=log_level, detailed=verbose)

    logger.info('=' * 50)
    logger.info('开始医保结算合规分析...')
    logger.info(f'  数据文件: {csv_path}')
    logger.info(f'  基线期: {baseline_months} 个月')
    logger.info('=' * 50)

    # 1. 加载数据
    logger.info('[1/8] 加载结算数据...')
    try:
        df = load_settlement_data(csv_path, verbose=verbose)
    except (DataLoadError, DataValidationError) as e:
        logger.error(f'数据加载失败: {format_business_error(e)}')
        raise

    data_summary = get_data_summary(df)
    logger.info(f'    加载记录数: {data_summary["total_records"]}')
    logger.info(f'    科室数: {data_summary["departments"]}')
    logger.info(f'    病区数: {data_summary["wards"]}')
    logger.info(f'    DRG编码数: {data_summary["drg_codes"]}')
    logger.info(f'    月份数: {data_summary["months"]}')

    # 2. 计算各维度合规温度
    logger.info('[2/8] 计算科室合规温度...')
    try:
        department_temps, department_data = calc_department_temperature(df, baseline_months, verbose=verbose)
    except Exception as e:
        logger.error(f'科室温度计算失败: {format_business_error(e)}')
        raise
    dept_summary = get_temperature_summary(department_temps)
    logger.info(f'    发热科室数: {dept_summary["发热科室数"]}')

    logger.info('[3/8] 计算病区合规温度...')
    try:
        ward_temps, ward_data = calc_ward_temperature(df, baseline_months, verbose=verbose)
    except Exception as e:
        logger.error(f'病区温度计算失败: {format_business_error(e)}')
        raise
    ward_summary = get_ward_temperature_summary(ward_temps)
    logger.info(f'    发热病区数: {ward_summary["发热病区数"]}')

    logger.info('[4/8] 计算时间维度合规温度...')
    try:
        month_temps, monthly_data, time_summary = calc_time_temperature(df, baseline_months)
    except Exception as e:
        logger.error(f'时间维度温度计算失败: {format_business_error(e)}')
        raise
    logger.info(f'    月度平均温度: {time_summary["平均温度"]}')

    logger.info('[5/8] 计算DRG病组合规温度...')
    try:
        drg_temps, drg_data = calc_drg_temperature(df, baseline_months)
    except Exception as e:
        logger.error(f'DRG温度计算失败: {format_business_error(e)}')
        raise
    drg_summary = get_drg_temperature_summary(drg_temps, drg_data)
    logger.info(f'    高风险病组数: {len(drg_summary["高风险病组"])}')

    # 3. 计算综合合规温度
    logger.info('[6/8] 计算综合合规温度...')
    try:
        overall_temperature, diagnosis = calc_overall_temperature(df, baseline_months)
    except Exception as e:
        logger.error(f'综合温度计算失败: {format_business_error(e)}')
        raise
    logger.info(f'    综合温度: {overall_temperature} ({diagnosis.get("温度状态", "正常")})')

    # 4. CUSUM异常检测
    logger.info('[7/8] 执行CUSUM异常检测...')
    try:
        anomaly_result = detect_all_anomalies(df, baseline_months, verbose=verbose)
    except Exception as e:
        logger.error(f'异常检测失败: {format_business_error(e)}')
        raise
    cusum_stats = anomaly_result.get('统计摘要', {}).get('cusum告警统计', {})
    logger.info(f'    CUSUM告警 - 科室:{cusum_stats.get("科室", 0)} 病区:{cusum_stats.get("病区", 0)} DRG:{cusum_stats.get("DRG", 0)}')

    # 5. 收集发热区域列表
    fever_zones = _collect_fever_zones(
        department_temps, ward_temps, drg_temps,
        department_data, ward_data, drg_data
    )

    # 6. 确定数据期
    months = sorted(df['月份'].unique())
    data_period = f"{months[0]} 至 {months[-1]}" if months else '未知'
    baseline_period_str = f'{baseline_months}个月'

    # 7. 组装完整结果
    result = {
        'overall_temperature': overall_temperature,
        'diagnosis': diagnosis,
        'department_temps': department_temps,
        'department_data': department_data,
        'ward_temps': ward_temps,
        'ward_data': ward_data,
        'month_temps': month_temps,
        'monthly_data': monthly_data,
        'time_summary': time_summary,
        'drg_temps': drg_temps,
        'drg_data': drg_data,
        'anomaly_result': anomaly_result,
        'data_summary': data_summary,
        'data_period': data_period,
        'baseline_period': baseline_period_str,
        'fever_zones': fever_zones,
    }

    # 8. 生成报告
    logger.info('[8/8] 生成报告...')
    try:
        if output_format in ('html', 'both'):
            if split_output:
                output_dir = str(Path(output_path).parent / Path(output_path).stem)
                generated = generate_split_reports(result, output_dir, verbose=verbose)
                logger.info(f'    已生成多文件HTML报告: {generated}')
            else:
                report_path = generate_html_report(result, output_path, verbose=verbose)
                logger.info(f'    HTML报告已生成: {report_path}')

        if output_format in ('markdown', 'both'):
            # 确定Markdown输出路径
            if output_path.endswith('.html'):
                md_output_path = output_path.replace('.html', '.md')
            elif output_path.endswith('.md'):
                md_output_path = output_path
            else:
                md_output_path = output_path + '.md'

            md_report_path = generate_markdown_report(result, md_output_path, verbose=verbose)
            logger.info(f'    Markdown报告已生成: {md_report_path}')

    except Exception as e:
        logger.error(f'报告生成失败: {format_business_error(e)}')
        raise

    logger.info('=' * 50)
    logger.info('分析完成！')
    logger.info(f'  综合合规温度: {overall_temperature} ({diagnosis.get("温度状态", "正常")})')
    logger.info(f'  发热区域数量: {len(fever_zones)}')
    logger.info('=' * 50)

    return result


def _collect_fever_zones(
    department_temps: Dict[str, float],
    ward_temps: Dict[str, float],
    drg_temps: Dict[str, float],
    department_data,  # DataFrame
    ward_data,  # DataFrame
    drg_data  # DataFrame
) -> list:
    """收集所有发热区域（温度 > 70）的列表

    Args:
        department_temps: 科室温度字典
        ward_temps: 病区温度字典
        drg_temps: DRG温度字典
        department_data: 科室合规率数据
        ward_data: 病区合规率数据
        drg_data: DRG合规率数据

    Returns:
        发热区域列表，每个元素包含维度、名称、温度等信息
    """
    fever_zones = []

    # 科室发热区域
    for dept, temp in department_temps.items():
        if temp > FEVER_THRESHOLD:
            fever_zones.append({
                '维度': '科室',
                '名称': dept,
                '温度': temp
            })

    # 病区发热区域
    for ward, temp in ward_temps.items():
        if temp > FEVER_THRESHOLD:
            fever_zones.append({
                '维度': '病区',
                '名称': ward,
                '温度': temp
            })

    # DRG发热区域
    for drg, temp in drg_temps.items():
        if temp > FEVER_THRESHOLD:
            fever_zones.append({
                '维度': 'DRG',
                '编码': drg,
                '温度': temp
            })

    return fever_zones
