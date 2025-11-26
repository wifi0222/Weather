from flask import Flask, render_template, jsonify
import re
from pathlib import Path
import requests
from bs4 import BeautifulSoup
import json
from datetime import datetime
import time
import threading
from collections import deque

app = Flask(__name__)

# 文件路径配置
WEATHER_FILE_PATH = Path("Nottingham_Weather_Travel_Guide_complete.txt")
TXT_FILE_PATH = Path("Nottingham_Region_Travel_Guide_Full_Pollutants.txt")
STATISTICS_FILE_PATH = Path("Nottingham_Region_2025-11-16_to_2025-11-17_Air_Pollutant_Statistics.txt")

# 雷达数据缓存
radar_data_cache = {
    'images': [],
    'last_modified': '',
    'page_update_time': '',
    'last_fetch_time': 0
}
# 缓存刷新间隔（秒）
CACHE_REFRESH_INTERVAL = 300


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
            r'### Nottingham Region 2-Day Air Quality Travel Guide \((\d{4}-\d{2}-\d{2} to \d{4}-\d{2}-\d{2})\)',
            content)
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


# 雷达数据爬取函数
def fetch_radar_data():
    """
    从目标网站获取雷达图的更新时间和图片列表
    """
    # 主页面URL
    main_url = "https://cdn.fmi.fi/demos/eumetnet-web-site-radar-animator/"
    # 图片列表API URL
    images_api_url = "https://cdn.fmi.fi/demos/eumetnet-web-site-radar-animator/list-images/"

    # 添加请求头
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.5',
        'Referer': 'https://www.fmi.fi/',
    }

    try:
        # 1. 获取更新时间
        main_response = requests.get(main_url, headers=headers, timeout=10)
        main_response.raise_for_status()  # 检查请求是否成功

        soup = BeautifulSoup(main_response.text, 'html.parser')
        last_modified_element = soup.find('div', id='last-modified')

        if last_modified_element:
            update_time = last_modified_element.text.strip()
        else:
            update_time = "未找到更新时间"

        # 2. 获取图片列表
        images_response = requests.get(images_api_url, headers=headers, timeout=10)
        images_response.raise_for_status()

        radar_data = json.loads(images_response.text)

        # 解析图片数据
        last_modified_epoch = radar_data.get('lastModified', 0)
        last_modified_datetime = datetime.fromtimestamp(last_modified_epoch / 1000).strftime('%Y-%m-%d %H:%M:%S UTC')

        images = radar_data.get('images', [])

        # 提取图片信息
        image_info = []
        for img in images:
            epoch = img.get('epoch', 0)
            url = img.get('url', '')
            img_datetime = datetime.fromtimestamp(epoch / 1000).strftime('%Y-%m-%d %H:%M:%S')

            image_info.append({
                'datetime': img_datetime,
                'url': url,
                'epoch': epoch
            })

        return {
            'page_update_time': update_time,
            'data_last_modified': last_modified_datetime,
            'images': image_info
        }

    except requests.exceptions.RequestException as e:
        print(f"网络请求错误: {e}")
        return None
    except json.JSONDecodeError as e:
        print(f"JSON解析错误: {e}")
        return None
    except Exception as e:
        print(f"其他错误: {e}")
        return None


def update_radar_cache():
    """更新雷达数据缓存"""
    global radar_data_cache

    while True:
        try:
            new_data = fetch_radar_data()
            if new_data:
                radar_data_cache = {
                    'images': new_data['images'],
                    'last_modified': new_data['data_last_modified'],
                    'page_update_time': new_data['page_update_time'],
                    'last_fetch_time': time.time()
                }
                print(f"雷达数据缓存已更新，共{len(new_data['images'])}张图片")
        except Exception as e:
            print(f"更新雷达缓存时出错: {e}")

        # 等待指定时间后再次更新
        time.sleep(CACHE_REFRESH_INTERVAL)


# 在启动时立即获取一次数据
def init_radar_cache():
    """初始化雷达缓存"""
    global radar_data_cache
    new_data = fetch_radar_data()
    if new_data:
        radar_data_cache = {
            'images': new_data['images'],
            'last_modified': new_data['data_last_modified'],
            'page_update_time': new_data['page_update_time'],
            'last_fetch_time': time.time()
        }
        print(f"雷达缓存初始化完成，共{len(new_data['images'])}张图片")

# 初始化缓存
init_radar_cache()

# 启动缓存更新线程
cache_thread = threading.Thread(target=update_radar_cache, daemon=True)
cache_thread.start()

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


# 雷达数据接口
@app.route("/api/radar-data")
def get_radar_data():
    return jsonify({
        "success": len(radar_data_cache['images']) > 0,
        "images": radar_data_cache['images'],
        "last_modified": radar_data_cache['last_modified'],
        "page_update_time": radar_data_cache['page_update_time']
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)