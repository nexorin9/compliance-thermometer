"""HTML报告生成器 - 医保结算合规温度计"""
import logging
import os
import json
from datetime import datetime
from typing import Dict, Any, Optional
from pathlib import Path

from src.logger import get_logger, ReportGenerationError

# 获取报告生成模块的日志器
logger = get_logger('report')


def _get_status_class(temp: float) -> str:
    """根据温度值获取CSS状态类名"""
    if temp > 80:
        return 'fever'  # 高热
    elif temp > 70:
        return 'warning'  # 发热
    elif temp > 60:
        return 'warning'  # 警戒
    elif temp < 30:
        return 'low'  # 低温
    else:
        return 'normal'  # 正常


def _get_status_label(temp: float) -> str:
    """根据温度值获取状态标签"""
    if temp > 80:
        return '高热'
    elif temp > 70:
        return '发热'
    elif temp > 60:
        return '警戒'
    elif temp < 30:
        return '低温'
    else:
        return '正常'


def _format_number(num: float, decimals: int = 2) -> str:
    """格式化数字，添加千分位分隔符"""
    if isinstance(num, int):
        return f"{num:,}"
    return f"{num:,.{decimals}f}"


def _generate_alert_details(anomaly_result: Dict[str, Any], fever_zones: list) -> str:
    """生成异常告警详情HTML"""
    html_parts = []

    # 温度超标告警
    if fever_zones:
        html_parts.append('<div class="alert-list">')
        html_parts.append('<h4>🌡️ 温度超标告警</h4>')
        for zone in fever_zones:
            zone_type = zone.get('维度', '未知')
            zone_name = zone.get('名称', zone.get('编码', '未知'))
            zone_temp = zone.get('温度', 0)
            html_parts.append(f'''
            <div class="alert-item">
                <span class="label">[{zone_type}]</span> {zone_name}
                <span class="status-badge {_get_status_class(zone_temp)}">{zone_temp}°</span>
            </div>
            ''')
        html_parts.append('</div>')

    # CUSUM异常告警
    cusum_stats = anomaly_result.get('统计摘要', {}).get('cusum告警统计', {})
    cusum_dept_count = cusum_stats.get('科室', 0)
    cusum_ward_count = cusum_stats.get('病区', 0)
    cusum_drg_count = cusum_stats.get('DRG', 0)

    dual_alerts = anomaly_result.get('双重告警', {})
    dual_depts = dual_alerts.get('科室', [])
    dual_wards = dual_alerts.get('病区', [])
    dual_drgs = dual_alerts.get('DRG', [])

    # 双重告警（温度+CUSUM均超标）
    if dual_depts or dual_wards or dual_drgs:
        html_parts.append('<div class="alert-list" style="margin-top: 15px; background: #fff8e1;">')
        html_parts.append('<h4>⚠️ 双重告警（温度超标 + CUSUM异常）</h4>')
        for item in dual_depts:
            html_parts.append(f'''
            <div class="alert-item" style="border-bottom-color: #ffe0b2;">
                <span class="label">[科室]</span> {item.get('名称', '')}
                <span style="color: #ef6c00;"> {item.get('告警类型', '')}</span>
            </div>
            ''')
        for item in dual_wards:
            html_parts.append(f'''
            <div class="alert-item" style="border-bottom-color: #ffe0b2;">
                <span class="label">[病区]</span> {item.get('名称', '')}
                <span style="color: #ef6c00;"> {item.get('告警类型', '')}</span>
            </div>
            ''')
        for item in dual_drgs:
            html_parts.append(f'''
            <div class="alert-item" style="border-bottom-color: #ffe0b2;">
                <span class="label">[DRG]</span> {item.get('编码', '')}
                <span style="color: #ef6c00;"> {item.get('告警类型', '')}</span>
            </div>
            ''')
        html_parts.append('</div>')

    # 如果没有任何告警
    if not html_parts:
        html_parts.append('<p style="color: #2e7d32;">✅ 暂未发现统计显著的异常告警</p>')

    return '\n'.join(html_parts)


def _load_template(template_path: str) -> str:
    """加载HTML模板"""
    logger.debug(f'加载HTML模板: {template_path}')
    path = Path(template_path)
    if not path.exists():
        logger.error(f'模板文件不存在: {template_path}')
        raise ReportGenerationError(f"模板文件不存在: {template_path}")

    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    logger.debug(f'模板加载成功，文件大小: {len(content)} 字符')
    return content


def generate_html_report(
    data: Dict[str, Any],
    output_path: str,
    template_path: Optional[str] = None,
    verbose: bool = False
) -> str:
    """生成HTML合规温度报告

    Args:
        data: 分析结果数据字典，包含以下键：
            - department_temps: 科室温度字典
            - department_data: 科室合规率数据DataFrame
            - ward_temps: 病区温度字典
            - ward_data: 病区合规率数据DataFrame
            - month_temps: 月份温度字典
            - monthly_data: 月度合规率数据DataFrame
            - drg_temps: DRG温度字典
            - drg_data: DRG合规率数据DataFrame
            - overall_temperature: 综合温度值
            - diagnosis: 诊断摘要字典
            - anomaly_result: 异常检测结果
            - data_period: 数据期（如 "2024-01 至 2024-12"）
            - baseline_period: 基线期（如 "3个月"）
            - fever_zones: 发热区域列表
        output_path: 输出HTML文件路径
        template_path: HTML模板路径（可选）
        verbose: 是否输出详细日志

    Returns:
        生成的HTML报告文件路径
    """
    if verbose:
        logger.setLevel(logging.DEBUG)

    logger.info('开始生成HTML报告...')
    logger.debug(f'输出路径: {output_path}')

    # 如果未指定模板路径，使用默认模板
    if template_path is None:
        # 假设模板在 templates/report_template.html
        current_dir = Path(__file__).parent
        template_path = current_dir.parent / 'templates' / 'report_template.html'
    else:
        template_path = Path(template_path)

    # 加载模板
    template = _load_template(str(template_path))

    # 提取数据
    overall_temp = data.get('overall_temperature', 50)
    diagnosis = data.get('diagnosis', {})
    anomaly_result = data.get('anomaly_result', {})
    fever_zones = data.get('fever_zones', [])
    data_period = data.get('data_period', '未知')
    baseline_period = data.get('baseline_period', '未知')
    department_temps = data.get('department_temps', {})
    department_data = data.get('department_data')
    ward_temps = data.get('ward_temps', {})
    ward_data = data.get('ward_data')
    month_temps = data.get('month_temps', {})
    monthly_data = data.get('monthly_data')
    drg_temps = data.get('drg_temps', {})
    drg_data = data.get('drg_data')

    # 生成时间戳
    generation_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    # 计算统计数据
    temp_status = _get_status_label(overall_temp)
    temp_status_class = _get_status_class(overall_temp)
    current_compliance_rate = diagnosis.get('当前合规率', 0)

    # 计算发热区域统计
    fever_dept_count = sum(1 for t in department_temps.values() if t > 70)
    fever_ward_count = sum(1 for t in ward_temps.values() if t > 70)
    fever_zone_count = fever_dept_count + fever_ward_count

    # 计算高风险DRG
    high_risk_drg_count = sum(1 for t in drg_temps.values() if t > 70)

    # CUSUM告警统计
    cusum_stats = anomaly_result.get('统计摘要', {}).get('cusum告警统计', {})
    cusum_dept_count = cusum_stats.get('科室', 0)
    cusum_ward_count = cusum_stats.get('病区', 0)
    cusum_drg_count = cusum_stats.get('DRG', 0)
    cusum_alert_count = cusum_dept_count + cusum_ward_count + cusum_drg_count

    # 诊断建议
    diagnosis_suggestion = diagnosis.get('诊断建议', '暂无诊断建议')

    # 导入图表生成器
    from src.chart_generator import (
        generate_gauge_chart,
        generate_department_bar_chart,
        generate_ward_ranking_chart,
        generate_heatmap,
        generate_time_series_chart,
        generate_drg_bar_chart
    )

    # 生成图表
    gauge_chart = generate_gauge_chart(overall_temp, diagnosis)
    department_bar_chart = generate_department_bar_chart(department_temps, department_data) if department_data is not None else ''
    ward_ranking_chart = generate_ward_ranking_chart(ward_data) if ward_data is not None else ''
    heatmap_chart = generate_heatmap(ward_data, department_temps) if ward_data is not None else ''
    time_series_chart = generate_time_series_chart(month_temps, monthly_data) if monthly_data is not None else ''
    drg_bar_chart = generate_drg_bar_chart(drg_temps, drg_data) if drg_data is not None else ''

    # 生成异常告警详情
    alert_details = _generate_alert_details(anomaly_result, fever_zones)

    # 替换模板变量
    replacements = {
        '{{report_title}}': '合规温度报告',
        '{{generation_time}}': generation_time,
        '{{data_period}}': data_period,
        '{{baseline_period}}': baseline_period,
        '{{overall_temperature}}': str(round(overall_temp, 1)),
        '{{temp_status_class}}': temp_status_class,
        '{{temp_status}}': temp_status,
        '{{current_compliance_rate}}': str(current_compliance_rate),
        '{{fever_zone_count}}': str(fever_zone_count),
        '{{fever_dept_count}}': str(fever_dept_count),
        '{{fever_ward_count}}': str(fever_ward_count),
        '{{high_risk_drg_count}}': str(high_risk_drg_count),
        '{{cusum_alert_count}}': str(cusum_alert_count),
        '{{cusum_dept_count}}': str(cusum_dept_count),
        '{{cusum_ward_count}}': str(cusum_ward_count),
        '{{cusum_drg_count}}': str(cusum_drg_count),
        '{{diagnosis_suggestion}}': diagnosis_suggestion,
        '{{gauge_chart}}': gauge_chart,
        '{{department_bar_chart}}': department_bar_chart,
        '{{ward_ranking_chart}}': ward_ranking_chart,
        '{{heatmap_chart}}': heatmap_chart,
        '{{time_series_chart}}': time_series_chart,
        '{{drg_bar_chart}}': drg_bar_chart,
        '{{alert_details}}': alert_details,
    }

    # 执行替换
    html_content = template
    for placeholder, value in replacements.items():
        html_content = html_content.replace(placeholder, str(value))

    # 确保输出目录存在
    output_path_obj = Path(output_path)
    output_path_obj.parent.mkdir(parents=True, exist_ok=True)

    # 写入HTML文件
    logger.debug(f'写入HTML文件: {output_path}')
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)

    logger.info(f'HTML报告生成完成: {output_path}')
    return output_path


def generate_split_reports(
    data: Dict[str, Any],
    output_dir: str,
    template_path: Optional[str] = None,
    verbose: bool = False
) -> Dict[str, str]:
    """生成分离的多文件报告

    Args:
        data: 分析结果数据字典
        output_dir: 输出目录
        template_path: HTML模板路径
        verbose: 是否输出详细日志

    Returns:
        生成的报告文件路径字典
    """
    if verbose:
        logger.setLevel(logging.DEBUG)
    current_dir = Path(__file__).parent
    templates_dir = current_dir.parent / 'templates'

    output_dir_obj = Path(output_dir)
    output_dir_obj.mkdir(parents=True, exist_ok=True)

    generated_files = {}

    # 生成总览报告 (index.html)
    index_data = _prepare_index_data(data)
    index_template = templates_dir / 'index_template.html'
    index_path = output_dir_obj / 'index.html'
    generate_single_report(index_data, str(index_path), str(index_template))
    generated_files['index'] = str(index_path)
    logger.info(f'    总览报告已生成: {index_path}')

    # 生成科室详情报告 (departments.html)
    dept_data = _prepare_department_data(data)
    dept_template = templates_dir / 'department_template.html'
    dept_path = output_dir_obj / 'departments.html'
    generate_single_report(dept_data, str(dept_path), str(dept_template))
    generated_files['departments'] = str(dept_path)
    logger.info(f'    科室详情报告已生成: {dept_path}')

    # 生成DRG详情报告 (drg.html)
    drg_data = _prepare_drg_data(data)
    drg_template = templates_dir / 'drg_template.html'
    drg_path = output_dir_obj / 'drg.html'
    generate_single_report(drg_data, str(drg_path), str(drg_template))
    generated_files['drg'] = str(drg_path)
    logger.info(f'    DRG详情报告已生成: {drg_path}')

    return generated_files


def generate_single_report(
    data: Dict[str, Any],
    output_path: str,
    template_path: str
) -> str:
    """生成单个HTML报告（内部使用）

    Args:
        data: 分析结果数据字典
        output_path: 输出HTML文件路径
        template_path: HTML模板路径

    Returns:
        生成的HTML报告文件路径
    """
    logger.debug(f'生成报告: {output_path}')

    # 加载模板
    template = _load_template(template_path)

    # 提取基础数据
    overall_temp = data.get('overall_temperature', 50)
    diagnosis = data.get('diagnosis', {})
    anomaly_result = data.get('anomaly_result', {})
    fever_zones = data.get('fever_zones', [])
    data_period = data.get('data_period', '未知')
    baseline_period = data.get('baseline_period', '未知')
    department_temps = data.get('department_temps', {})
    department_data = data.get('department_data')
    ward_temps = data.get('ward_temps', {})
    ward_data = data.get('ward_data')
    month_temps = data.get('month_temps', {})
    monthly_data = data.get('monthly_data')
    drg_temps = data.get('drg_temps', {})
    drg_data = data.get('drg_data')

    # 生成时间戳
    generation_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    # 计算统计数据
    temp_status = _get_status_label(overall_temp)
    temp_status_class = _get_status_class(overall_temp)
    current_compliance_rate = diagnosis.get('当前合规率', 0)

    # 发热区域统计
    fever_dept_count = sum(1 for t in department_temps.values() if t > 70)
    fever_ward_count = sum(1 for t in ward_temps.values() if t > 70)
    fever_zone_count = fever_dept_count + fever_ward_count
    high_risk_drg_count = sum(1 for t in drg_temps.values() if t > 70)

    # CUSUM告警统计
    cusum_stats = anomaly_result.get('统计摘要', {}).get('cusum告警统计', {})
    cusum_dept_count = cusum_stats.get('科室', 0)
    cusum_ward_count = cusum_stats.get('病区', 0)
    cusum_drg_count = cusum_stats.get('DRG', 0)
    cusum_alert_count = cusum_dept_count + cusum_ward_count + cusum_drg_count

    # 诊断建议
    diagnosis_suggestion = diagnosis.get('诊断建议', '暂无诊断建议')

    # 导入图表生成器
    from src.chart_generator import (
        generate_gauge_chart,
        generate_department_bar_chart,
        generate_ward_ranking_chart,
        generate_heatmap,
        generate_time_series_chart,
        generate_drg_bar_chart
    )

    # 生成图表（根据模板可能使用不同图表）
    gauge_chart = generate_gauge_chart(overall_temp, diagnosis)
    department_bar_chart = generate_department_bar_chart(department_temps, department_data) if department_data is not None else ''
    ward_ranking_chart = generate_ward_ranking_chart(ward_data) if ward_data is not None else ''
    heatmap_chart = generate_heatmap(ward_data, department_temps) if ward_data is not None else ''
    time_series_chart = generate_time_series_chart(month_temps, monthly_data) if monthly_data is not None else ''
    drg_bar_chart = generate_drg_bar_chart(drg_temps, drg_data) if drg_data is not None else ''

    # 生成异常告警详情
    alert_details = _generate_alert_details(anomaly_result, fever_zones)

    # 生成科室表格行
    department_table_rows = _generate_department_table_rows(department_temps, department_data)

    # 生成DRG表格行
    drg_table_rows = _generate_drg_table_rows(drg_temps, drg_data)

    # 计算低温数量
    low_temp_dept_count = sum(1 for t in department_temps.values() if t < 30)
    low_temp_drg_count = sum(1 for t in drg_temps.values() if t < 30)

    # 替换模板变量
    replacements = {
        '{{report_title}}': '合规温度报告',
        '{{generation_time}}': generation_time,
        '{{data_period}}': data_period,
        '{{baseline_period}}': baseline_period,
        '{{overall_temperature}}': str(round(overall_temp, 1)),
        '{{temp_status_class}}': temp_status_class,
        '{{temp_status}}': temp_status,
        '{{current_compliance_rate}}': str(current_compliance_rate),
        '{{fever_zone_count}}': str(fever_zone_count),
        '{{fever_dept_count}}': str(fever_dept_count),
        '{{fever_ward_count}}': str(fever_ward_count),
        '{{high_risk_drg_count}}': str(high_risk_drg_count),
        '{{cusum_alert_count}}': str(cusum_alert_count),
        '{{cusum_dept_count}}': str(cusum_dept_count),
        '{{cusum_ward_count}}': str(cusum_ward_count),
        '{{cusum_drg_count}}': str(cusum_drg_count),
        '{{low_temp_dept_count}}': str(low_temp_dept_count),
        '{{low_temp_drg_count}}': str(low_temp_drg_count),
        '{{diagnosis_suggestion}}': diagnosis_suggestion,
        '{{gauge_chart}}': gauge_chart,
        '{{department_bar_chart}}': department_bar_chart,
        '{{ward_ranking_chart}}': ward_ranking_chart,
        '{{heatmap_chart}}': heatmap_chart,
        '{{time_series_chart}}': time_series_chart,
        '{{drg_bar_chart}}': drg_bar_chart,
        '{{alert_details}}': alert_details,
        '{{department_table_rows}}': department_table_rows,
        '{{drg_table_rows}}': drg_table_rows,
    }

    # 执行替换
    html_content = template
    for placeholder, value in replacements.items():
        html_content = html_content.replace(placeholder, str(value))

    # 确保输出目录存在
    output_path_obj = Path(output_path)
    output_path_obj.parent.mkdir(parents=True, exist_ok=True)

    # 写入HTML文件
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)

    logger.debug(f'报告已生成: {output_path}')
    return output_path


def _generate_department_table_rows(department_temps: Dict[str, float], department_data) -> str:
    """生成科室表格行HTML"""
    if department_data is None:
        return '<tr><td colspan="6">暂无数据</td></tr>'

    rows = []
    # 按温度降序排列
    sorted_depts = sorted(department_temps.items(), key=lambda x: x[1], reverse=True)

    for dept_name, temp in sorted_depts:
        status = _get_status_label(temp)
        status_class = _get_status_class(temp)

        # 从department_data获取更多信息
        dept_row = department_data[department_data['科室'] == dept_name]
        if len(dept_row) > 0:
            current_rate = float(dept_row.iloc[0].get('当前合规率', 0)) * 100
            baseline_rate = float(dept_row.iloc[0].get('基线合规率', 0)) * 100
            record_count = int(dept_row.iloc[0].get('当前样本量', 0))
        else:
            current_rate = 0
            baseline_rate = 0
            record_count = 0

        rows.append(f'''
        <tr>
            <td>{dept_name}</td>
            <td><span class="status-badge {status_class}">{temp:.1f}°</span></td>
            <td>{status}</td>
            <td>{current_rate:.2f}%</td>
            <td>{baseline_rate:.2f}%</td>
            <td>{record_count}</td>
        </tr>
        ''')

    return '\n'.join(rows) if rows else '<tr><td colspan="6">暂无数据</td></tr>'


def _generate_drg_table_rows(drg_temps: Dict[str, float], drg_data) -> str:
    """生成DRG表格行HTML"""
    if drg_data is None:
        return '<tr><td colspan="7">暂无数据</td></tr>'

    rows = []
    # 按温度降序排列
    sorted_drgs = sorted(drg_temps.items(), key=lambda x: x[1], reverse=True)

    for drg_code, temp in sorted_drgs:
        status = _get_status_label(temp)
        status_class = _get_status_class(temp)

        # 从drg_data获取更多信息
        drg_row = drg_data[drg_data['DRG编码'] == drg_code]
        if len(drg_row) > 0:
            current_rate = float(drg_row.iloc[0].get('当前合规率', 0)) * 100
            baseline_rate = float(drg_row.iloc[0].get('基线合规率', 0)) * 100
            settlement_amount = float(drg_row.iloc[0].get('当前结算金额', 0))
            rejection_amount = float(drg_row.iloc[0].get('当前拒付金额', 0))
        else:
            current_rate = 0
            baseline_rate = 0
            settlement_amount = 0
            rejection_amount = 0

        rows.append(f'''
        <tr>
            <td><code>{drg_code}</code></td>
            <td><span class="status-badge {status_class}">{temp:.1f}°</span></td>
            <td>{status}</td>
            <td>{current_rate:.2f}%</td>
            <td>{baseline_rate:.2f}%</td>
            <td>¥{settlement_amount:,.0f}</td>
            <td>¥{rejection_amount:,.0f}</td>
        </tr>
        ''')

    return '\n'.join(rows) if rows else '<tr><td colspan="7">暂无数据</td></tr>'


def _prepare_index_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """准备总览报告数据"""
    # 总览报告使用全部数据，但做一些优化
    return data


def _prepare_department_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """准备科室详情报告数据"""
    # 科室详情报告以科室分析为主，保留全部数据
    return data


def _prepare_drg_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """准备DRG详情报告数据"""
    # DRG详情报告以DRG分析为主，保留全部数据
    return data
