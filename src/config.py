"""配置模块 - 支持环境变量和配置文件

医保结算合规温度计 - 配置管理模块

环境变量列表（详见 .env.example）:
- COMPLIANCE_BASELINE_MONTHS: 基线期月份数
- COMPLIANCE_LOG_LEVEL: 日志级别
- COMPLIANCE_DEFAULT_INPUT: 默认输入CSV路径
- COMPLIANCE_DEFAULT_OUTPUT: 默认输出HTML路径
- COMPLIANCE_FEVER_THRESHOLD: 发烧阈值
- COMPLIANCE_HIGH_FEVER_THRESHOLD: 高热阈值
- COMPLIANCE_LOW_TEMPERATURE_THRESHOLD: 低温阈值
- COMPLIANCE_CUSUM_THRESHOLD: CUSUM检测阈值
- COMPLIANCE_SPLIT_OUTPUT: 默认启用多文件输出
- COMPLIANCE_DEFAULT_FORMAT: 默认输出格式

示例:
    # 在 .env 文件中设置
    COMPLIANCE_BASELINE_MONTHS=4
    COMPLIANCE_FEVER_THRESHOLD=75

    # 代码中使用
    from src.config import get_config, load_env_config
    config = get_config()
"""
import os
from typing import Optional
from pathlib import Path

# 全局配置字典
_config: dict = {}


def load_env_config() -> dict:
    """从环境变量加载配置

    优先使用显式设置的值，然后回退到环境变量，最后使用默认值。

    Returns:
        配置字典
    """
    global _config

    # 尝试加载 .env 文件（如果存在）
    _load_dotenv()

    _config = {
        # 基线期配置
        'baseline_months': _get_int_env('COMPLIANCE_BASELINE_MONTHS', 3),
        'log_level': _get_str_env('COMPLIANCE_LOG_LEVEL', 'WARNING'),
        'default_input': _get_str_env('COMPLIANCE_DEFAULT_INPUT', 'data/sample_settlement.csv'),
        'default_output': _get_str_env('COMPLIANCE_DEFAULT_OUTPUT', 'report.html'),

        # 温度阈值配置
        'fever_threshold': _get_int_env('COMPLIANCE_FEVER_THRESHOLD', 70),
        'high_fever_threshold': _get_int_env('COMPLIANCE_HIGH_FEVER_THRESHOLD', 80),
        'low_temperature_threshold': _get_int_env('COMPLIANCE_LOW_TEMPERATURE_THRESHOLD', 30),

        # CUSUM配置
        'cusum_threshold': _get_float_env('COMPLIANCE_CUSUM_THRESHOLD', 5.0),

        # 报告配置
        'split_output': _get_bool_env('COMPLIANCE_SPLIT_OUTPUT', False),
        'default_format': _get_str_env('COMPLIANCE_DEFAULT_FORMAT', 'html'),
    }

    return _config


def _load_dotenv():
    """尝试加载 .env 文件（简单实现，不依赖 python-dotenv）"""
    env_path = Path(__file__).parent.parent / '.env'
    if env_path.exists():
        with open(env_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    key = key.strip()
                    value = value.strip()
                    # 不覆盖已存在的环境变量
                    if key not in os.environ:
                        os.environ[key] = value


def _get_str_env(key: str, default: str) -> str:
    """获取字符串类型环境变量

    Args:
        key: 环境变量名
        default: 默认值

    Returns:
        环境变量值或默认值
    """
    return os.environ.get(key, default)


def _get_int_env(key: str, default: int) -> int:
    """获取整数类型环境变量

    Args:
        key: 环境变量名
        default: 默认值

    Returns:
        环境变量值或默认值
    """
    try:
        value = os.environ.get(key)
        if value is not None:
            return int(value)
    except (ValueError, TypeError):
        pass
    return default


def _get_float_env(key: str, default: float) -> float:
    """获取浮点数类型环境变量

    Args:
        key: 环境变量名
        default: 默认值

    Returns:
        环境变量值或默认值
    """
    try:
        value = os.environ.get(key)
        if value is not None:
            return float(value)
    except (ValueError, TypeError):
        pass
    return default


def _get_bool_env(key: str, default: bool) -> bool:
    """获取布尔类型环境变量

    Args:
        key: 环境变量名
        default: 默认值

    Returns:
        环境变量值或默认值
    """
    value = os.environ.get(key, '').lower()
    if value in ('true', '1', 'yes', 'on'):
        return True
    elif value in ('false', '0', 'no', 'off'):
        return False
    return default


def get_config() -> dict:
    """获取当前配置（如果未加载则先加载）

    Returns:
        配置字典
    """
    global _config
    if not _config:
        load_env_config()
    return _config


def get_fever_threshold() -> int:
    """获取发烧阈值

    Returns:
        发烧阈值（默认70）
    """
    return get_config().get('fever_threshold', 70)


def get_high_fever_threshold() -> int:
    """获取高热阈值

    Returns:
        高热阈值（默认80）
    """
    return get_config().get('high_fever_threshold', 80)


def get_low_temperature_threshold() -> int:
    """获取低温阈值

    Returns:
        低温阈值（默认30）
    """
    return get_config().get('low_temperature_threshold', 30)


def get_cusum_threshold() -> float:
    """获取CUSUM检测阈值

    Returns:
        CUSUM阈值（默认5.0）
    """
    return get_config().get('cusum_threshold', 5.0)
