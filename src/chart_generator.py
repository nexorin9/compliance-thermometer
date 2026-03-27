"""ECharts可视化模块 - 生成合规温度图表"""
import json
from typing import Dict, List, Any, Optional, Tuple
import pandas as pd


def _get_temp_color(temp: float) -> str:
    """根据温度值获取颜色"""
    if temp > 80:
        return '#FF4444'  # 高热 - 红色
    elif temp > 70:
        return '#FF8800'  # 发热 - 橙色
    elif temp > 60:
        return '#FFCC00'  # 警戒 - 黄色
    elif temp < 30:
        return '#4488FF'  # 低温 - 蓝色
    elif temp < 40:
        return '#44BB44'  # 正常偏低 - 浅绿
    else:
        return '#44AA44'  # 正常 - 绿色


def _get_status_from_temp(temp: float) -> str:
    """根据温度获取状态描述"""
    if temp > 80:
        return '高热'
    elif temp > 70:
        return '发热'
    elif temp > 60:
        return '警戒'
    elif temp < 30:
        return '低温'
    elif temp < 40:
        return '正常偏低'
    else:
        return '正常'


def generate_gauge_chart(overall_temp: float, diagnosis: Dict[str, Any]) -> str:
    """生成综合仪表盘HTML

    Args:
        overall_temp: 综合温度值
        diagnosis: 诊断信息字典

    Returns:
        ECharts仪表盘HTML代码
    """
    temp_color = _get_temp_color(overall_temp)
    status = _get_status_from_temp(overall_temp)
    current_rate = diagnosis.get('当前合规率', 0)
    baseline_rate = diagnosis.get('基线合规率', 0)
    rate_change = diagnosis.get('合规率变化', 0)

    gauge_max = 100
    gauge_min = 0

    ranges = [
        {"min": 0, "max": 30, "color": '#4488FF', "label": '低温'},
        {"min": 30, "max": 40, "color": '#44BB44', "label": '正常偏低'},
        {"min": 40, "max": 60, "color": '#44AA44', "label": '正常'},
        {"min": 60, "max": 70, "color": '#FFCC00', "label": '警戒'},
        {"min": 70, "max": 80, "color": '#FF8800', "label": '发热'},
        {"min": 80, "max": 100, "color": '#FF4444', "label": '高热'},
    ]
    ranges_json = json.dumps([[r["max"]/100, r["color"]] for r in ranges])

    chart_html = '''
    <div id="gauge-chart" style="width: 100%; height: 350px;"></div>
    <script>
    var gaugeChart = echarts.init(document.getElementById('gauge-chart'));
    var gaugeOption = {
        series: [
            {
                type: 'gauge',
                min: ''' + str(gauge_min) + ''',
                max: ''' + str(gauge_max) + ''',
                splitNumber: 10,
                radius: '90%',
                axisLine: {
                    lineStyle: {
                        width: 20,
                        color: ''' + ranges_json + '''
                    }
                },
                pointer: {
                    itemStyle: {
                        color: "''' + temp_color + '''"
                    },
                    width: 5,
                    length: '60%'
                },
                axisTick: {
                    distance: -20,
                    length: 8,
                    lineStyle: {
                        color: '#fff',
                        width: 2
                    }
                },
                splitLine: {
                    distance: -25,
                    length: 20,
                    lineStyle: {
                        color: '#fff',
                        width: 3
                    }
                },
                axisLabel: {
                    color: '#333',
                    distance: 30,
                    fontSize: 12
                },
                detail: {
                    valueAnimation: true,
                    formatter: function(value) {
                        return value.toFixed(1);
                    },
                    color: "''' + temp_color + '''",
                    fontSize: 28,
                    fontWeight: 'bold',
                    offsetCenter: [0, '70%']
                },
                title: {
                    show: true,
                    offsetCenter: [0, '90%'],
                    color: '#666',
                    fontSize: 14
                },
                data: [{
                    value: ''' + str(overall_temp) + ''',
                    name: '综合合规温度'
                }]
            }
        ]
    };
    gaugeChart.setOption(gaugeOption);
    </script>
    '''

    return chart_html


def generate_department_bar_chart(department_temps: Dict[str, float],
                                  department_data: pd.DataFrame) -> str:
    """生成科室合规温度横向柱状图"""
    sorted_data = department_data.sort_values('合规温度', ascending=True)
    departments = sorted_data['科室'].tolist()
    temps = sorted_data['合规温度'].tolist()
    colors = [_get_temp_color(t) for t in temps]
    rates = sorted_data['当前合规率'].tolist()
    statuses = [_get_status_from_temp(t) for t in temps]

    depts_json = json.dumps(departments)
    temps_json = json.dumps(temps)
    colors_json = json.dumps(colors)
    rates_json = json.dumps([round(r * 100, 2) for r in rates])
    statuses_json = json.dumps(statuses)

    chart_html = '''
    <div id="dept-bar-chart" style="width: 100%; height: 400px;"></div>
    <script>
    var deptBarChart = echarts.init(document.getElementById('dept-bar-chart'));
    var deptBarOption = {
        tooltip: {
            trigger: 'axis',
            axisPointer: { type: 'shadow' },
            formatter: function(params) {
                var data = params[0];
                var idx = data.dataIndex;
                var rate = ''' + rates_json + '''[idx];
                var status = ''' + statuses_json + '''[idx];
                return data.name + '<br/>' +
                       '合规温度: ' + data.value + '<br/>' +
                       '当前合规率: ' + rate + '%<br/>' +
                       '状态: ' + status;
            }
        },
        grid: {
            left: '3%',
            right: '8%',
            bottom: '3%',
            top: '3%',
            containLabel: true
        },
        xAxis: {
            type: 'value',
            min: 0,
            max: 100,
            axisLabel: {
                formatter: '{value}'
            }
        },
        yAxis: {
            type: 'category',
            data: ''' + depts_json + ''',
            axisLabel: {
                fontSize: 11
            }
        },
        series: [{
            type: 'bar',
            data: ''' + temps_json + ''',
            itemStyle: {
                color: function(params) {
                    return ''' + colors_json + '''[params.dataIndex];
                },
                borderRadius: [0, 4, 4, 0]
            },
            label: {
                show: true,
                position: 'right',
                formatter: '{c}'
            },
            barWidth: '60%'
        }]
    };
    deptBarChart.setOption(deptBarOption);
    </script>
    '''

    return chart_html


def generate_heatmap(ward_data: pd.DataFrame, department_temps: Dict[str, float]) -> str:
    """生成科室-病区合规热力图"""
    departments = sorted(ward_data['科室'].unique().tolist())
    wards = ward_data['病区'].tolist()

    heatmap_data = []
    dept_list = ward_data['科室'].tolist()
    temps_list = ward_data['合规温度'].tolist()
    for i, row in ward_data.iterrows():
        dept_idx = departments.index(row['科室'])
        ward_idx = wards.index(row['病区'])
        temp = row['合规温度']
        heatmap_data.append([dept_idx, ward_idx, round(temp, 1)])

    depts_json = json.dumps(departments)
    wards_json = json.dumps(wards)
    heatmap_json = json.dumps(heatmap_data)

    chart_html = '''
    <div id="heatmap-chart" style="width: 100%; height: 400px;"></div>
    <script>
    var heatmapChart = echarts.init(document.getElementById('heatmap-chart'));
    var heatmapOption = {
        tooltip: {
            position: 'top',
            formatter: function(params) {
                var dept = ''' + depts_json + '''[params.value[0]];
                var ward = ''' + wards_json + '''[params.value[1]];
                var temp = params.value[2];
                var status = '正常';
                if (temp > 80) status = '高热';
                else if (temp > 70) status = '发热';
                else if (temp > 60) status = '警戒';
                else if (temp < 30) status = '低温';
                else if (temp < 40) status = '正常偏低';
                return ward + '<br/>' + dept + '<br/>' +
                       '合规温度: ' + temp + '<br/>' +
                       '状态: ' + status;
            }
        },
        grid: {
            left: '2%',
            right: '10%',
            bottom: '15%',
            top: '2%',
            containLabel: true
        },
        xAxis: {
            type: 'category',
            data: ''' + depts_json + ''',
            splitArea: { show: true },
            axisLabel: {
                interval: 0,
                rotate: 30,
                fontSize: 11
            },
            axisLine: { lineStyle: { color: '#333' } }
        },
        yAxis: {
            type: 'category',
            data: ''' + wards_json + ''',
            splitArea: { show: true },
            axisLabel: { fontSize: 10 },
            axisLine: { lineStyle: { color: '#333' } }
        },
        visualMap: {
            min: 0,
            max: 100,
            calculable: true,
            orient: 'vertical',
            right: '0%',
            top: 'center',
            inRange: {
                color: ['#4488FF', '#44BB44', '#44AA44', '#FFCC00', '#FF8800', '#FF4444']
            },
            formatter: function(value) {
                if (value < 30) return '低温 ' + value;
                if (value < 40) return '正常偏低 ' + value;
                if (value < 60) return '正常 ' + value;
                if (value < 70) return '警戒 ' + value;
                if (value < 80) return '发热 ' + value;
                return '高热 ' + value;
            }
        },
        series: [{
            name: '合规温度',
            type: 'heatmap',
            data: ''' + heatmap_json + ''',
            label: {
                show: true,
                formatter: function(params) {
                    return params.value[2].toFixed(0);
                },
                fontSize: 9
            },
            emphasis: {
                itemStyle: {
                    shadowBlur: 10,
                    shadowColor: 'rgba(0, 0, 0, 0.5)'
                }
            },
            itemStyle: {
                borderWidth: 1,
                borderColor: '#fff'
            }
        }]
    };
    heatmapChart.setOption(heatmapOption);
    </script>
    '''

    return chart_html


def generate_time_series_chart(month_temps: Dict[str, float],
                               monthly_data: pd.DataFrame) -> str:
    """生成月度合规温度时序曲线图"""
    sorted_data = monthly_data.sort_values('月份')
    months = sorted_data['月份'].tolist()
    temps = sorted_data['合规温度'].tolist()
    rates = sorted_data['当期合规率'].tolist()
    baseline_rate = sorted_data['基线合规率'].iloc[0] if not sorted_data.empty else 0.95

    months_json = json.dumps(months)
    temps_json = json.dumps(temps)
    rates_json = json.dumps([round(r * 100, 2) for r in rates])
    baseline_str = str(round(baseline_rate * 100, 2))

    chart_html = '''
    <div id="time-chart" style="width: 100%; height: 350px;"></div>
    <script>
    var timeChart = echarts.init(document.getElementById('time-chart'));
    var timeOption = {
        tooltip: {
            trigger: 'axis',
            axisPointer: { type: 'cross' },
            formatter: function(params) {
                var month = params[0].axisValue;
                var temp = params[0].value;
                var idx = ''' + months_json + '''.indexOf(month);
                var rate = ''' + rates_json + '''[idx];
                var baseline = ''' + baseline_str + ''';
                return month + '<br/>' +
                       '合规温度: <strong style="color: #FF6600">' + temp.toFixed(1) + '</strong><br/>' +
                       '当期合规率: ' + rate + '%<br/>' +
                       '基线合规率: ' + baseline + '%';
            }
        },
        legend: {
            data: ['合规温度', '基线合规率'],
            top: '5%'
        },
        grid: {
            left: '3%',
            right: '4%',
            bottom: '3%',
            top: '15%',
            containLabel: true
        },
        xAxis: {
            type: 'category',
            data: ''' + months_json + ''',
            boundaryGap: false,
            axisLine: { lineStyle: { color: '#333' } }
        },
        yAxis: [
            {
                type: 'value',
                name: '温度',
                min: 0,
                max: 100,
                axisLabel: { formatter: '{value}' }
            },
            {
                type: 'value',
                name: '合规率',
                min: 0.8,
                max: 1.0,
                axisLabel: { formatter: function(v) { return (v * 100).toFixed(0) + '%'; } }
            }
        ],
        series: [
            {
                name: '合规温度',
                type: 'line',
                data: ''' + temps_json + ''',
                smooth: true,
                lineStyle: {
                    width: 3,
                    color: '#FF6600'
                },
                itemStyle: { color: '#FF6600' },
                markPoint: {
                    data: [
                        {type: 'max', name: '最高温度'},
                        {type: 'min', name: '最低温度'}
                    ],
                    label: { formatter: '{c}' }
                },
                markLine: {
                    silent: true,
                    lineStyle: { color: '#FF4444', type: 'dashed' },
                    data: [
                        { yAxis: 70, label: { formatter: '发热线' } },
                        { yAxis: 60, label: { formatter: '警戒线' } }
                    ]
                },
                areaStyle: {
                    color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                        { offset: 0, color: 'rgba(255,102,0,0.3)' },
                        { offset: 1, color: 'rgba(255,102,0,0.05)' }
                    ])
                }
            },
            {
                name: '基线合规率',
                type: 'line',
                yAxisIndex: 1,
                data: ''' + json.dumps([baseline_rate] * len(months)) + ''',
                smooth: true,
                lineStyle: {
                    width: 2,
                    color: '#4488FF',
                    type: 'dashed'
                },
                itemStyle: { color: '#4488FF' },
                symbol: 'none'
            }
        ]
    };
    timeChart.setOption(timeOption);
    </script>
    '''

    return chart_html


def generate_drg_bar_chart(drg_temps: Dict[str, float],
                           drg_data: pd.DataFrame,
                           top_n: int = 20) -> str:
    """生成DRG病组合规温度柱状图"""
    sorted_data = drg_data.sort_values('合规温度', ascending=False).head(top_n)
    drg_codes = sorted_data['DRG编码'].tolist()
    temps = sorted_data['合规温度'].tolist()
    colors = [_get_temp_color(t) for t in temps]
    rates = sorted_data['当前合规率'].tolist()
    statuses = [_get_status_from_temp(t) for t in temps]

    drg_json = json.dumps(drg_codes)
    temps_json = json.dumps(temps)
    colors_json = json.dumps(colors)
    rates_json = json.dumps([round(r * 100, 2) for r in rates])
    statuses_json = json.dumps(statuses)

    chart_html = '''
    <div id="drg-bar-chart" style="width: 100%; height: 400px;"></div>
    <script>
    var drgBarChart = echarts.init(document.getElementById('drg-bar-chart'));
    var drgBarOption = {
        tooltip: {
            trigger: 'axis',
            axisPointer: { type: 'shadow' },
            formatter: function(params) {
                var data = params[0];
                var idx = data.dataIndex;
                var rate = ''' + rates_json + '''[idx];
                var status = ''' + statuses_json + '''[idx];
                return data.name + '<br/>' +
                       '合规温度: ' + data.value + '<br/>' +
                       '当前合规率: ' + rate + '%<br/>' +
                       '状态: ' + status;
            }
        },
        grid: {
            left: '3%',
            right: '4%',
            bottom: '20%',
            top: '5%',
            containLabel: true
        },
        xAxis: {
            type: 'category',
            data: ''' + drg_json + ''',
            axisLabel: {
                rotate: 45,
                fontSize: 10,
                interval: 0
            },
            axisLine: { lineStyle: { color: '#333' } }
        },
        yAxis: {
            type: 'value',
            min: 0,
            max: 100,
            axisLabel: { formatter: '{value}' }
        },
        series: [{
            type: 'bar',
            data: ''' + temps_json + ''',
            itemStyle: {
                color: function(params) {
                    return ''' + colors_json + '''[params.dataIndex];
                },
                borderRadius: [4, 4, 0, 0]
            },
            label: {
                show: true,
                position: 'top',
                formatter: '{c}',
                fontSize: 9
            },
            barWidth: '60%'
        }]
    };
    drgBarChart.setOption(drgBarOption);
    </script>
    '''

    return chart_html


def generate_ward_ranking_chart(ward_data: pd.DataFrame, top_n: int = 15) -> str:
    """生成病区温度排名图"""
    sorted_data = ward_data.sort_values('合规温度', ascending=False).head(top_n)
    wards = sorted_data['病区'].tolist()
    temps = sorted_data['合规温度'].tolist()
    colors = [_get_temp_color(t) for t in temps]
    depts = sorted_data['科室'].tolist() if '科室' in sorted_data.columns else [''] * len(wards)
    statuses = [_get_status_from_temp(t) for t in temps]

    wards_json = json.dumps(wards)
    temps_json = json.dumps(temps)
    colors_json = json.dumps(colors)
    depts_json = json.dumps(depts)
    statuses_json = json.dumps(statuses)

    chart_html = '''
    <div id="ward-ranking-chart" style="width: 100%; height: 350px;"></div>
    <script>
    var wardRankingChart = echarts.init(document.getElementById('ward-ranking-chart'));
    var wardRankingOption = {
        tooltip: {
            trigger: 'axis',
            axisPointer: { type: 'shadow' },
            formatter: function(params) {
                var data = params[0];
                var idx = data.dataIndex;
                var dept = ''' + depts_json + '''[idx];
                var temp = data.value;
                var status = ''' + statuses_json + '''[idx];
                return data.name + (dept ? ' (' + dept + ')' : '') + '<br/>' +
                       '合规温度: ' + temp + '<br/>' +
                       '状态: ' + status;
            }
        },
        grid: {
            left: '3%',
            right: '8%',
            bottom: '3%',
            top: '3%',
            containLabel: true
        },
        xAxis: {
            type: 'value',
            min: 0,
            max: 100,
            axisLabel: { formatter: '{value}' }
        },
        yAxis: {
            type: 'category',
            data: ''' + wards_json + ''',
            axisLabel: {
                fontSize: 10
            }
        },
        series: [{
            type: 'bar',
            data: ''' + temps_json + ''',
            itemStyle: {
                color: function(params) {
                    return ''' + colors_json + '''[params.dataIndex];
                },
                borderRadius: [0, 4, 4, 0]
            },
            label: {
                show: true,
                position: 'right',
                formatter: '{c}'
            },
            barWidth: '50%'
        }]
    };
    wardRankingChart.setOption(wardRankingOption);
    </script>
    '''

    return chart_html
