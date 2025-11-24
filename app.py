from flask import Flask, render_template, jsonify
import re
from pathlib import Path

app = Flask(__name__)

# 文件路径配置
WEATHER_FILE_PATH = Path("Nottingham_Weather_Travel_Guide_complete.txt")
TXT_FILE_PATH = Path("Nottingham_Region_Travel_Guide_Full_Pollutants.txt")
STATISTICS_FILE_PATH = Path("Nottingham_Region_2025-11-16_to_2025-11-17_Air_Pollutant_Statistics.txt")


# 天气数据解析函数
def parse_weather_file(file_path):
    if not file_path.exists():
        return {"success": False, "message": f"Weather file not found: {file_path}"}

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        data = {
            "success": True,
            "date": "",
            "time_points": [],
            "trend": {
                "temperature": "",
                "wind": "",
                "reminders": ""
            }
        }

        # 解析日期
        date_match = re.search(r'### Nottingham 4-Day Weather Travel Guide \((\d{4}-\d{2}-\d{2})\)', content)
        if date_match:
            data["date"] = date_match.group(1)

        # 解析时间点数据
        time_point_pattern = re.compile(
            r'(\d+)\. 【([^】]+)】\s+'
            r'- Temperature: ([\d.-]+)°C \(Avg\), ([\d.-]+)°C \(Max\), ([\d.-]+)°C \(Min\)\s+'
            r'- Wind Speed: ([\d.]+) m/s \(Avg\)\s+'
            r'- Pressure: ([\d.]+) hPa \(Avg\)\s+'
            r'- Travel Advice: ([^\n]+)\s+'
            r'- Clothing Suggestion: ([^\n]+)'
        )
        matches = time_point_pattern.findall(content)
        for match in matches:
            time_point_data = {
                "index": int(match[0]),
                "time": match[1],
                "temperature": {
                    "avg": float(match[2]),
                    "max": float(match[3]),
                    "min": float(match[4])
                },
                "wind_speed": float(match[5]),
                "pressure": float(match[6]),
                "travel_advice": match[7].strip(),
                "clothing_suggestion": match[8].strip()
            }
            data["time_points"].append(time_point_data)

        # 解析天气趋势
        temp_trend_match = re.search(r'- Temperature Trend: ([^\n]+)', content)
        wind_trend_match = re.search(r'- Wind Trend: ([^\n]+)', content)
        reminders_match = re.search(r'- Key Reminders: ([^\n]+)', content)

        if temp_trend_match:
            data["trend"]["temperature"] = temp_trend_match.group(1)
        if wind_trend_match:
            data["trend"]["wind"] = wind_trend_match.group(1)
        if reminders_match:
            data["trend"]["reminders"] = reminders_match.group(1)

        return data

    except Exception as e:
        return {"success": False, "message": f"Weather parse error: {str(e)}"}


# 天气图表数据生成函数
def get_chart_data_from_weather():
    weather_data = parse_weather_file(WEATHER_FILE_PATH)
    if not weather_data["success"]:
        return {"success": False, "message": weather_data["message"]}

    # 从时间点数据中提取温度和风速信息用于图表
    chart_data = []
    for point in weather_data["time_points"]:
        chart_data.append({
            "time": point["time"],
            "temperature": point["temperature"]["avg"],
            "wind_speed": point["wind_speed"]
        })

    return {"success": True, "data": chart_data}


# 空气质量数据解析函数
def parse_air_quality_txt(file_path):
    if not file_path.exists():
        return {"success": False, "message": f"File not found: {file_path}"}

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        # 解析核心数据
        data = {
            "success": True,
            "date_range": "",
            "time_points": [],
            "summary": {
                "trend": "",
                "reminders": "",
                "gaseous_status": ""
            }
        }

        # 1. 解析日期范围
        date_range_match = re.search(
            r'### Nottingham Region 2-Day Air Quality Travel Guide \((\d{4}-\d{2}-\d{2} to \d{4}-\d{2}-\d{2})\)', content)
        if date_range_match:
            data["date_range"] = date_range_match.group(1)

        # 2. 解析4个时间点数据
        time_point_pattern = re.compile(
            r'(\d+)\. 【([^】]+)】\s+'
            r'- Major Pollutant: ([^()]+) \(([^)]+)\)\s+'
            r'- Particulate Details: PM2\.5=([\d.]+)μg\/m³, PM10=([\d.]+)μg\/m³\s+'
            r'- Gaseous Pollutant Highlights: ([^\n]+)\s+'
            r'- Travel Advice: ([^\n]+)\s+'
            r'- Protection Measures: ([^\n]+)'
        )
        matches = time_point_pattern.findall(content)
        for match in matches:
            data["time_points"].append({
                "index": int(match[0]),
                "time": match[1],
                "major_pollutant": match[2].strip(),
                "concentration_level": match[3].strip(),
                "pm25": float(match[4]),
                "pm10": float(match[5]),
                "gaseous_highlights": match[6].strip(),
                "travel_advice": match[7].strip(),
                "protection_measures": match[8].strip()
            })

        # 3. 解析总体摘要
        trend_match = re.search(r'- Pollution Trend: ([^\n]+)', content)
        reminders_match = re.search(r'- Key Reminders: ([^\n]+)', content)
        gaseous_status_match = re.search(r'- Overall Gaseous Pollutant Status: ([^\n]+)', content)

        if trend_match:
            data["summary"]["trend"] = trend_match.group(1)
        if reminders_match:
            data["summary"]["reminders"] = reminders_match.group(1)
        if gaseous_status_match:
            data["summary"]["gaseous_status"] = gaseous_status_match.group(1)

        return data

    except Exception as e:
        return {"success": False, "message": f"Parse error: {str(e)}"}


# 空气质量统计文件解析函数
def parse_statistics_file(file_path):
    if not file_path.exists():
        return {"success": False, "message": f"Statistics file not found: {file_path}"}

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        # 分割4个时间点的统计数据
        result_sections = re.split(r'#################### Prediction Result \d/4 ####################', content)[1:-1]
        chart_data = []

        for section in result_sections:
            # 提取预测时间
            time_match = re.search(r'Prediction Time: (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) UTC', section)
            # 提取PM2.5平均值
            pm25_avg_match = re.search(r'PM2\.5 \(Fine Particulate Matter\):\s+Average Value: ([\d.]+)', section)
            # 提取PM10平均值
            pm10_avg_match = re.search(r'PM10 \(Inhalable Particulate Matter\):\s+Average Value: ([\d.]+)', section)

            if time_match and pm25_avg_match and pm10_avg_match:
                chart_data.append({
                    "time": time_match.group(1),
                    "pm25": float(pm25_avg_match.group(1)),
                    "pm10": float(pm10_avg_match.group(1))
                })

        return {"success": True, "data": chart_data}

    except Exception as e:
        return {"success": False, "message": f"Statistics parse error: {str(e)}"}


# 导航页面
@app.route("/")
def home():
    return render_template("home.html")


# 天气页面
@app.route("/weather")
def weather():
    return render_template("weather.html")


# 空气质量页面
@app.route("/pollution")
def pollution():
    return render_template("pollution.html")


# 天气数据接口
@app.route("/api/weather-data")
def get_weather_data():
    return jsonify(parse_weather_file(WEATHER_FILE_PATH))


# 天气图表数据接口
@app.route("/api/weather-chart-data")
def get_weather_chart_data():
    return jsonify(get_chart_data_from_weather())


# 空气质量数据接口
@app.route("/api/pollution-data")
def get_pollution_data():
    return jsonify(parse_air_quality_txt(TXT_FILE_PATH))


# 空气质量图表数据接口
@app.route("/api/pollution-chart-data")
def get_pollution_chart_data():
    return jsonify(parse_statistics_file(STATISTICS_FILE_PATH))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)