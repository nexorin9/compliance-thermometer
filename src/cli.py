"""命令行入口 - 医保结算合规温度计

医保结算合规温度计 - 将医院医保结算的合规程度量化为多维度"温度"指标。
帮助医保办和财务科直观发现合规异常，变被动迎检为主动监控。

输入: 医保结算明细CSV文件
输出: HTML合规温度报告（支持单文件和多文件模式）

环境变量配置（详见 .env.example）:
    COMPLIANCE_BASELINE_MONTHS: 基线期月份数（默认3）
    COMPLIANCE_LOG_LEVEL: 日志级别（默认WARNING）
    COMPLIANCE_FEVER_THRESHOLD: 发烧阈值（默认70）
    COMPLIANCE_HIGH_FEVER_THRESHOLD: 高热阈值（默认80）
    COMPLIANCE_LOW_TEMPERATURE_THRESHOLD: 低温阈值（默认30）
    COMPLIANCE_CUSUM_THRESHOLD: CUSUM检测阈值（默认5）

示例:
    python -m src.cli --input data/sample_settlement.csv --output report.html
    python -m src.cli -i data/sample_settlement.csv -b 4 --split
    python -m src.cli --input data/sample_settlement.csv --format markdown

完整帮助: python -m src.cli --help
"""
import click
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.logger import format_business_error, DataLoadError, DataValidationError

# 加载环境变量配置
from src.config import load_env_config
_config_initialized = False


@click.command(context_settings=dict(
    help_option_names=['-h', '--help'],
    token_normalize_func=lambda x: x.lower()
))
@click.option(
    '--input', '-i',
    'input_path',
    required=True,
    type=click.Path(exists=True),
    metavar='<CSV_PATH>',
    help='输入医保结算明细CSV文件路径（必选）'
)
@click.option(
    '--output', '-o',
    'output_path',
    default='report.html',
    type=click.Path(),
    metavar='<HTML_PATH>',
    help='输出HTML报告路径（默认: report.html）'
)
@click.option(
    '--baseline-period', '-b',
    'baseline_months',
    default=3,
    type=int,
    metavar='<MONTHS>',
    help='基线期月份数，用于计算温度基准值（默认: 3）'
)
@click.option(
    '--split',
    is_flag=True,
    help='生成多文件独立报告（总览、部门详情、DRG详情三个HTML文件）'
)
@click.option(
    '--format', '-f',
    'output_format',
    default='html',
    type=click.Choice(['html', 'markdown', 'both']),
    help='输出格式: html（默认）、markdown、both（同时生成两种格式）'
)
@click.option(
    '--verbose', '-v',
    is_flag=True,
    help='输出详细日志信息（INFO级别，含分析进度）'
)
@click.option(
    '--quiet', '-q',
    is_flag=True,
    help='安静模式，不输出任何日志和进度信息'
)
def main(input_path, output_path, baseline_months, split, output_format, verbose, quiet):
    """医保结算合规温度计 - 将合规程度量化为温度指标

    输入结算明细CSV，生成多维度合规温度HTML报告。支持科室、病区、
    时间序列、DRG病组等多个维度的合规温度计算和异常检测。

    \b
    温度指标说明:
      < 30   低温（极度合规）
      30-40  正常偏低（需关注）
      40-60  正常（合规）
      60-70  警戒（轻微偏离）
      70-80  发热（合规异常）
      > 80   高热（严重偏离）

    \b
    必需输入文件格式（CSV）:
      科室,病区,月份,DRG编码,结算金额,拒付金额

    \b
    快速开始:
      python -m src.cli --input data/sample_settlement.csv
      python -m src.cli -i data/sample_settlement.csv --split
      python -m src.cli -i data/sample_settlement.csv -b 4 -v
    """
    global _config_initialized
    if not _config_initialized:
        load_env_config()
        _config_initialized = True

    if quiet and verbose:
        click.echo('错误: 不能同时使用 --quiet 和 --verbose 参数', err=True)
        sys.exit(1)

    if baseline_months < 1:
        click.echo('错误: 基线期必须大于等于1个月', err=True)
        sys.exit(1)

    # 配置日志
    log_level = 'ERROR' if quiet else ('INFO' if verbose else 'WARNING')

    # 导入主模块
    try:
        from src.analyzer import analyze_settlement
    except ImportError:
        click.echo('错误: 无法导入分析模块，请确保所有依赖已安装', err=True)
        click.echo('提示: 运行 pip install -r requirements.txt', err=True)
        sys.exit(1)

    # 执行分析
    try:
        if not quiet:
            click.echo('开始分析医保结算数据...')
            click.echo(f'  输入文件: {input_path}')
            click.echo(f'  输出文件: {output_path}')
            click.echo(f'  基线期: {baseline_months} 个月')

        result = analyze_settlement(
            csv_path=input_path,
            baseline_months=baseline_months,
            output_path=output_path,
            split_output=split,
            output_format=output_format,
            verbose=verbose,
            quiet=quiet
        )

        if not quiet:
            click.echo('')
            click.echo('分析完成！')
            click.echo(f'  综合合规温度: {result.get("overall_temperature", "N/A")}')
            click.echo(f'  发热区域数量: {len(result.get("fever_zones", []))}')
            click.echo(f'  报告已生成: {output_path}')

    except (DataLoadError, DataValidationError) as e:
        click.echo(f'错误: {format_business_error(e)}', err=True)
        sys.exit(1)
    except FileNotFoundError:
        click.echo(f'错误: 文件不存在 - {input_path}', err=True)
        click.echo('提示: 请检查文件路径是否正确', err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f'分析失败: {format_business_error(e)}', err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
