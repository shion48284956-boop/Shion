
import streamlit as st
import requests
import pandas as pd
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import unquote

# ==========================================
# 1. 기본 설정
# ==========================================

st.set_page_config(
    page_title="오늘의 날씨",
    page_icon="🌤️",
    layout="wide"
)

KST = ZoneInfo("Asia/Seoul")

st.markdown("""
<style>
    .main-title {
        font-size: 34px;
        font-weight: 800;
        text-align: center;
        margin-bottom: 5px;
    }
    .sub-title {
        text-align: center;
        color: gray;
        margin-bottom: 25px;
    }
    .weather-icon {
        font-size: 35px;
    }
    div[data-testid="stMetric"] {
        background-color: rgba(128,128,128,0.08);
        padding: 12px;
        border-radius: 12px;
    }
</style>
""", unsafe_allow_html=True)

# ==========================================
# 2. 지역 및 기상청 격자 좌표
# ==========================================

REGIONS = {
    "서울": {"nx": 60, "ny": 127, "city": "서울"},
    "경기": {"nx": 60, "ny": 121, "city": "수원"},
    "인천": {"nx": 55, "ny": 124, "city": "인천"},
    "강원": {"nx": 73, "ny": 134, "city": "춘천"},
    "충북": {"nx": 69, "ny": 106, "city": "청주"},
    "충남": {"nx": 55, "ny": 106, "city": "홍성"},
    "대전": {"nx": 67, "ny": 100, "city": "대전"},
    "세종": {"nx": 66, "ny": 103, "city": "세종"},
    "전북": {"nx": 63, "ny": 89, "city": "전주"},
    "전남": {"nx": 51, "ny": 67, "city": "무안"},
    "광주": {"nx": 58, "ny": 74, "city": "광주"},
    "경북": {"nx": 91, "ny": 106, "city": "안동"},
    "경남": {"nx": 90, "ny": 77, "city": "창원"},
    "대구": {"nx": 89, "ny": 90, "city": "대구"},
    "부산": {"nx": 98, "ny": 76, "city": "부산"},
    "울산": {"nx": 102, "ny": 84, "city": "울산"},
    "제주": {"nx": 52, "ny": 38, "city": "제주"}
}

# ==========================================
# 3. 날씨 아이콘 및 설명
# ==========================================

def weather_info(sky, pty):
    pty = str(pty or "0")
    sky = str(sky or "1")

    rain_types = {
        "1": ("🌧️", "비"),
        "2": ("🌨️", "비 또는 눈"),
        "3": ("❄️", "눈"),
        "4": ("🌦️", "소나기"),
        "5": ("🌦️", "빗방울"),
        "6": ("🌨️", "빗방울과 눈날림"),
        "7": ("🌨️", "눈날림")
    }

    if pty in rain_types:
        return rain_types[pty]

    sky_types = {
        "1": ("☀️", "맑음"),
        "3": ("⛅", "구름 많음"),
        "4": ("☁️", "흐림")
    }

    return sky_types.get(sky, ("🌤️", "정보 없음"))


# ==========================================
# 4. 기상청 API 호출
# ==========================================

@st.cache_data(ttl=1800)
def get_weather(nx, ny):

    api_key = unquote(str(st.secrets["kma_api"]).strip())

    url = (
        "https://apis.data.go.kr/1360000/"
        "VilageFcstInfoService_2.0/getVilageFcst"
    )

    now = datetime.now(KST)
    ready_time = now.replace(tzinfo=None) - timedelta(minutes=10)

    base_hours = [2, 5, 8, 11, 14, 17, 20, 23]

    candidates = []

    for day_offset in range(3):
        day = (now - timedelta(days=day_offset)).date()

        for hour in base_hours:
            candidate = datetime.combine(
                day,
                datetime.min.time()
            ).replace(hour=hour)

            if candidate <= ready_time:
                candidates.append(candidate)

    candidates.sort(reverse=True)

    last_error = "기상청에서 예보 자료를 찾지 못했습니다."

    for base in candidates[:12]:

        params = {
            "serviceKey": api_key,
            "pageNo": 1,
            "numOfRows": 1000,
            "dataType": "JSON",
            "base_date": base.strftime("%Y%m%d"),
            "base_time": base.strftime("%H00"),
            "nx": nx,
            "ny": ny
        }

        try:
            response = requests.get(
                url,
                params=params,
                timeout=20
            )
            response.raise_for_status()

            result = response.json()["response"]
            header = result["header"]

            if header["resultCode"] != "00":
                last_error = header.get("resultMsg", "API 오류")
                continue

            items = result["body"]["items"]["item"]

            if items:
                return items

        except Exception as e:
            last_error = str(e)

    raise RuntimeError(last_error)


# ==========================================
# 5. 예보 데이터 정리
# ==========================================

def organize_weather(items):

    data = {}

    for item in items:

        date = item["fcstDate"]
        time = item["fcstTime"]
        category = item["category"]
        value = item["fcstValue"]

        key = (date, time)

        if key not in data:
            data[key] = {}

        data[key][category] = value

    return data


def find_period(data, date, target_hour):

    date_str = date.strftime("%Y%m%d")

    periods = {
        "아침": (5, 10, 8),
        "정오": (11, 16, 13),
        "저녁": (17, 22, 19)
    }

    for name, (start, end, target) in periods.items():

        if target != target_hour:
            continue

        available = []

        for (d, t), values in data.items():

            hour = int(t[:2])

            if d == date_str and start <= hour <= end:
                available.append((abs(hour - target), values))

        if available:
            return min(available, key=lambda x: x[0])[1]

    return None


def get_daily_extremes(data, date):

    date_str = date.strftime("%Y%m%d")

    minimum = None
    maximum = None

    for (d, t), values in data.items():

        if d != date_str:
            continue

        if "TMN" in values:
            minimum = float(values["TMN"])

        if "TMX" in values:
            maximum = float(values["TMX"])

    return minimum, maximum


# ==========================================
# 6. 미세먼지 API (선택 기능)
# ==========================================

@st.cache_data(ttl=1800)
def get_dust(region):

    if "airkorea_api" not in st.secrets:
        return None, None

    sido_names = {
        "서울": "서울",
        "경기": "경기",
        "인천": "인천",
        "강원": "강원",
        "충북": "충북",
        "충남": "충남",
        "대전": "대전",
        "세종": "세종",
        "전북": "전북",
        "전남": "전남",
        "광주": "광주",
        "경북": "경북",
        "경남": "경남",
        "대구": "대구",
        "부산": "부산",
        "울산": "울산",
        "제주": "제주"
    }

    url = (
        "https://apis.data.go.kr/B552584/"
        "ArpltnInforInqireSvc/getCtprvnRltmMesureDnsty"
    )

    params = {
        "serviceKey": unquote(str(st.secrets["airkorea_api"]).strip()),
        "returnType": "json",
        "numOfRows": 100,
        "pageNo": 1,
        "sidoName": sido_names[region],
        "ver": "1.0"
    }

    try:
        response = requests.get(
            url,
            params=params,
            timeout=15
        )
        response.raise_for_status()

        result = response.json()
        items = result.get("response", {}).get(
            "body", {}
        ).get("items", [])

        pm10_values = []
        pm25_values = []

        for item in items:

            try:
                value = int(item["pm10Value"])
                pm10_values.append(value)
            except (ValueError, TypeError, KeyError):
                pass

            try:
                value = int(item["pm25Value"])
                pm25_values.append(value)
            except (ValueError, TypeError, KeyError):
                pass

        pm10 = (
            round(sum(pm10_values) / len(pm10_values))
            if pm10_values else None
        )

        pm25 = (
            round(sum(pm25_values) / len(pm25_values))
            if pm25_values else None
        )

        return pm10, pm25

    except Exception:
        return None, None


def dust_level(value):

    if value is None:
        return "측정 정보 없음"

    if value <= 30:
        return "좋음"
    elif value <= 80:
        return "보통"
    elif value <= 150:
        return "나쁨"
    else:
        return "매우 나쁨"


# ==========================================
# 7. 옷차림 추천
# ==========================================

def clothes_recommend(temp, rain):

    if temp is None:
        return "기온 정보를 확인할 수 없습니다."

    if temp < 5:
        result = "두꺼운 외투와 따뜻한 옷을 준비하세요."
    elif temp < 12:
        result = "코트나 두꺼운 겉옷을 추천합니다."
    elif temp < 20:
        result = "가디건이나 가벼운 겉옷을 챙기세요."
    elif temp < 28:
        result = "얇고 편안한 옷차림이 좋습니다."
    else:
        result = "통풍이 잘되는 가벼운 옷을 추천합니다."

    if rain:
        result += " 우산도 챙기세요."

    return result


# ==========================================
# 8. 화면 제목
# ==========================================

st.markdown(
    '<div class="main-title">🌤️ 오늘의 날씨</div>',
    unsafe_allow_html=True
)

st.markdown(
    '<div class="sub-title">전국 지역별 3일 기상예보</div>',
    unsafe_allow_html=True
)

now = datetime.now(KST)

st.caption(
    f"📅 {now.strftime('%Y년 %m월 %d일 %A')} "
    f" | 마지막 화면 확인 시간: {now.strftime('%H:%M')}"
)

# ==========================================
# 9. 지역 선택
# ==========================================

col1, col2 = st.columns([4, 1])

with col1:
    region = st.selectbox(
        "📍 지역을 선택하세요",
        list(REGIONS.keys()),
        index=0
    )

with col2:
    st.write("")
    st.write("")
    if st.button("🔄 새로고침", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

st.info(
    f"📍 {region} 지역의 대표 지점인 "
    f"{REGIONS[region]['city']} 기준 예보입니다."
)

# ==========================================
# 10. 날씨 데이터 가져오기
# ==========================================

try:

    with st.spinner(f"{region} 날씨 정보를 불러오는 중입니다..."):

        region_info = REGIONS[region]

        items = get_weather(
            region_info["nx"],
            region_info["ny"]
        )

        weather_data = organize_weather(items)

        pm10, pm25 = get_dust(region)

    st.success("날씨 정보를 불러왔습니다.")

except Exception as e:

    st.error("날씨 정보를 불러오지 못했습니다.")
    st.error(f"오류 내용: {e}")

    st.info(
        "API 인증키와 Streamlit Secrets 설정을 확인해 주세요."
    )

    st.stop()


# ==========================================
# 11. 날짜별 날씨 카드
# ==========================================

st.subheader("📅 3일간 날씨 예보")

period_hours = {
    "아침": 8,
    "정오": 13,
    "저녁": 19
}

chart_rows = []
daily_temps = []

for day_offset in range(3):

    forecast_date = now.date() + timedelta(days=day_offset)

    minimum, maximum = get_daily_extremes(
        weather_data,
        forecast_date
    )

    daily_temps.append({
        "날짜": forecast_date.strftime("%m/%d"),
        "최저 기온": minimum,
        "최고 기온": maximum
    })

    with st.container(border=True):

        if day_offset == 0:
            st.markdown("### ☀️ 오늘")
        elif day_offset == 1:
            st.markdown("### 🌤️ 내일")
        else:
            st.markdown("### 🌥️ 모레")

        st.caption(forecast_date.strftime("%Y년 %m월 %d일"))

        min_text = (
            f"{minimum:.1f}°C" if minimum is not None else "-"
        )

        max_text = (
            f"{maximum:.1f}°C" if maximum is not None else "-"
        )

        m1, m2 = st.columns(2)

        m1.metric("최저 기온", min_text)
        m2.metric("최고 기온", max_text)

        st.divider()

        for period_name, target_hour in period_hours.items():

            values = find_period(
                weather_data,
                forecast_date,
                target_hour
            )

            st.markdown(f"**🕒 {period_name}**")

            if values is None:

                st.caption(
                    "해당 시간대의 예보 자료가 없습니다."
                )
                st.divider()
                continue

            sky = values.get("SKY", "1")
            pty = values.get("PTY", "0")

            icon, condition = weather_info(sky, pty)

            temp = values.get("TMP")
            pop = values.get("POP")
            pcp = values.get("PCP")
            humidity = values.get("REH")
            wind = values.get("WSD")

            a, b = st.columns([1, 2])

            with a:
                st.markdown(
                    f'<div class="weather-icon">{icon}</div>',
                    unsafe_allow_html=True
                )
                st.write(condition)

            with b:

                st.metric(
                    "기온",
                    f"{temp}°C" if temp is not None else "-"
                )

            d1, d2, d3, d4 = st.columns(4)

            d1.metric(
                "강수확률",
                f"{pop}%" if pop is not None else "-"
            )

            d2.metric(
                "강수량",
                pcp if pcp is not None else "-"
            )

            d3.metric(
                "습도",
                f"{humidity}%" if humidity is not None else "-"
            )

            d4.metric(
                "풍속",
                f"{wind}m/s" if wind is not None else "-"
            )

            if temp is not None:
                chart_rows.append({
                    "시간": (
                        forecast_date.strftime("%m/%d")
                        + " "
                        + period_name
                    ),
                    "기온": float(temp)
                })

            st.divider()


# ==========================================
# 12. 기온 그래프
# ==========================================

st.subheader("📈 3일간 최저·최고 기온 변화")

chart_df = pd.DataFrame(daily_temps)

chart_df = chart_df.set_index("날짜")

if chart_df.notna().any().any():

    st.line_chart(
        chart_df,
        y=["최저 기온", "최고 기온"],
        use_container_width=True
    )

    st.caption(
        "기상청 단기예보에서 제공하는 일별 최저·최고 기온입니다."
    )

else:
    st.warning("기온 그래프를 표시할 자료가 없습니다.")


# ==========================================
# 13. 미세먼지 정보
# ==========================================

st.subheader("🌫️ 미세먼지 정보")

if pm10 is not None or pm25 is not None:

    d1, d2 = st.columns(2)

    with d1:
        st.metric(
            "미세먼지 PM10",
            f"{pm10}㎍/㎥" if pm10 is not None else "정보 없음",
            dust_level(pm10)
        )

    with d2:
        st.metric(
            "초미세먼지 PM2.5",
            f"{pm25}㎍/㎥" if pm25 is not None else "정보 없음",
            dust_level(pm25)
        )

    st.caption(
        "지역 내 측정소 자료의 평균값입니다."
    )

else:

    st.warning(
        "미세먼지 정보가 없습니다. "
        "에어코리아 API 키를 추가하면 확인할 수 있습니다."
    )


# ==========================================
# 14. 지역별 날씨 안내 및 옷차림
# ==========================================

st.subheader("💡 오늘의 날씨 안내")

today_values = find_period(
    weather_data,
    now.date(),
    13
)

if today_values is None:
    today_values = find_period(
        weather_data,
        now.date(),
        19
    )

if today_values is None:
    today_values = find_period(
        weather_data,
        now.date(),
        8
    )

if today_values is not None:

    temp = today_values.get("TMP")
    pty = today_values.get("PTY", "0")
    pop = today_values.get("POP", "0")

    icon, condition = weather_info(
        today_values.get("SKY", "1"),
        pty
    )

    st.markdown(
        f"### {icon} {region} 지역은 현재 예보 기준으로 {condition}입니다."
    )

    if temp is not None:

        st.write(
            f"예보 기온은 **{temp}°C**이며 "
            f"강수확률은 **{pop}%**입니다."
        )

    rain = pty != "0" or (
        pop is not None and int(pop) >= 50
    )

    st.info(
        "👕 옷차림 추천: "
        + clothes_recommend(
            float(temp) if temp is not None else None,
            rain
        )
    )

else:
    st.info(
        "오늘의 날씨 안내를 만들 예보 자료가 부족합니다."
    )


# ==========================================
# 15. 출처
# ==========================================

st.divider()

st.caption(
    "데이터 출처: 기상청 공공데이터포털 단기예보 API"
)

st.caption(
    "미세먼지 출처: 한국환경공단 에어코리아 API"
)

st.caption(
    "본 서비스는 지역 대표 격자를 기준으로 예보를 제공합니다."
)
