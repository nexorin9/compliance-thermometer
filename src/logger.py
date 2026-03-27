"""日志模块 - 医保结算合规温度计

提供统一的日志配置和业务友好的日志输出。
"""
import logging
import sys
from typing import Optional


# 日志级别映射
LOG_LEVELS = {
    'DEBUG': logging.DEBUG,
    'INFO': logging.INFO,
    'WARNING': logging.WARNING,
    'ERROR': logging.ERROR,
    'CRITICAL': logging.CRITICAL,
}

# 默认日志格式（业务友好，不输出Python内部细节）
DEFAULT_FORMAT = '%(levelname)s - %(message)s'
DETAILED_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'

# 全局日志器名称
ANALYZER_LOGGER = 'analyzer'
DATA_LOGGER = 'data'
TEMPERATURE_LOGGER = 'temperature'
ANOMALY_LOGGER = 'anomaly'
REPORT_LOGGER = 'report'


def setup_logger(
    name: str,
    level: str = 'INFO',
    log_format: Optional[str] = None,
    handlers: Optional[list] = None
) -> logging.Logger:
    """配置并返回指定名称的日志器

    Args:
        name: 日志器名称
        level: 日志级别 ('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL')
        log_format: 日志格式字符串
        handlers: 日志处理器列表（如果为None，使用默认StreamHandler）

    Returns:
        配置好的日志器
    """
    logger = logging.getLogger(name)
    logger.setLevel(LOG_LEVELS.get(level.upper(), logging.INFO))

    # 避免重复添加handler
    if logger.handlers:
        return logger

    # 使用指定的格式或默认格式
    fmt = log_format or DEFAULT_FORMAT
    formatter = logging.Formatter(fmt)

    # 使用指定的handlers或默认的StreamHandler
    if handlers is None:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(formatter)
        handlers = [handler]

    for h in handlers:
        logger.addHandler(h)

    return logger


def get_logger(name: str) -> logging.Logger:
    """获取指定名称的日志器

    Args:
        name: 日志器名称

    Returns:
        日志器实例
    """
    return logging.getLogger(name)


def set_log_level(logger_name: str, level: str) -> None:
    """设置指定日志器的级别

    Args:
        logger_name: 日志器名称
        level: 日志级别
    """
    logger = logging.getLogger(logger_name)
    logger.setLevel(LOG_LEVELS.get(level.upper(), logging.INFO))


def configure_root_logger(level: str = 'WARNING', detailed: bool = False) -> None:
    """配置根日志器，并同步所有子日志器的级别

    Args:
        level: 日志级别
        detailed: 是否使用详细格式（包含时间戳等）
    """
    fmt = DETAILED_FORMAT if detailed else DEFAULT_FORMAT
    formatter = logging.Formatter(fmt)

    root_logger = logging.getLogger()
    root_level = LOG_LEVELS.get(level.upper(), logging.WARNING)
    root_logger.setLevel(root_level)

    # 清空根日志器现有的handlers，重新配置
    for h in root_logger.handlers[:]:
        root_logger.removeHandler(h)

    # 添加新的StreamHandler
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)
    handler.setLevel(root_level)
    root_logger.addHandler(handler)

    # 禁用所有子日志器的propagate，强制它们使用根日志器的handler
    # 这样可以确保所有日志都经过根日志器的级别过滤
    for logger_name in [ANALYZER_LOGGER, DATA_LOGGER, TEMPERATURE_LOGGER, ANOMALY_LOGGER, REPORT_LOGGER]:
        child_logger = logging.getLogger(logger_name)
        child_logger.propagate = True  # 确保传播到根日志器
        child_logger.setLevel(root_level)  # 设置与根日志器相同的级别
        # 清空子日志器自己的handler，让它们完全依赖根日志器
        for h in child_logger.handlers[:]:
            child_logger.removeHandler(h)


class BusinessError(Exception):
    """业务错误异常 - 提供友好的错误信息"""
    def __init__(self, message: str, code: Optional[str] = None, details: Optional[dict] = None):
        self.message = message
        self.code = code or 'UNKNOWN'
        self.details = details or {}
        super().__init__(self.message)

    def __str__(self) -> str:
        if self.code != 'UNKNOWN':
            return f'[{self.code}] {self.message}'
        return self.message


class DataValidationError(BusinessError):
    """数据验证错误"""
    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message, code='DATA_VALIDATION', details=details)


class DataLoadError(BusinessError):
    """数据加载错误"""
    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message, code='DATA_LOAD', details=details)


class AnalysisError(BusinessError):
    """分析过程错误"""
    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message, code='ANALYSIS', details=details)


class ReportGenerationError(BusinessError):
    """报告生成错误"""
    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message, code='REPORT_GENERATION', details=details)


def format_business_error(exc: Exception) -> str:
    """将异常格式化为业务友好的错误信息

    Args:
        exc: 异常实例

    Returns:
        格式化的错误信息字符串
    """
    if isinstance(exc, BusinessError):
        return str(exc)

    # 处理常见的Python异常，转换为友好信息
    error_messages = {
        'FileNotFoundError': '数据文件不存在，请检查文件路径是否正确',
        'pd.errors.EmptyDataError': '数据文件为空，请提供包含结算记录的CSV文件',
        'pd.errors.ParserError': 'CSV格式解析错误，请检查文件格式是否正确',
        'UnicodeDecodeError': '文件编码错误，请确保文件编码为UTF-8或GBK',
        'ValueError': '数据值无效，请检查数据格式是否正确',
        'KeyError': '缺少必要的字段，请确保CSV包含所有必需列',
    }

    exc_type = type(exc).__name__
    friendly_msg = error_messages.get(exc_type)

    if friendly_msg:
        return friendly_msg

    # 对于其他异常，返回简短的消息
    return f'处理失败: {str(exc)}'
