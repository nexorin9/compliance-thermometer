# 医保结算合规温度计

将医院医保结算的合规程度量化为多维度"温度"指标。输入结算明细CSV，计算科室/病区/时间/DRG病组等维度的合规温度，生成类似体温曲线的HTML合规温度报告，标注发热区域和退热趋势。帮助医保办和财务科直观发现合规异常，变被动迎检为主动监控。

## 项目背景

医保结算合规性是医院管理的重要组成部分。传统方式依赖事后人工抽查或迎检前突击准备，存在以下问题：

- **发现滞后**：问题往往在季度对账或飞检时才暴露，错过最佳整改时机
- **维度单一**：只能看到整体拒付率，无法定位具体科室/病区/病组的异常
- **分析困难**：面对大量结算数据，医保办缺乏直观工具快速定位问题

本工具将"合规异常"类比为"体温异常"，以温度计的直观概念帮助管理者快速感知问题所在，实现**变被动迎检为主动监控**。

## 功能特性

- **多维度温度计算**：科室、病区、时间序列、DRG病组
- **CUSUM异常检测**：统计显著性异常发现
- **可视化报告**：仪表盘、热力图、时序曲线
- **CLI工具**：一条命令生成完整报告
- **Markdown报告**：支持纯文本环境输出

## 使用方法

### 安装依赖

```bash
pip install -r requirements.txt
```

### 环境变量配置（可选）

项目支持通过环境变量进行配置。复制 `.env.example` 为 `.env` 并设置相关变量：

```bash
cp .env.example .env
```

主要配置项：

| 环境变量 | 说明 | 默认值 |
|---------|------|--------|
| `COMPLIANCE_BASELINE_MONTHS` | 基线期月份数 | `3` |
| `COMPLIANCE_LOG_LEVEL` | 日志级别 | `WARNING` |
| `COMPLIANCE_FEVER_THRESHOLD` | 发烧阈值 | `70` |
| `COMPLIANCE_HIGH_FEVER_THRESHOLD` | 高热阈值 | `80` |
| `COMPLIANCE_LOW_TEMPERATURE_THRESHOLD` | 低温阈值 | `30` |
| `COMPLIANCE_CUSUM_THRESHOLD` | CUSUM检测阈值 | `5` |
| `COMPLIANCE_SPLIT_OUTPUT` | 默认启用多文件输出 | `false` |
| `COMPLIANCE_DEFAULT_FORMAT` | 默认输出格式 | `html` |

详细配置请参考 `.env.example` 文件。

### 命令行使用

```bash
python -m src.cli --input data/sample_settlement.csv --output report.html
```

### 参数说明

- `--input`：输入结算明细CSV路径（必选）
- `--output`：输出HTML报告路径（默认 report.html）
- `--baseline-period`：基线期月份数（默认3）
- `--split`：生成多文件独立报告
- `--format`：输出格式 html/markdown（默认 html）
- `--verbose`：详细日志输出
- `--quiet`：静默模式

## 数据格式

输入CSV需包含以下字段：
- 科室
- 病区
- 月份
- DRG编码
- 结算金额
- 拒付金额

## 示例

### 快速开始

```bash
# 基本用法（使用内置示例数据）
python -m src.cli --input data/sample_settlement.csv

# 指定输出文件
python -m src.cli --input data/sample_settlement.csv --output my_report.html

# 使用4个月基线期
python -m src.cli --input data/sample_settlement.csv --baseline-period 4

# 生成多文件报告（总览+科室详情+DRG详情）
python -m src.cli --input data/sample_settlement.csv --split

# 同时生成HTML和Markdown格式报告
python -m src.cli --input data/sample_settlement.csv --format both

# 详细日志输出
python -m src.cli --input data/sample_settlement.csv --verbose

# 静默模式（无任何日志输出）
python -m src.cli --input data/sample_settlement.csv --quiet
```

### 命令行参数说明

| 参数 | 缩写 | 说明 | 默认值 |
|------|------|------|--------|
| `--input` | `-i` | 输入结算明细CSV路径（必选） | - |
| `--output` | `-o` | 输出HTML报告路径 | `report.html` |
| `--baseline-period` | `-b` | 基线期月份数 | `3` |
| `--split` | - | 生成多文件独立报告 | `False` |
| `--format` | `-f` | 输出格式: html/markdown/both | `html` |
| `--verbose` | `-v` | 详细日志输出 | `False` |
| `--quiet` | `-q` | 静默模式 | `False` |

### 查看帮助

```bash
# 查看完整帮助文档
python -m src.cli --help

# 简洁帮助
python -m src.cli -h
```

## HTML报告说明

生成的HTML报告包含以下核心模块：

### 报告首页（index.html / report.html）

1. **摘要卡片区**：展示综合合规温度、发热区域数量、高热科室数量、整体状态（正常/警戒/发热/高热）
2. **综合仪表盘**：环形仪表图，直观显示医院整体合规温度
3. **科室-病区热力图**：矩阵式热力图，科室为列、病区为行，颜色深浅表示温度高低
4. **月度合规温度曲线**：折线图展示12个月的合规温度变化趋势，标注异常节点
5. **DRG病组柱状图**：各DRG编码的合规温度横向柱状图，快速识别高风险病组

### 科室详情页（departments.html）

- 各科室合规温度排名
- 科室月度温度变化曲线
- CUSUM异常告警标注

### DRG详情页（drg.html）

- 各DRG病组合规温度排名
- 高风险病组（温度>70）红色标注
- 拒付率与合规率双指标

报告采用蓝白配色，ECharts图表支持鼠标悬停查看详细数据，可直接打印或转发。

## 合规温度说明

| 温度范围 | 状态 | 说明 |
|---------|------|------|
| < 30 | 低温 | 极度合规 |
| 30-40 | 正常偏低 | 需关注 |
| 40-60 | 正常 | 合规 |
| 60-70 | 警戒 | 轻微偏离 |
| 70-80 | 发热 | 合规异常 |
| > 80 | 高热 | 严重偏离 |

## 项目结构

```
compliance-thermometer/
├── data/              # 数据目录
├── templates/         # HTML模板
├── src/               # 源代码
├── tests/             # 单元测试
├── requirements.txt   # 依赖清单
└── README.md          # 本文件
```

## License

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
