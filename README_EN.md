# Medical Insurance Settlement Compliance Thermometer

Quantifies the compliance level of hospital medical insurance settlements as multi-dimensional "temperature" indicators. Input settlement detail CSV files to calculate compliance temperatures across dimensions such as departments, wards, time periods, and DRG groups, generating HTML compliance temperature reports similar to body temperature curves, with fever zones and cooling trends marked. Helps medical insurance offices and finance departments intuitively detect compliance anomalies, transforming passive inspection readiness into proactive monitoring.

## Project Background

Medical insurance settlement compliance is a critical component of hospital management. Traditional approaches rely on post-hoc manual spot checks or rush preparation before inspections, leading to the following issues:

- **Delayed Detection**: Problems are often only exposed during quarterly reconciliation or during inspections, missing the optimal timing for corrections
- **Single Dimension**: Only the overall rejection rate can be viewed, making it impossible to pinpoint anomalies in specific departments, wards, or diagnosis groups
- **Difficult Analysis**: Faced with large volumes of settlement data, medical insurance offices lack intuitive tools for rapid problem identification

This tool analogies "compliance anomalies" to "body temperature abnormalities," using the intuitive concept of a thermometer to help managers quickly perceive problem areas, achieving **proactive monitoring instead of passive inspection readiness**.

## Features

- **Multi-dimensional Temperature Calculation**: Departments, wards, time series, DRG groups
- **CUSUM Anomaly Detection**: Statistically significant anomaly detection
- **Visual Reports**: Dashboards, heatmaps, time series curves
- **CLI Tool**: Generate complete reports with a single command
- **Markdown Reports**: Support for plain text environment output

## Usage

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Environment Variable Configuration (Optional)

The project supports configuration via environment variables. Copy `.env.example` to `.env` and set relevant variables:

```bash
cp .env.example .env
```

Main configuration items:

| Environment Variable | Description | Default |
|---------------------|-------------|---------|
| `COMPLIANCE_BASELINE_MONTHS` | Baseline period months | `3` |
| `COMPLIANCE_LOG_LEVEL` | Log level | `WARNING` |
| `COMPLIANCE_FEVER_THRESHOLD` | Fever threshold | `70` |
| `COMPLIANCE_HIGH_FEVER_THRESHOLD` | High fever threshold | `80` |
| `COMPLIANCE_LOW_TEMPERATURE_THRESHOLD` | Low temperature threshold | `30` |
| `COMPLIANCE_CUSUM_THRESHOLD` | CUSUM detection threshold | `5` |
| `COMPLIANCE_SPLIT_OUTPUT` | Enable multi-file output by default | `false` |
| `COMPLIANCE_DEFAULT_FORMAT` | Default output format | `html` |

See the `.env.example` file for detailed configuration.

### Command Line Usage

```bash
python -m src.cli --input data/sample_settlement.csv --output report.html
```

### Parameter Description

- `--input`: Input settlement detail CSV path (required)
- `--output`: Output HTML report path (default report.html)
- `--baseline-period`: Baseline period months (default 3)
- `--split`: Generate multi-file separate reports
- `--format`: Output format html/markdown (default html)
- `--verbose`: Detailed log output
- `--quiet`: Silent mode

## Data Format

Input CSV must contain the following fields:
- Department
- Ward
- Month
- DRG Code
- Settlement Amount
- Rejection Amount

## Examples

### Quick Start

```bash
# Basic usage (with built-in sample data)
python -m src.cli --input data/sample_settlement.csv

# Specify output file
python -m src.cli --input data/sample_settlement.csv --output my_report.html

# Use 4-month baseline period
python -m src.cli --input data/sample_settlement.csv --baseline-period 4

# Generate multi-file reports (overview + department details + DRG details)
python -m src.cli --input data/sample_settlement.csv --split

# Generate both HTML and Markdown format reports
python -m src.cli --input data/sample_settlement.csv --format both

# Detailed log output
python -m src.cli --input data/sample_settlement.csv --verbose

# Silent mode (no log output)
python -m src.cli --input data/sample_settlement.csv --quiet
```

### Command Line Parameter Description

| Parameter | Abbr | Description | Default |
|-----------|------|-------------|---------|
| `--input` | `-i` | Input settlement detail CSV path (required) | - |
| `--output` | `-o` | Output HTML report path | `report.html` |
| `--baseline-period` | `-b` | Baseline period months | `3` |
| `--split` | - | Generate multi-file separate reports | `False` |
| `--format` | `-f` | Output format: html/markdown/both | `html` |
| `--verbose` | `-v` | Detailed log output | `False` |
| `--quiet` | `-q` | Silent mode | `False` |

### View Help

```bash
# View complete help documentation
python -m src.cli --help

# Brief help
python -m src.cli -h
```

## HTML Report Description

The generated HTML report contains the following core modules:

### Report Home Page (index.html / report.html)

1. **Summary Card Area**: Displays overall compliance temperature, number of fever zones, number of high-fever departments, overall status (normal/warning/fever/high fever)
2. **Comprehensive Dashboard**: Ring gauge chart, intuitively displaying the hospital's overall compliance temperature
3. **Department-Ward Heatmap**: Matrix heatmap with departments as columns and wards as rows, color intensity indicating temperature level
4. **Monthly Compliance Temperature Curve**: Line chart showing 12-month compliance temperature trends with anomaly nodes marked
5. **DRG Group Bar Chart**: Horizontal bar chart of compliance temperatures for each DRG code, quickly identifying high-risk groups

### Department Detail Page (departments.html)

- Department compliance temperature rankings
- Monthly temperature change curves by department
- CUSUM anomaly warning markers

### DRG Detail Page (drg.html)

- DRG group compliance temperature rankings
- High-risk groups (temperature > 70) marked in red
- Dual indicators of rejection rate and compliance rate

The report uses a blue-white color scheme, with ECharts charts supporting mouse hover for detailed data viewing, and can be directly printed or shared.

## Compliance Temperature Description

| Temperature Range | Status | Description |
|-------------------|--------|-------------|
| < 30 | Low Temperature | Extremely Compliant |
| 30-40 | Normal Low | Needs Attention |
| 40-60 | Normal | Compliant |
| 60-70 | Warning | Slight Deviation |
| 70-80 | Fever | Compliance Anomaly |
| > 80 | High Fever | Severe Deviation |

## Project Structure

```
compliance-thermometer/
├── data/              # Data directory
├── templates/         # HTML templates
├── src/               # Source code
├── tests/             # Unit tests
├── requirements.txt   # Dependency list
└── README.md          # This file
```

## License

MIT License

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
