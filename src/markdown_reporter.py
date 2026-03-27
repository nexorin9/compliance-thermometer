"""Markdown报告生成器 - 医保结算合规温度计"""
import logging
from datetime import datetime
from typing import Dict, Any, Optional
from pathlib import Path

from src.logger import get_logger

# 获取报告生成模块的日志器
logger = get_logger('markdown_report')


# 温度阈值定义
FEVER_THRESHOLD = 70  # 发热阈值
LOW_TEMP_THRESHOLD = 30  # 低温阈值
ALERT_THRESHOLD = 60  # 警戒阈值
HIGH_FEVER_THRESHOLD = 80  # 高热阈值


def _get_temp_emoji(temp: float) -> str:
    """根据温度值获取表情符号"""
    if temp > HIGH_FEVER_THRESHOLD:
        return "🔥"  # 高热
    elif temp > FEVER_THRESHOLD:
        return "📈"  # 发热
    elif temp > ALERT_THRESHOLD:
        return "⚠️"  # 警戒
    elif temp < LOW_TEMP_THRESHOLD:
        return "❄️"  # 低温
    else:
        return "✅"  # 正常


def _get_temp_label(temp: float) -> str:
    """根据温度值获取状态标签"""
    if temp > HIGH_FEVER_THRESHOLD:
        return "高热"
    elif temp > FEVER_THRESHOLD:
        return "发热"
    elif temp > ALERT_THRESHOLD:
        return "警戒"
    elif temp < LOW_TEMP_THRESHOLD:
        return "低温"
    else:
        return "正常"


def _format_number(num: float, decimals: int = 2) -> str:
    """格式化数字，添加千分位分隔符"""
    if isinstance(num, int):
        return f"{num:,}"
    return f"{num:,.{decimals}f}"


def _format_percentage(rate: float) -> str:
    """格式化合规率为百分比字符串"""
    return f"{rate * 100:.2f}%"


def generate_markdown_report(
    data: Dict[str, Any],
    output_path: str,
    verbose: bool = False
) -> str:
    """生成Markdown格式的合规温度报告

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
        output_path: 输出Markdown文件路径
        verbose: 是否输出详细日志

    Returns:
        生成的Markdown报告文件路径
    """
    if verbose:
        logger.setLevel(logging.DEBUG)

    logger.info('开始生成Markdown报告...')
    logger.debug(f'输出路径: {output_path}')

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
    data_summary = data.get('data_summary', {})

    # 生成时间戳
    generation_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    # 构建Markdown报告
    md_parts = []

    # 标题
    md_parts.append("# 医保结算合规温度报告\n")
    md_parts.append(f"**生成时间**: {generation_time}\n")
    md_parts.append(f"**数据期**: {data_period}\n")
    md_parts.append(f"**基线期**: {baseline_period}\n")
    md_parts.append("---\n")

    # 综合温度概览
    md_parts.append("## 📊 综合温度概览\n")
    temp_status = _get_temp_label(overall_temp)
    temp_emoji = _get_temp_emoji(overall_temp)
    md_parts.append(f"| 项目 | 数值 |")
    md_parts.append("|------|------|")
    md_parts.append(f"| 综合合规温度 | {temp_emoji} **{overall_temp:.1f}°** ({temp_status}) |")
    md_parts.append(f"| 当前合规率 | {diagnosis.get('当前合规率', 0):.2f}% |")
    md_parts.append(f"| 基线合规率 | {diagnosis.get('基线合规率', 0):.2f}% |")
    md_parts.append(f"| 合规率变化 | {diagnosis.get('合规率变化', 0):+.2f}% |")
    md_parts.append("\n")

    # 诊断建议
    diagnosis_suggestion = diagnosis.get('诊断建议', '暂无诊断建议')
    md_parts.append(f"**诊断建议**: {diagnosis_suggestion}\n")
    md_parts.append("\n")

    # 数据概览
    md_parts.append("## 📋 数据概览\n")
    md_parts.append(f"- 总记录数: {_format_number(data_summary.get('total_records', 0))}")
    md_parts.append(f"- 科室数: {data_summary.get('departments', 0)}")
    md_parts.append(f"- 病区数: {data_summary.get('wards', 0)}")
    md_parts.append(f"- DRG编码数: {data_summary.get('drg_codes', 0)}")
    md_parts.append(f"- 月份数: {data_summary.get('months', 0)}\n")
    md_parts.append("\n")

    # 发热区域汇总
    fever_dept_count = sum(1 for t in department_temps.values() if t > FEVER_THRESHOLD)
    fever_ward_count = sum(1 for t in ward_temps.values() if t > FEVER_THRESHOLD)
    high_risk_drg_count = sum(1 for t in drg_temps.values() if t > FEVER_THRESHOLD)
    low_temp_dept_count = sum(1 for t in department_temps.values() if t < LOW_TEMP_THRESHOLD)
    low_temp_ward_count = sum(1 for t in ward_temps.values() if t < LOW_TEMP_THRESHOLD)
    low_temp_drg_count = sum(1 for t in drg_temps.values() if t < LOW_TEMP_THRESHOLD)

    md_parts.append("## 🌡️ 温度分布统计\n")
    md_parts.append("### 科室维度\n")
    md_parts.append(f"- 发热科室 (>70°): {fever_dept_count}")
    md_parts.append(f"- 低温科室 (<30°): {low_temp_dept_count}")
    md_parts.append(f"- 正常科室: {len(department_temps) - fever_dept_count - low_temp_dept_count}\n")
    md_parts.append("\n")

    md_parts.append("### 病区维度\n")
    md_parts.append(f"- 发热病区 (>70°): {fever_ward_count}")
    md_parts.append(f"- 低温病区 (<30°): {low_temp_ward_count}")
    md_parts.append(f"- 正常病区: {len(ward_temps) - fever_ward_count - low_temp_ward_count}\n")
    md_parts.append("\n")

    md_parts.append("### DRG维度\n")
    md_parts.append(f"- 高风险病组 (>70°): {high_risk_drg_count}")
    md_parts.append(f"- 低温病组 (<30°): {low_temp_drg_count}")
    md_parts.append(f"- 正常病组: {len(drg_temps) - high_risk_drg_count - low_temp_drg_count}\n")
    md_parts.append("\n")

    # CUSUM告警统计
    cusum_stats = anomaly_result.get('统计摘要', {}).get('cusum告警统计', {})
    cusum_dept_count = cusum_stats.get('科室', 0)
    cusum_ward_count = cusum_stats.get('病区', 0)
    cusum_drg_count = cusum_stats.get('DRG', 0)
    cusum_alert_count = cusum_dept_count + cusum_ward_count + cusum_drg_count

    if cusum_alert_count > 0:
        md_parts.append("## ⚠️ CUSUM异常检测\n")
        md_parts.append(f"- 科室级CUSUM告警: {cusum_dept_count}")
        md_parts.append(f"- 病区级CUSUM告警: {cusum_ward_count}")
        md_parts.append(f"- DRG级CUSUM告警: {cusum_drg_count}\n")
        md_parts.append("\n")

    # 发热区域列表
    if fever_zones:
        md_parts.append("## 🔥 发热区域详情\n")
        md_parts.append("| 维度 | 名称 | 温度 | 状态 |")
        md_parts.append("|------|------|------|------|")
        for zone in fever_zones:
            zone_type = zone.get('维度', '未知')
            zone_name = zone.get('名称', zone.get('编码', '未知'))
            zone_temp = zone.get('温度', 0)
            status = _get_temp_label(zone_temp)
            emoji = _get_temp_emoji(zone_temp)
            md_parts.append(f"| {zone_type} | {zone_name} | {emoji} {zone_temp:.1f}° | {status} |")
        md_parts.append("\n")

    # 科室温度排名
    if department_temps:
        md_parts.append("## 🏥 科室合规温度排名\n")
        md_parts.append("| 排名 | 科室 | 温度 | 状态 | 当前合规率 | 基线合规率 |")
        md_parts.append("|------|------|------|------|------------|------------|")

        # 按温度降序排列
        sorted_depts = sorted(department_temps.items(), key=lambda x: x[1], reverse=True)
        for rank, (dept_name, temp) in enumerate(sorted_depts, 1):
            status = _get_temp_label(temp)
            emoji = _get_temp_emoji(temp)

            # 从department_data获取更多信息
            current_rate = "-"
            baseline_rate = "-"
            if department_data is not None:
                dept_row = department_data[department_data['科室'] == dept_name]
                if len(dept_row) > 0:
                    current_rate = _format_percentage(dept_row.iloc[0].get('当前合规率', 0))
                    baseline_rate = _format_percentage(dept_row.iloc[0].get('基线合规率', 0))

            md_parts.append(f"| {rank} | {dept_name} | {emoji} {temp:.1f}° | {status} | {current_rate} | {baseline_rate} |")
        md_parts.append("\n")

    # 病区温度排名
    if ward_temps:
        md_parts.append("## 🏨 病区合规温度排名\n")
        md_parts.append("| 排名 | 病区 | 温度 | 状态 | 当前合规率 |")
        md_parts.append("|------|------|------|------|------------|")

        # 按温度降序排列
        sorted_wards = sorted(ward_temps.items(), key=lambda x: x[1], reverse=True)
        for rank, (ward_name, temp) in enumerate(sorted_wards, 1):
            status = _get_temp_label(temp)
            emoji = _get_temp_emoji(temp)

            current_rate = "-"
            if ward_data is not None:
                ward_row = ward_data[ward_data['病区'] == ward_name]
                if len(ward_row) > 0:
                    current_rate = _format_percentage(ward_row.iloc[0].get('当前合规率', 0))

            md_parts.append(f"| {rank} | {ward_name} | {emoji} {temp:.1f}° | {status} | {current_rate} |")
        md_parts.append("\n")

    # DRG温度排名
    if drg_temps:
        md_parts.append("## 💊 DRG病组合规温度排名\n")
        md_parts.append("| 排名 | DRG编码 | 温度 | 状态 | 当前合规率 | 基线合规率 | 当前结算金额 | 当前拒付金额 |")
        md_parts.append("|------|---------|------|------|------------|------------|------------|------------|")

        # 按温度降序排列
        sorted_drgs = sorted(drg_temps.items(), key=lambda x: x[1], reverse=True)
        for rank, (drg_code, temp) in enumerate(sorted_drgs, 1):
            status = _get_temp_label(temp)
            emoji = _get_temp_emoji(temp)

            current_rate = "-"
            baseline_rate = "-"
            settlement_amount = "-"
            rejection_amount = "-"
            if drg_data is not None:
                drg_row = drg_data[drg_data['DRG编码'] == drg_code]
                if len(drg_row) > 0:
                    current_rate = _format_percentage(drg_row.iloc[0].get('当前合规率', 0))
                    baseline_rate = _format_percentage(drg_row.iloc[0].get('基线合规率', 0))
                    settlement_amount = f"¥{_format_number(drg_row.iloc[0].get('当前结算金额', 0))}"
                    rejection_amount = f"¥{_format_number(drg_row.iloc[0].get('当前拒付金额', 0))}"

            md_parts.append(f"| {rank} | `{drg_code}` | {emoji} {temp:.1f}° | {status} | {current_rate} | {baseline_rate} | {settlement_amount} | {rejection_amount} |")
        md_parts.append("\n")

    # 月度温度趋势
    if month_temps:
        md_parts.append("## 📅 月度温度趋势\n")
        md_parts.append("| 月份 | 温度 | 状态 | 合规率变化 |")
        md_parts.append("|------|------|------|------------|")

        # 按月份排序
        sorted_months = sorted(month_temps.keys())
        prev_compliance_rate = None
        for month in sorted_months:
            temp = month_temps[month]
            status = _get_temp_label(temp)
            emoji = _get_temp_emoji(temp)

            compliance_change = "-"
            if monthly_data is not None:
                month_row = monthly_data[monthly_data['月份'].astype(str) == month]
                if len(month_row) > 0:
                    current_rate = month_row.iloc[0].get('当期合规率', 0)
                    if prev_compliance_rate is not None:
                        change = (current_rate - prev_compliance_rate) * 100
                        compliance_change = f"{change:+.2f}%"
                    prev_compliance_rate = current_rate

            md_parts.append(f"| {month} | {emoji} {temp:.1f}° | {status} | {compliance_change} |")
        md_parts.append("\n")

    # 双重告警（温度超标 + CUSUM异常）
    dual_alerts = anomaly_result.get('双重告警', {})
    dual_depts = dual_alerts.get('科室', [])
    dual_wards = dual_alerts.get('病区', [])
    dual_drgs = dual_alerts.get('DRG', [])

    if dual_depts or dual_wards or dual_drgs:
        md_parts.append("## 🚨 双重告警（温度超标 + CUSUM异常）\n")
        md_parts.append("> 同时满足温度超标和CUSUM统计异常，需要重点关注\n")

        if dual_depts:
            md_parts.append("### 科室\n")
            for item in dual_depts:
                md_parts.append(f"- **{item.get('名称', '')}**: {item.get('告警类型', '')}")
            md_parts.append("\n")

        if dual_wards:
            md_parts.append("### 病区\n")
            for item in dual_wards:
                md_parts.append(f"- **{item.get('名称', '')}**: {item.get('告警类型', '')}")
            md_parts.append("\n")

        if dual_drgs:
            md_parts.append("### DRG\n")
            for item in dual_drgs:
                md_parts.append(f"- **`{item.get('编码', '')}`**: {item.get('告警类型', '')}")
            md_parts.append("\n")

    # 页脚
    md_parts.append("---\n")
    md_parts.append("*本报告由医保结算合规温度计自动生成*\n")

    # 合并所有部分
    markdown_content = '\n'.join(md_parts)

    # 确保输出目录存在
    output_path_obj = Path(output_path)
    output_path_obj.parent.mkdir(parents=True, exist_ok=True)

    # 写入Markdown文件
    logger.debug(f'写入Markdown文件: {output_path}')
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(markdown_content)

    logger.info(f'Markdown报告生成完成: {output_path}')
    return output_path
