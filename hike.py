# -*- coding: utf-8 -*-
"""
武功山 · 徒步推荐（带地图）

【运行】
    python hike.py
    浏览器自动打开 http://127.0.0.1:8001

【数据来源】
    天气：高德 weather API（amap_key.txt）
    打卡点：高德 POI（实测坐标，已内置）
    路线：内置 3 条武功山经典路线（坐标来自高德 POI，连线为示意）
    地图：Leaflet + 高德瓦片（无需额外 key）
    AI 建议：DeepSeek（api_key.txt）

【功能】
    1. 地图上画出 3 条路线，可点路线卡片高亮/居中
    2. 切换「地图 / 卫星」底图
    3. 看天气 → 自动判断适不适合 → AI 给路线建议 + 安全提示 + 装备清单
    4. 打卡点可点开地图定位、直达高德
"""

import json
import os
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST, PORT = "127.0.0.1", 8001
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AMAP_KEY_FILE = os.path.join(BASE_DIR, "amap_key.txt")
API_KEY_FILE = os.path.join(BASE_DIR, "api_key.txt")

PINGXIANG_ADCODE = "360300"

# ============================================================
# 内置数据：路线（含地图坐标）+ 打卡点
# 坐标来自高德 POI 实测；路线连线为示意，实际以景区步道为准
# ============================================================
ROUTES = [
    {
        "id": "classic",
        "name": "经典金顶穿越（2天1夜）",
        "color": "#e11d48",
        "via": ["龙山村", "发云界", "绝望坡", "金顶", "吊马桩", "石鼓寺"],
        "waypoints": [
            {"name": "龙山村登山口", "lng": 114.176515, "lat": 27.534470},
            {"name": "发云界", "lng": 114.196564, "lat": 27.523537},
            {"name": "绝望坡", "lng": 114.198791, "lat": 27.485016},
            {"name": "金顶", "lng": 114.178404, "lat": 27.452146},
            {"name": "吊马桩", "lng": 114.180613, "lat": 27.463126},
            {"name": "石鼓寺", "lng": 114.155081, "lat": 27.466864},
        ],
        "distance_km": 22,
        "ascent_m": 1600,
        "difficulty": "中高",
        "duration": "2 天 1 夜",
        "checkins": ["发云界", "绝望坡", "金顶"],
        "tags": ["经典", "云海", "露营"],
        "tip": "夜宿发云界或绝望坡营地，第二天去金顶看日出。",
    },
    {
        "id": "lite",
        "name": "轻装一日 · 索道上下",
        "color": "#2563eb",
        "via": ["石鼓寺", "中庵索道", "金顶"],
        "waypoints": [
            {"name": "石鼓寺", "lng": 114.155081, "lat": 27.466864},
            {"name": "中庵索道下站", "lng": 114.156079, "lat": 27.465647},
            {"name": "中庵索道上站", "lng": 114.172200, "lat": 27.458082},
            {"name": "金顶索道", "lng": 114.172811, "lat": 27.451541},
            {"name": "金顶", "lng": 114.178404, "lat": 27.452146},
        ],
        "distance_km": 6,
        "ascent_m": 400,
        "difficulty": "轻松",
        "duration": "半天 – 1 天",
        "checkins": ["中庵", "金顶", "世纪之碑"],
        "tags": ["亲子", "省力", "首次"],
        "tip": "坐中庵索道上下，适合带老人小孩或第一次来武功山。",
    },
    {
        "id": "shenzi",
        "name": "沈子村一日登顶",
        "color": "#059669",
        "via": ["沈子村登山口", "金顶", "吊马桩"],
        "waypoints": [
            {"name": "沈子村登山口", "lng": 114.121107, "lat": 27.450518},
            {"name": "金顶", "lng": 114.178404, "lat": 27.452146},
            {"name": "吊马桩", "lng": 114.180613, "lat": 27.463126},
        ],
        "distance_km": 10,
        "ascent_m": 1100,
        "difficulty": "中",
        "duration": "5 – 7 小时",
        "checkins": ["沈子村", "金顶", "吊马桩"],
        "tags": ["徒步", "一日", "体力"],
        "tip": "一日往返强度较大，早上 7 点前出发，带够水。",
    },
]

POIS = [
    {"name": "武功山风景名胜区金顶景区", "lng": 114.178404, "lat": 27.452146, "note": "主峰 1918m，日出/星空"},
    {"name": "金顶世纪之碑", "lng": 114.178549, "lat": 27.452036, "note": "必打卡碑"},
    {"name": "发云界", "lng": 114.196564, "lat": 27.523537, "note": "云海最佳点"},
    {"name": "发云界观景台", "lng": 114.204840, "lat": 27.522706, "note": "看云海"},
    {"name": "绝望坡", "lng": 114.198791, "lat": 27.485016, "note": "经典爬坡段"},
    {"name": "吊马桩", "lng": 114.180613, "lat": 27.463126, "note": "补给/住宿点"},
    {"name": "中庵索道下站", "lng": 114.156079, "lat": 27.465647, "note": "索道入口"},
    {"name": "中庵索道上站", "lng": 114.172200, "lat": 27.458082, "note": "索道出口"},
    {"name": "金顶索道", "lng": 114.172811, "lat": 27.451541, "note": "金顶段索道"},
    {"name": "观音宕草甸星空营地", "lng": 114.184936, "lat": 27.472292, "note": "露营/帐篷"},
    {"name": "沈子村登山口停车场", "lng": 114.121107, "lat": 27.450518, "note": "一日登顶起点"},
    {"name": "石鼓寺", "lng": 114.155081, "lat": 27.466864, "note": "索道口 / 经典出口"},
    {"name": "武功山游客服务中心", "lng": 114.129437, "lat": 27.489023, "note": "买票/换乘"},
]


# ============================================================
# key / 接口
# ============================================================
def read_key(path):
    if not os.path.exists(path):
        return ""
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        raw = f.read()
    k = "".join(raw.split()).strip('"').strip("'")
    if k.lower().startswith("bearer"):
        k = k[6:].lstrip(":").strip()
    if "在这里粘贴" in k:
        return ""
    return k


def get_amap_key():
    return read_key(AMAP_KEY_FILE)


def get_deepseek_key():
    return read_key(API_KEY_FILE)


# ============================================================
# 地形（Open-Meteo 海拔）+ 打卡点照片（高德 detail）
# ============================================================
TERRAIN_CACHE = os.path.join(BASE_DIR, "terrain_cache.json")
PHOTO_CACHE = os.path.join(BASE_DIR, "poi_photos.json")
TERRAIN_BOUNDS = {"south": 27.43, "north": 27.56, "west": 114.09, "east": 114.23}
TERRAIN_N = 33
TERRAIN_VER = 2


def build_terrain():
    """生成 33x33 海拔网格并缓存；失败的批次自动重试，缺的用同行均值补"""
    if os.path.exists(TERRAIN_CACHE):
        try:
            with open(TERRAIN_CACHE, "r", encoding="utf-8") as f:
                d = json.load(f)
            if (d.get("elevations") and d.get("nx") == TERRAIN_N
                    and d.get("ver") == TERRAIN_VER):
                return d
        except Exception:
            pass

    b = TERRAIN_BOUNDS
    nx = nz = TERRAIN_N
    lats, lons = [], []
    for j in range(nz):
        for i in range(nx):
            lons.append(b["west"] + (b["east"] - b["west"]) * i / (nx - 1))
            lats.append(b["north"] - (b["north"] - b["south"]) * j / (nz - 1))

    elevs = [None] * len(lats)
    for start in range(0, len(lats), 100):
        end = min(start + 100, len(lats))
        for attempt in range(3):
            try:
                la = ",".join(f"{v:.5f}" for v in lats[start:end])
                lo = ",".join(f"{v:.5f}" for v in lons[start:end])
                url = f"https://api.open-meteo.com/v1/elevation?latitude={la}&longitude={lo}"
                d2 = json.loads(urllib.request.urlopen(url, timeout=30).read().decode("utf-8"))
                vals = d2.get("elevation", [])
                if len(vals) == end - start:
                    for k, v in enumerate(vals):
                        elevs[start + k] = float(v)
                    break
            except Exception:
                pass

    # 补缺失：先用同一行的均值，实在没有就用全局均值
    for j in range(nz):
        row = elevs[j * nx:(j + 1) * nx]
        valid = [v for v in row if v is not None]
        if valid:
            avg = sum(valid) / len(valid)
            for i in range(nx):
                if elevs[j * nx + i] is None:
                    elevs[j * nx + i] = avg
    allvalid = [v for v in elevs if v is not None]
    avg_all = sum(allvalid) / len(allvalid) if allvalid else 0.0
    elevs = [round(v if v is not None else avg_all, 1) for v in elevs]

    out = {"bounds": b, "nx": nx, "nz": nz, "elevations": elevs, "ver": TERRAIN_VER}
    try:
        with open(TERRAIN_CACHE, "w", encoding="utf-8") as f:
            json.dump(out, f)
    except Exception:
        pass
    return out


def build_poi_photos():
    """用高德 POI detail 拿每个打卡点的照片（首次约 20 秒）"""
    if os.path.exists(PHOTO_CACHE):
        try:
            with open(PHOTO_CACHE, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                return d
        except Exception:
            pass

    key = get_amap_key()
    out = {}
    if not key:
        return out

    for p in POIS:
        name = p["name"]
        try:
            q = urllib.parse.quote(name)
            url = (f"https://restapi.amap.com/v3/place/text?keywords={q}"
                   f"&city={PINGXIANG_ADCODE}&output=json&key={key}")
            d = json.loads(urllib.request.urlopen(url, timeout=15).read().decode("utf-8"))
            pois = d.get("pois", [])
            pid = pois[0].get("id", "") if pois else ""
            if not pid:
                out[name] = []
                continue
            url2 = f"https://restapi.amap.com/v3/place/detail?id={pid}&key={key}"
            d2 = json.loads(urllib.request.urlopen(url2, timeout=15).read().decode("utf-8"))
            p2 = (d2.get("pois") or [{}])[0]
            out[name] = [ph.get("url") for ph in (p2.get("photos") or []) if ph.get("url")][:3]
        except Exception:
            out[name] = []

    try:
        with open(PHOTO_CACHE, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False)
    except Exception:
        pass
    return out


def fetch_weather():
    key = get_amap_key()
    if not key:
        return {"error": "没读到 amap_key.txt"}
    url = (f"https://restapi.amap.com/v3/weather/weatherInfo"
           f"?city={PINGXIANG_ADCODE}&extensions=all&key={key}")
    try:
        d = json.loads(urllib.request.urlopen(url, timeout=20).read().decode("utf-8"))
        if d.get("status") != "1":
            return {"error": f"高德返回错误：{d.get('info')}"}
        f = d["forecasts"][0]
        return {"city": f.get("city"), "reporttime": f.get("reporttime"), "casts": f.get("casts", [])}
    except Exception as e:
        return {"error": str(e)}


def ai_advice(date_str, cast):
    key = get_deepseek_key()
    if not key:
        return {"error": "没读到 api_key.txt 里的 DeepSeek Key"}

    routes_text = "\n".join(
        f"- {r['name']}：{' → '.join(r['via'])}；约 {r['distance_km']}km，爬升 {r['ascent_m']}m，"
        f"难度 {r['difficulty']}，用时 {r['duration']}；打卡点：{'、'.join(r['checkins'])}；{r['tip']}"
        for r in ROUTES
    )
    pois_text = "、".join(p["name"] for p in POIS[:10])

    prompt = f"""你是武功山徒步向导。今天是 {datetime.now():%Y-%m-%d}。

【{date_str} 武功山天气】
白天 {cast.get('dayweather')}，夜间 {cast.get('nightweather')}，气温 {cast.get('daytemp')}~{cast.get('nighttemp')}℃，
{cast.get('daywind')}风 {cast.get('daypower')}级。

【可选路线】
{routes_text}

【打卡点】
{pois_text}

请输出一份给游客看的 Markdown 建议，包含这四节：
## 今天适合登山吗
（结合天气给结论 + 一句理由；下雨/大风/低温要说清楚）
## 推荐走哪条路线
（选一条最合适的，说清为什么）
## 安全提示
（3–5 条，结合天气：防滑、保暖、防风、索道停运风险等）
## 装备清单
（5–8 条，简洁）
要求：语言简洁，旅游向导口吻，400 字以内。"""

    payload = {
        "model": "deepseek-chat",
        "messages": [
            {"role": "system", "content": "你是武功山徒步向导，回答简洁实用。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.6,
        "stream": False,
    }
    req = urllib.request.Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        d = json.loads(urllib.request.urlopen(req, timeout=90).read().decode("utf-8"))
        return {"advice": d["choices"][0]["message"]["content"]}
    except urllib.error.HTTPError as e:
        return {"error": f"AI 接口 HTTP {e.code}"}
    except Exception as e:
        return {"error": str(e)}


# ============================================================
# 社区（SQLite）
# ============================================================
DB_FILE = os.path.join(BASE_DIR, "hike_community.db")


def db_conn():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db_conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS posts(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            author TEXT,
            title TEXT NOT NULL,
            content TEXT,
            route_id TEXT,
            likes INTEGER DEFAULT 0)""")
        c.execute("""CREATE TABLE IF NOT EXISTS replies(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            author TEXT,
            content TEXT NOT NULL)""")
        n = c.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
        if n == 0:
            now = datetime.now().strftime("%Y-%m-%d %H:%M")
            seeds = [
                ("小雨天能去吗？", "打算周末去，预报有小雨，走索道线安全吗？", "lite", "徒步小白", 3),
                ("经典穿越要不要请向导？", "第一次走龙山村到金顶，两天一夜，需要请向导吗？", "classic", "老李", 5),
                ("沈子村一日登顶累不累？", "平时有跑步习惯，一天往返金顶强度怎么样？", "shenzi", "山野", 2),
            ]
            for title, content, rid, author, likes in seeds:
                c.execute("INSERT INTO posts(created_at,author,title,content,route_id,likes) VALUES(?,?,?,?,?,?)",
                          (now, author, title, content, rid, likes))
            c.execute("INSERT INTO replies(post_id,created_at,author,content) VALUES(?,?,?,?)",
                      (1, now, "向导阿强", "索道线小雨可以走，注意台阶湿滑就行。"))
            c.execute("INSERT INTO replies(post_id,created_at,author,content) VALUES(?,?,?,?)",
                      (2, now, "走过三次", "最好请一个，岔路多，雾天容易走错。"))


def list_posts():
    with db_conn() as c:
        rows = c.execute("""
            SELECT p.*, (SELECT COUNT(*) FROM replies r WHERE r.post_id = p.id) AS reply_count
            FROM posts p ORDER BY p.id DESC
        """).fetchall()
        return [dict(r) for r in rows]


def get_post(pid):
    with db_conn() as c:
        p = c.execute("SELECT * FROM posts WHERE id = ?", (pid,)).fetchone()
        if not p:
            return {"error": "帖子不存在"}
        rs = c.execute("SELECT * FROM replies WHERE post_id = ? ORDER BY id", (pid,)).fetchall()
        d = dict(p)
        d["replies"] = [dict(r) for r in rs]
        return d


def create_post(data):
    author = (data.get("author") or "匿名").strip()[:20] or "匿名"
    title = (data.get("title") or "").strip()[:80]
    content = (data.get("content") or "").strip()[:1500]
    route_id = (data.get("route_id") or "").strip()[:20]
    if not title:
        return {"error": "标题不能为空"}
    with db_conn() as c:
        cur = c.execute(
            "INSERT INTO posts(created_at,author,title,content,route_id) VALUES(?,?,?,?,?)",
            (datetime.now().strftime("%Y-%m-%d %H:%M"), author, title, content, route_id))
        return {"ok": True, "id": cur.lastrowid}


def create_reply(pid, data):
    content = (data.get("content") or "").strip()[:800]
    author = (data.get("author") or "匿名").strip()[:20] or "匿名"
    if not content:
        return {"error": "回复不能为空"}
    with db_conn() as c:
        exists = c.execute("SELECT 1 FROM posts WHERE id = ?", (pid,)).fetchone()
        if not exists:
            return {"error": "帖子不存在"}
        c.execute("INSERT INTO replies(post_id,created_at,author,content) VALUES(?,?,?,?)",
                  (pid, datetime.now().strftime("%Y-%m-%d %H:%M"), author, content))
        return {"ok": True}


def like_post(pid):
    with db_conn() as c:
        c.execute("UPDATE posts SET likes = likes + 1 WHERE id = ?", (pid,))
        return {"ok": True}


# ============================================================
# 前端页面
# ============================================================
HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>武功山 · 徒步推荐</title>
<link rel="stylesheet" href="https://cdn.bootcdn.net/ajax/libs/leaflet/1.9.4/leaflet.css">
<script src="https://cdn.bootcdn.net/ajax/libs/leaflet/1.9.4/leaflet.js"></script>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/OrbitControls.js"></script>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif;
    background: #f0f3f7; color: #1f2328; line-height: 1.7; padding: 20px 14px;
  }
  .wrap { max-width: 860px; margin: 0 auto; }
  h1 { font-size: 24px; margin-bottom: 4px; }
  .sub { color: #6b7280; font-size: 13px; margin-bottom: 16px; }
  .card {
    background: #fff; border-radius: 14px; padding: 18px;
    box-shadow: 0 1px 4px rgba(0,0,0,.06); margin-bottom: 14px;
  }
  h2 { font-size: 16px; margin-bottom: 10px; color: #0f4c81; }
  select, button {
    font-size: 14px; padding: 9px 12px; border-radius: 8px;
    border: 1px solid #d1d5db; font-family: inherit;
  }
  button { cursor: pointer; }
  .btn-main { background: #0f4c81; color: #fff; border: none; }
  .btn-main:hover { background: #0a3a63; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .weather-big { font-size: 26px; font-weight: 700; }
  .weather-meta { color: #6b7280; font-size: 13px; margin-top: 4px; }
  .ok { color: #15803d; font-weight: 700; }
  .bad { color: #dc2626; font-weight: 700; }
  .warn { color: #b45309; font-weight: 700; }
  #map { height: 420px; border-radius: 12px; }
  #map3d { display: none; height: 420px; border-radius: 12px; overflow: hidden; background: #0b1b2b; }
  .hud3d {
    position: absolute; left: 10px; bottom: 10px; z-index: 500; display: none;
    background: rgba(11,27,43,.82); color: #dbeafe; font-size: 12px;
    padding: 6px 10px; border-radius: 8px; max-width: 70%;
  }
  .route {
    border: 1px solid #e5e7eb; border-radius: 10px; padding: 13px 14px;
    margin-bottom: 10px; cursor: pointer; transition: border-color .15s;
  }
  .route:hover { border-color: #93c5fd; }
  .route.active { border-color: #0f4c81; box-shadow: 0 0 0 2px rgba(15,76,129,.12); }
  .mini {
    display: inline-block; background: #0f4c81; color: #fff; padding: 4px 10px;
    border-radius: 6px; font-size: 12px; cursor: pointer;
  }
  .route h3 { font-size: 15px; margin-bottom: 6px; display: flex; align-items: center; gap: 8px; }
  .dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }
  .tags span {
    display: inline-block; font-size: 12px; padding: 2px 9px; border-radius: 99px;
    background: #eef4fb; color: #0f4c81; margin-right: 6px;
  }
  .meta { font-size: 13px; color: #4b5563; margin-top: 5px; }
  .poi { display: flex; justify-content: space-between; padding: 7px 0; border-bottom: 1px dashed #e5e7eb; font-size: 14px; }
  .poi:last-child { border: none; }
  .poi a { color: #0f4c81; text-decoration: none; font-size: 13px; }
  .advice {
    white-space: pre-wrap; background: #f9fafb; border: 1px solid #e5e7eb;
    border-radius: 10px; padding: 14px; font-size: 14px; display: none;
  }
  .advice h3 { font-size: 15px; color: #0f4c81; margin: 12px 0 4px; }
  .advice h4 { font-size: 14px; color: #0f4c81; margin: 10px 0 4px; }
  .legend { display: flex; gap: 14px; flex-wrap: wrap; font-size: 12px; color: #4b5563; margin-top: 8px; }
  .legend b { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 5px; }
  .map-tools { position: absolute; top: 10px; right: 10px; z-index: 500; display: flex; gap: 6px; }
  .map-tools button {
    padding: 5px 10px; font-size: 12px; background: #fff; border: 1px solid #d1d5db;
    border-radius: 6px;
  }
  .map-tools button.on { background: #0f4c81; color: #fff; border-color: #0f4c81; }
  .field {
    font-size: 14px; padding: 8px 10px; border: 1px solid #d1d5db; border-radius: 8px;
    font-family: inherit; outline: none;
  }
  .field:focus { border-color: #93c5fd; }
  textarea.field { resize: vertical; }
  .post { border: 1px solid #e5e7eb; border-radius: 10px; padding: 12px 14px; margin-bottom: 10px; }
  .post-head { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; }
  .post-title { font-weight: 700; font-size: 15px; }
  .post-meta { color: #9ca3af; font-size: 12px; }
  .post-content { font-size: 14px; color: #374151; margin: 6px 0; white-space: pre-wrap; }
  .post-actions { display: flex; gap: 14px; font-size: 13px; }
  .post-actions a { color: #0f4c81; cursor: pointer; text-decoration: none; }
  .replies { margin-top: 10px; border-top: 1px dashed #e5e7eb; padding-top: 8px; }
  .reply { font-size: 13px; padding: 4px 0; }
  .reply b { color: #0f4c81; }
  .reply-form { display: flex; gap: 6px; margin-top: 8px; flex-wrap: wrap; }
  .reply-form input { flex: 1; min-width: 120px; }
  .badge {
    display: inline-block; font-size: 11px; padding: 1px 8px; border-radius: 99px;
    background: #eef4fb; color: #0f4c81; margin-left: 6px;
  }
  .foot { color: #9ca3af; font-size: 12px; text-align: center; margin-top: 18px; }
  @media (max-width: 560px) {
    h1 { font-size: 20px; }
    #map { height: 320px; }
    #map3d { height: 320px; }
  }
</style>
</head>
<body>
<div class="wrap">
  <h1>武功山 · 徒步推荐</h1>
  <div class="sub">选日期 · 看地图 · 挑路线 · AI 给建议</div>

  <div class="card">
    <h2>① 路线地图</h2>
    <div style="position:relative">
      <div class="map-tools">
        <button id="btn2d" class="on" onclick="setView('2d')">2D 地图</button>
        <button id="btn3d" onclick="setView('3d')">3D 地形</button>
        <button id="btnRoad" class="on" onclick="setBase('road')">地图</button>
        <button id="btnSat" onclick="setBase('sat')">卫星</button>
      </div>
      <div id="map"></div>
      <div id="map3d"></div>
      <div class="hud3d" id="hud3d"></div>
    </div>
    <div class="legend" id="legend"></div>
  </div>

  <div class="card">
    <h2>② 选日期 · 看天气</h2>
    <div class="row">
      <select id="dateSel"></select>
      <button class="btn-main" onclick="loadAI()">✨ 让 AI 给建议</button>
    </div>
    <div id="weatherBox" style="margin-top:14px"></div>
  </div>

  <div class="card">
    <h2>③ 可走路线（点卡片看地图）</h2>
    <div id="routesBox"></div>
  </div>

  <div class="card">
    <h2>④ AI 建议</h2>
    <div class="advice" id="adviceBox"></div>
    <div style="color:#9ca3af;font-size:13px" id="adviceHint">点上面「让 AI 给建议」，会结合天气推荐路线、安全提示和装备。</div>
  </div>

  <div class="card">
    <h2>⑤ 打卡点（点「地图」直达高德）</h2>
    <div id="poisBox"></div>
  </div>

  <div class="card">
    <h2>⑥ 社区讨论</h2>
    <div class="row" style="margin-bottom:10px">
      <button class="btn-main" onclick="togglePostForm()">+ 发个帖</button>
      <span style="color:#9ca3af;font-size:12px">说说你去过的路线、想问的问题</span>
    </div>
    <div id="postForm" style="display:none;border:1px solid #e5e7eb;border-radius:10px;padding:12px;margin-bottom:12px">
      <div class="row" style="margin-bottom:8px">
        <input id="pfAuthor" class="field" placeholder="昵称（可不填）" style="flex:1;min-width:120px">
        <select id="pfRoute" class="field" style="flex:1;min-width:140px"></select>
      </div>
      <input id="pfTitle" class="field" placeholder="标题（必填）" style="width:100%;margin-bottom:8px">
      <textarea id="pfContent" class="field" placeholder="内容：想问什么 / 走过哪条线 / 有什么建议" style="width:100%;height:70px;margin-bottom:8px"></textarea>
      <button class="btn-main" onclick="submitPost()">发布</button>
    </div>
    <div id="postsBox"></div>
  </div>

  <div class="foot">天气来自高德 · 路线连线为示意，以景区步道为准 · AI 建议由 DeepSeek 生成</div>
</div>

<script>
let CASTS = [];
let POIS = [];
let ROUTES = [];
let map, roadLayer, satLayer;
let routeLayers = {};
let poiLayer;

function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}

function initMap() {
  map = L.map("map", {zoomControl: true}).setView([27.49, 114.17], 12);
  roadLayer = L.tileLayer(
    "https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}",
    {subdomains: "1234", maxZoom: 18, attribution: "高德地图"});
  satLayer = L.tileLayer(
    "https://webst0{s}.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}",
    {subdomains: "1234", maxZoom: 18, attribution: "高德卫星"});
  roadLayer.addTo(map);
  poiLayer = L.layerGroup().addTo(map);
}

function setBase(kind) {
  if (kind === "road") { map.removeLayer(satLayer); roadLayer.addTo(map); }
  else { map.removeLayer(roadLayer); satLayer.addTo(map); }
  document.getElementById("btnRoad").classList.toggle("on", kind === "road");
  document.getElementById("btnSat").classList.toggle("on", kind === "sat");
}

/* ================= 3D 地形 ================= */
let TERRAIN = null;
let three = { ready: false, scene: null, camera: null, renderer: null, controls: null,
              routeObjs: {}, curves: {}, sprite: null, clock: null, active: null, walkT: 0 };

async function loadTerrain() {
  if (TERRAIN) return TERRAIN;
  try {
    const r = await fetch("/api/terrain");
    TERRAIN = await r.json();
  } catch (e) { TERRAIN = null; }
  return TERRAIN;
}

function setView(kind) {
  const mapEl = document.getElementById("map");
  const d3 = document.getElementById("map3d");
  const hud = document.getElementById("hud3d");
  if (kind === "2d") {
    mapEl.style.display = "block";
    d3.style.display = "none";
    hud.style.display = "none";
    if (map) setTimeout(function () { map.invalidateSize(); }, 60);
  } else {
    mapEl.style.display = "none";
    d3.style.display = "block";
    if (three.ready) {
      if (window._lastRoute) focus3D(window._lastRoute);
    } else {
      ensure3D();
    }
  }
  document.getElementById("btn2d").classList.toggle("on", kind === "2d");
  document.getElementById("btn3d").classList.toggle("on", kind === "3d");
}

async function ensure3D() {
  const d3 = document.getElementById("map3d");
  if (!TERRAIN) {
    d3.innerHTML = "<div style='color:#9fb3c8;padding:140px 0;text-align:center;font-size:14px'>正在加载地形数据...</div>";
    const t = await loadTerrain();
    if (!t || !t.elevations) {
      d3.innerHTML = "<div style='color:#fca5a5;padding:140px 0;text-align:center;font-size:14px'>地形数据加载失败</div>";
      return;
    }
  }
  build3D();
  if (window._lastRoute) focus3D(window._lastRoute);
  else overview3D();
  animate3D();
}

function overview3D() {
  if (!three.ready) return;
  const box = new THREE.Box3();
  Object.keys(three.curves).forEach(function (k) {
    three.curves[k].getPoints(20).forEach(function (p) { box.expandByPoint(p); });
  });
  if (box.isEmpty()) return;
  const center = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3());
  three.controls.target.copy(center);
  const dd = Math.max(size.x, size.z, 4);
  three.camera.position.set(center.x + dd * 0.35, center.y + dd * 0.8, center.z + dd * 1.05);
  three.controls.update();
}

function build3D() {
  const container = document.getElementById("map3d");
  container.innerHTML = "";
  const W = container.clientWidth || 820;
  const H = container.clientHeight || 420;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0b1b2b);

  const camera = new THREE.PerspectiveCamera(45, W / H, 0.1, 600);

  const renderer = new THREE.WebGLRenderer({antialias: true});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(W, H);
  container.appendChild(renderer.domElement);

  scene.add(new THREE.AmbientLight(0xffffff, 0.72));
  const dl = new THREE.DirectionalLight(0xffffff, 0.85);
  dl.position.set(-10, 20, 10);
  scene.add(dl);

  const t = TERRAIN;
  const b = t.bounds, nx = t.nx, nz = t.nz, elev = t.elevations;
  const midLat = (b.north + b.south) / 2;
  const kmLat = 111.32;
  const kmLng = 111.32 * Math.cos(midLat * Math.PI / 180);
  const widthKm = (b.east - b.west) * kmLng;
  const depthKm = (b.north - b.south) * kmLat;

  let minE = 9999, maxE = -9999;
  for (let k = 0; k < elev.length; k++) {
    const v = elev[k] || 0;
    if (v < minE) minE = v;
    if (v > maxE) maxE = v;
  }
  const vScale = 1.5;

  const pos = new Float32Array(nx * nz * 3);
  const col = new Float32Array(nx * nz * 3);
  const cLow = new THREE.Color(0x2c5f3e);
  const cMid = new THREE.Color(0x6f8f4f);
  const cHigh = new THREE.Color(0xa89a7c);

  for (let j = 0; j < nz; j++) {
    for (let i = 0; i < nx; i++) {
      const idx = j * nx + i;
      const lng = b.west + (b.east - b.west) * i / (nx - 1);
      const lat = b.north - (b.north - b.south) * j / (nz - 1);
      const e = elev[idx] || 0;
      const x = (lng - b.west) * kmLng - widthKm / 2;
      const z = (b.north - lat) * kmLat - depthKm / 2;
      const y = (e / 1000) * vScale;
      pos[idx * 3] = x;
      pos[idx * 3 + 1] = y;
      pos[idx * 3 + 2] = z;
      const tt = (e - minE) / ((maxE - minE) || 1);
      const c = tt < 0.55 ? cLow.clone().lerp(cMid, tt / 0.55) : cMid.clone().lerp(cHigh, (tt - 0.55) / 0.45);
      col[idx * 3] = c.r;
      col[idx * 3 + 1] = c.g;
      col[idx * 3 + 2] = c.b;
    }
  }

  const indices = [];
  for (let j = 0; j < nz - 1; j++) {
    for (let i = 0; i < nx - 1; i++) {
      const a = j * nx + i;
      const b2 = a + 1;
      const c2 = a + nx;
      const d2 = c2 + 1;
      indices.push(a, c2, b2, b2, c2, d2);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
  geo.setIndex(indices);
  geo.computeVertexNormals();

  const mesh = new THREE.Mesh(geo, new THREE.MeshLambertMaterial({vertexColors: true, side: THREE.DoubleSide}));
  scene.add(mesh);

  // 四周侧壁（把地形做成一块“沙盘”，看不到底面）
  const skirtPos = [];
  const yBottom = (minE / 1000) * vScale - 0.6;
  function addSkirt(a, b) {
    const ax = pos[a * 3], ay = pos[a * 3 + 1], az = pos[a * 3 + 2];
    const bx = pos[b * 3], by = pos[b * 3 + 1], bz = pos[b * 3 + 2];
    skirtPos.push(ax, ay, az, ax, yBottom, az, bx, by, bz,
                  bx, by, bz, ax, yBottom, az, bx, yBottom, bz);
  }
  for (let i = 0; i < nx - 1; i++) { addSkirt(i, i + 1); addSkirt((nz - 1) * nx + i, (nz - 1) * nx + i + 1); }
  for (let j = 0; j < nz - 1; j++) { addSkirt(j * nx, (j + 1) * nx); addSkirt(j * nx + nx - 1, (j + 1) * nx + nx - 1); }
  const skirtGeo = new THREE.BufferGeometry();
  skirtGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(skirtPos), 3));
  skirtGeo.computeVertexNormals();
  const skirt = new THREE.Mesh(skirtGeo,
    new THREE.MeshLambertMaterial({color: 0x1b2a22, side: THREE.DoubleSide}));
  scene.add(skirt);

  // 树木（多层针叶树，InstancedMesh，性能友好）
  (function addTrees() {
    const parts = [];
    const trunk = new THREE.CylinderGeometry(0.008, 0.014, 0.08, 5);
    trunk.translate(0, 0.04, 0);
    parts.push({g: trunk, color: new THREE.Color(0x5a4636)});
    const layers = [
      {r: 0.062, h: 0.13, y: 0.14, c: 0x2e7a44},
      {r: 0.048, h: 0.12, y: 0.22, c: 0x3a8a50},
      {r: 0.034, h: 0.11, y: 0.30, c: 0x47985c}
    ];
    layers.forEach(function (L) {
      const cg = new THREE.ConeGeometry(L.r, L.h, 7);
      cg.translate(0, L.y, 0);
      parts.push({g: cg, color: new THREE.Color(L.c)});
    });
    const pos = [], norm = [], col = [];
    parts.forEach(function (pt) {
      const g = pt.g;
      if (!g.attributes.normal) g.computeVertexNormals();
      const p = g.attributes.position, n = g.attributes.normal, idx = g.index, c = pt.color;
      function push(vi) {
        pos.push(p.getX(vi), p.getY(vi), p.getZ(vi));
        norm.push(n.getX(vi), n.getY(vi), n.getZ(vi));
        col.push(c.r, c.g, c.b);
      }
      if (idx) { for (let i = 0; i < idx.count; i++) push(idx.getX(i)); }
      else { for (let i = 0; i < p.count; i++) push(i); }
    });
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    geo.setAttribute("normal", new THREE.Float32BufferAttribute(norm, 3));
    geo.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
    const mat = new THREE.MeshLambertMaterial({vertexColors: true});
    const count = 800;
    const inst = new THREE.InstancedMesh(geo, mat, count);
    const dummy = new THREE.Object3D();
    const colC = new THREE.Color();
    let placed = 0, tries = 0;
    while (placed < count && tries < count * 20) {
      tries++;
      const lng = b.west + Math.random() * (b.east - b.west);
      const lat = b.south + Math.random() * (b.north - b.south);
      const e = heightAt(lng, lat);
      if (e < 450 || e > 1600) continue;
      const p = toWorld(lng, lat, 0.0);
      const sc = 0.7 + Math.random() * 1.1;
      dummy.position.copy(p);
      dummy.scale.set(sc, sc, sc);
      dummy.rotation.y = Math.random() * Math.PI * 2;
      dummy.updateMatrix();
      inst.setMatrixAt(placed, dummy.matrix);
      inst.setColorAt(placed, colC.setHSL(0.31 + Math.random() * 0.07, 0.35 + Math.random() * 0.2, 0.42 + Math.random() * 0.16));
      placed++;
    }
    inst.count = placed;
    inst.instanceMatrix.needsUpdate = true;
    if (inst.instanceColor) inst.instanceColor.needsUpdate = true;
    scene.add(inst);
  })();

  function elevAt(i, j) {
    i = Math.min(nx - 1, Math.max(0, i));
    j = Math.min(nz - 1, Math.max(0, j));
    return elev[j * nx + i] || 0;
  }
  function heightAt(lng, lat) {
    const fx = (lng - b.west) / (b.east - b.west) * (nx - 1);
    const fz = (b.north - lat) / (b.north - b.south) * (nz - 1);
    const i = Math.min(nx - 2, Math.max(0, Math.floor(fx)));
    const j = Math.min(nz - 2, Math.max(0, Math.floor(fz)));
    const tx = fx - i, tz = fz - j;
    const e00 = elevAt(i, j), e10 = elevAt(i + 1, j), e01 = elevAt(i, j + 1), e11 = elevAt(i + 1, j + 1);
    return (e00 * (1 - tx) + e10 * tx) * (1 - tz) + (e01 * (1 - tx) + e11 * tx) * tz;
  }
  function toWorld(lng, lat, lift) {
    const x = (lng - b.west) * kmLng - widthKm / 2;
    const z = (b.north - lat) * kmLat - depthKm / 2;
    const y = (heightAt(lng, lat) / 1000) * vScale + (lift || 0);
    return new THREE.Vector3(x, y, z);
  }

  ROUTES.forEach(function (r) {
    // 沿路线每段细分取点，每点都贴合地形高度 + 抬高，避免穿模
    const linePts = [];
    const wps = r.waypoints;
    for (let s = 0; s < wps.length - 1; s++) {
      const a = wps[s], c = wps[s + 1];
      const steps = 12;
      for (let k = 0; k < steps; k++) {
        const t = k / steps;
        linePts.push(toWorld(a.lng + (c.lng - a.lng) * t, a.lat + (c.lat - a.lat) * t, 0.14));
      }
    }
    const lastW = wps[wps.length - 1];
    linePts.push(toWorld(lastW.lng, lastW.lat, 0.14));

    const curve = new THREE.CatmullRomCurve3(linePts, false, "centripetal");
    three.curves[r.id] = curve;
    const tube = new THREE.Mesh(
      new THREE.TubeGeometry(curve, 200, 0.05, 6, false),
      new THREE.MeshBasicMaterial({color: r.color, transparent: true, opacity: 0.9})
    );
    scene.add(tube);
    const markers = [];
    wps.forEach(function (w) {
      const p = toWorld(w.lng, w.lat, 0.22);
      const s = new THREE.Mesh(new THREE.SphereGeometry(0.09, 10, 10),
        new THREE.MeshBasicMaterial({color: 0xffffff}));
      s.position.copy(p);
      scene.add(s);
      markers.push(s);
    });
    three.routeObjs[r.id] = {tube: tube, markers: markers};
  });

  // 小人（emoji 贴图）
  const cv = document.createElement("canvas");
  cv.width = 128; cv.height = 128;
  const ctx = cv.getContext("2d");
  ctx.font = "96px serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText("🚶", 64, 70);
  const tex = new THREE.CanvasTexture(cv);
  const spr = new THREE.Sprite(new THREE.SpriteMaterial({map: tex, transparent: true}));
  spr.scale.set(0.9, 0.9, 1);
  spr.visible = false;
  scene.add(spr);
  three.sprite = spr;

  const controls = new THREE.OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.maxPolarAngle = Math.PI * 0.48;
  controls.target.set(0, 1.0, 0);
  camera.position.set(widthKm * 0.35, 12, depthKm * 0.85);

  three.scene = scene;
  three.camera = camera;
  three.renderer = renderer;
  three.controls = controls;
  three.clock = new THREE.Clock();
  three.ready = true;
}

function animate3D() {
  if (!three.ready) return;
  requestAnimationFrame(animate3D);
  const dt = three.clock.getDelta();
  const d3 = document.getElementById("map3d");
  if (d3.style.display === "none") return;

  if (three.active && three.curves[three.active] && three.sprite) {
    three.walkT = (three.walkT + dt / 24) % 1;
    const p = three.curves[three.active].getPointAt(three.walkT);
    three.sprite.position.set(p.x, p.y + 0.45, p.z);
    three.sprite.visible = true;
    updateHud(three.active, three.walkT);
  }
  three.controls.update();
  three.renderer.render(three.scene, three.camera);
}

function updateHud(id, t) {
  const r = ROUTES.find(function (x) { return x.id === id; });
  if (!r) return;
  const n = r.waypoints.length;
  const idx = Math.min(n - 1, Math.floor(t * n));
  const w = r.waypoints[idx];
  const hud = document.getElementById("hud3d");
  hud.textContent = "🚶 " + r.name + " · 第 " + (idx + 1) + " 站 " + w.name + "（" + Math.round(t * 100) + "%）";
}

function focus3D(id) {
  if (!three.ready) return;
  three.active = id;
  three.walkT = 0;
  Object.keys(three.routeObjs).forEach(function (k) {
    const o = three.routeObjs[k];
    const on = k === id;
    o.tube.material.opacity = on ? 1 : 0.2;
    o.markers.forEach(function (m) { m.visible = on; });
  });
  const curve = three.curves[id];
  if (!curve) return;
  const pts = curve.getPoints(30);
  const box = new THREE.Box3();
  pts.forEach(function (p) { box.expandByPoint(p); });
  const center = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3());
  three.controls.target.copy(center);
  const dd = Math.max(size.x, size.z, 3);
  three.camera.position.set(center.x + dd * 0.75, center.y + dd * 0.9, center.z + dd * 1.0);
  three.controls.update();
  document.getElementById("hud3d").style.display = "block";
  updateHud(id, 0);
}

function renderMapData() {
  // 路线
  ROUTES.forEach(r => {
    const pts = r.waypoints.map(w => [w.lat, w.lng]);
    const line = L.polyline(pts, {color: r.color, weight: 4, opacity: 0.85});
    line.bindTooltip(r.name, {sticky: true});
    const markers = r.waypoints.map((w, i) => L.marker([w.lat, w.lng], {
      icon: L.divIcon({
        className: "",
        html: '<div style="width:22px;height:22px;border-radius:50%;background:' + r.color +
              ';color:#fff;font-size:11px;display:flex;align-items:center;justify-content:center;border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,.4)">' + (i + 1) + '</div>',
        iconSize: [22, 22]
      })
    }).bindPopup('<b>' + esc(w.name) + '</b><br>' + esc(r.name) + ' · 第 ' + (i + 1) + ' 站'));
    routeLayers[r.id] = {line: line, markers: markers, route: r};
    line.addTo(map);
    markers.forEach(m => m.addTo(map));
  });

  // 打卡点（带打卡照）
  POIS.forEach(p => {
    const photos = (p.photos || []).slice(0, 3).map(u =>
      '<img src="' + u + '" loading="lazy" style="width:96px;height:72px;object-fit:cover;border-radius:6px;margin:3px 3px 0 0">'
    ).join("");
    const photoHtml = photos
      ? '<div style="margin-top:6px">' + photos + '</div>'
      : '<div style="color:#9ca3af;font-size:12px;margin-top:4px">暂无打卡照</div>';
    const m = L.circleMarker([p.lat, p.lng], {
      radius: 5, color: "#0f4c81", weight: 1, fillColor: "#7fb3ff", fillOpacity: 0.9
    }).bindPopup('<b>' + esc(p.name) + '</b><br>' + esc(p.note || "") + photoHtml +
      '<br><a target="_blank" href="https://uri.amap.com/marker?position=' + p.lng + ',' + p.lat +
      '&name=' + encodeURIComponent(p.name) + '">在高德打开</a>');
    m.addTo(poiLayer);
  });
}

function focusRoute(id) {
  Object.values(routeLayers).forEach(o => {
    o.line.setStyle({weight: 3, opacity: 0.35});
    o.markers.forEach(m => m.setOpacity(0.45));
  });
  const sel = routeLayers[id];
  if (sel) {
    sel.line.setStyle({weight: 6, opacity: 1});
    sel.markers.forEach(m => m.setOpacity(1));
    map.fitBounds(sel.line.getBounds(), {padding: [40, 40]});
  }
  document.querySelectorAll(".route").forEach(el =>
    el.classList.toggle("active", el.dataset.id === id));
  window._lastRoute = id;
  if (document.getElementById("map3d") && document.getElementById("map3d").style.display === "block") {
    focus3D(id);
  }
  openWalk(id);
}

function renderLegend() {
  document.getElementById("legend").innerHTML = ROUTES.map(r =>
    '<span><b style="background:' + r.color + '"></b>' + esc(r.name) + '</span>').join("");
}

function renderRoutes(routes) {
  document.getElementById("routesBox").innerHTML = routes.map(r =>
    '<div class="route" data-id="' + r.id + '" onclick="focusRoute(\\'' + r.id + '\\')">' +
      '<h3><span class="dot" style="background:' + r.color + '"></span>' + esc(r.name) + '</h3>' +
      '<div class="tags">' + r.tags.map(t => '<span>' + esc(t) + '</span>').join('') + '</div>' +
      '<div class="meta">' + r.via.map(esc).join(' → ') + '</div>' +
      '<div class="meta">约 ' + r.distance_km + 'km ｜ 爬升 ' + r.ascent_m + 'm ｜ 难度 ' + esc(r.difficulty) + ' ｜ ' + esc(r.duration) + '</div>' +
      '<div class="meta">打卡点：' + r.checkins.map(esc).join('、') + '</div>' +
      '<div class="meta">💡 ' + esc(r.tip) + '</div>' +
      '<div class="meta"><span class="mini" onclick="event.stopPropagation();focusRoute(\\'' + r.id + '\\')">▶ 打开 3D 行走向导</span></div>' +
    '</div>').join('');
}

let walkWin = null;
function openWalk(id) {
  const url = "/walk?route=" + encodeURIComponent(id);
  if (walkWin && !walkWin.closed) {
    walkWin.location.href = url;
    walkWin.focus();
  } else {
    walkWin = window.open(url, "walk3d", "width=900,height=640");
    if (!walkWin) alert("浏览器阻止了弹出窗口，请允许弹窗后重试");
  }
}

function renderPois(pois) {
  document.getElementById("poisBox").innerHTML = pois.map(p =>
    '<div class="poi" onclick="map.panTo([' + p.lat + ',' + p.lng + '])" style="cursor:pointer">' +
    '<span><strong>' + esc(p.name) + '</strong>　' + esc(p.note || '') + '</span>' +
    '<a target="_blank" href="https://uri.amap.com/marker?position=' + p.lng + ',' + p.lat +
    '&name=' + encodeURIComponent(p.name) + '">地图</a></div>').join('');
}

function judge(c) {
  const w = (c.dayweather || "") + (c.nightweather || "");
  const rain = /雨|雪|雷/.test(w);
  const temp = parseInt(c.nighttemp || "99");
  if (rain) return { cls: "bad", text: "⛔ 有雨雪，不建议主峰穿越，谨慎出行" };
  if (temp <= 0) return { cls: "warn", text: "⚠️ 低温，山顶注意保暖" };
  return { cls: "ok", text: "✅ 适合登山" };
}

function renderWeather() {
  const d = document.getElementById("dateSel").value;
  const c = CASTS.find(x => x.date === d);
  const box = document.getElementById("weatherBox");
  if (!c) { box.innerHTML = '<span class="bad">没拿到该日天气</span>'; return; }
  const j = judge(c);
  box.innerHTML =
    '<div class="weather-big">' + esc(c.dayweather) + ' / ' + esc(c.nightweather) + '</div>' +
    '<div class="weather-meta">' + esc(c.date) + ' ｜ ' + esc(c.daytemp) + '~' + esc(c.nighttemp) + '℃ ｜ ' +
    esc(c.daywind) + '风 ' + esc(c.daypower) + '级</div>' +
    '<div class="' + j.cls + '" style="margin-top:8px">' + j.text + '</div>';
}

async function loadData() {
  initMap();
  const res = await fetch("/api/data");
  const d = await res.json();
  if (d.error) { alert(d.error); return; }
  CASTS = d.casts || [];
  POIS = d.pois || [];
  ROUTES = d.routes || [];

  const sel = document.getElementById("dateSel");
  sel.innerHTML = CASTS.map(c => '<option value="' + c.date + '">' + c.date + '（' + c.dayweather + ' ' + c.daytemp + '℃）</option>').join('');
  sel.onchange = renderWeather;
  renderWeather();
  renderLegend();
  renderRoutes(ROUTES);
  renderMapData();
  renderPois(POIS);

  ROUTES.forEach(r => { ROUTE_NAME[r.id] = r.name; });
  fillRouteSelect();
  loadPosts();

  const all = L.featureGroup(Object.values(routeLayers).map(o => o.line));
  map.fitBounds(all.getBounds(), {padding: [40, 40]});
}

function mdToHtml(md) {
  return esc(md)
    .replace(/^### (.*)$/gm, "<h4>$1</h4>")
    .replace(/^## (.*)$/gm, "<h3>$1</h3>")
    .replace(/^# (.*)$/gm, "<h3>$1</h3>")
    .replace(/\\*\\*(.+?)\\*\\*/g, "<strong>$1</strong>")
    .replace(/^- (.*)$/gm, "• $1")
    .replace(/\\n/g, "<br>");
}

async function loadAI() {
  const box = document.getElementById("adviceBox");
  const hint = document.getElementById("adviceHint");
  const date = document.getElementById("dateSel").value;
  hint.style.display = "none";
  box.style.display = "block";
  box.textContent = "AI 正在生成建议...";
  const res = await fetch("/api/advice", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({date: date})
  });
  const d = await res.json();
  if (d.error) { box.textContent = "⚠ " + d.error; return; }
  box.innerHTML = mdToHtml(d.advice);
}

/* ================= 社区 ================= */
let ROUTE_NAME = {};

function togglePostForm() {
  const f = document.getElementById("postForm");
  f.style.display = f.style.display === "none" ? "block" : "none";
}

function fillRouteSelect() {
  const sel = document.getElementById("pfRoute");
  sel.innerHTML = '<option value="">（不指定路线）</option>' +
    ROUTES.map(r => '<option value="' + r.id + '">' + esc(r.name) + '</option>').join("");
}

async function loadPosts() {
  const res = await fetch("/api/posts");
  const list = await res.json();
  const box = document.getElementById("postsBox");
  if (!list.length) {
    box.innerHTML = '<div style="color:#9ca3af;font-size:13px">还没有帖子，发第一个吧</div>';
    return;
  }
  box.innerHTML = list.map(p => {
    const rname = p.route_id && ROUTE_NAME[p.route_id] ? ROUTE_NAME[p.route_id] : "";
    return '<div class="post" id="post-' + p.id + '">' +
      '<div class="post-head"><span class="post-title">' + esc(p.title) +
        (rname ? '<span class="badge">' + esc(rname) + '</span>' : '') + '</span>' +
      '<span class="post-meta">' + esc(p.author) + ' · ' + esc(p.created_at) + '</span></div>' +
      '<div class="post-content">' + esc(p.content || "") + '</div>' +
      '<div class="post-actions">' +
        '<a onclick="likePost(' + p.id + ')">👍 ' + p.likes + '</a>' +
        '<a onclick="toggleReplies(' + p.id + ')">💬 ' + p.reply_count + ' 条回复</a>' +
      '</div>' +
      '<div class="replies" id="replies-' + p.id + '" style="display:none"></div>' +
    '</div>';
  }).join("");
}

async function toggleReplies(id) {
  const box = document.getElementById("replies-" + id);
  if (box.style.display === "block") { box.style.display = "none"; return; }
  const res = await fetch("/api/posts/" + id);
  const p = await res.json();
  box.style.display = "block";
  if (p.error) { box.innerHTML = '<span class="bad">' + esc(p.error) + '</span>'; return; }
  const rs = p.replies || [];
  box.innerHTML =
    (rs.length
      ? rs.map(r => '<div class="reply"><b>' + esc(r.author) + '</b>：' + esc(r.content) +
          ' <span class="post-meta">' + esc(r.created_at) + '</span></div>').join("")
      : '<div class="post-meta">还没有回复</div>') +
    '<div class="reply-form">' +
      '<input class="field" id="ra-' + id + '" placeholder="昵称（可不填）" style="max-width:120px">' +
      '<input class="field" id="rc-' + id + '" placeholder="写回复...">' +
      '<button class="btn-main" onclick="submitReply(' + id + ')">回复</button>' +
    '</div>';
}

async function submitReply(id) {
  const author = document.getElementById("ra-" + id).value;
  const content = document.getElementById("rc-" + id).value;
  if (!content.trim()) { alert("回复不能为空"); return; }
  await fetch("/api/posts/" + id + "/replies", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({author: author, content: content})
  });
  await loadPosts();
  await toggleReplies(id);
}

async function likePost(id) {
  await fetch("/api/posts/" + id + "/like", { method: "POST" });
  await loadPosts();
}

async function submitPost() {
  const author = document.getElementById("pfAuthor").value;
  const title = document.getElementById("pfTitle").value;
  const content = document.getElementById("pfContent").value;
  const route_id = document.getElementById("pfRoute").value;
  if (!title.trim()) { alert("标题不能为空"); return; }
  const res = await fetch("/api/posts", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({author: author, title: title, content: content, route_id: route_id})
  });
  const d = await res.json();
  if (d.error) { alert(d.error); return; }
  document.getElementById("pfTitle").value = "";
  document.getElementById("pfContent").value = "";
  document.getElementById("postForm").style.display = "none";
  await loadPosts();
}

loadData();
</script>
</body>
</html>
"""


# ============================================================
# 3D 行走向导页（独立窗口）
# ============================================================
WALK_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>武功山 · 3D 行走向导</title>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/OrbitControls.js"></script>
<style>
  html, body { margin: 0; height: 100%; overflow: hidden; background: #0b1b2b; }
  body { font-family: -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif; }
  canvas { display: block; }
  #hud {
    position: fixed; left: 14px; top: 14px; z-index: 10; color: #e6f0fa;
    background: rgba(11,27,43,.75); padding: 10px 14px; border-radius: 10px;
    font-size: 13px; line-height: 1.6; max-width: 60%;
  }
  #bar { position: fixed; left: 14px; bottom: 14px; z-index: 10; display: flex; gap: 8px; flex-wrap: wrap; }
  #bar button {
    padding: 7px 12px; border-radius: 8px; border: 1px solid #2c3e50;
    background: rgba(20,40,60,.85); color: #cfe3f7; font-size: 13px; cursor: pointer;
    font-family: inherit;
  }
  #bar button.on { background: #3b82f6; border-color: #3b82f6; color: #fff; }
  #panel {
    position: fixed; right: 14px; top: 14px; z-index: 10; width: 232px;
    background: rgba(11,27,43,.9); color: #dbeafe; border-radius: 10px;
    padding: 12px 14px; font-size: 13px; display: none;
  }
  #panel h3 { margin: 0 0 8px; font-size: 14px; }
  #panel label { display: flex; justify-content: space-between; align-items: center; margin: 7px 0; }
  #panel input[type=color] { width: 46px; height: 24px; border: none; background: none; padding: 0; }
  #panel button {
    width: 100%; margin-top: 8px; padding: 8px; border-radius: 8px; border: none;
    background: #3b82f6; color: #fff; font-size: 13px; cursor: pointer;
  }
  #tip { position: fixed; right: 14px; bottom: 14px; z-index: 10; color: #6b8aa8; font-size: 12px; }
</style>
</head>
<body>
<div id="hud">加载中...</div>
<div id="bar">
  <button id="btnPlay" onclick="togglePlay()">⏸ 暂停</button>
  <button id="btnSpeed" onclick="cycleSpeed()">速度 ×1</button>
  <button id="btnFollow" class="on" onclick="toggleFollow()">🎥 跟随</button>
  <button onclick="resetView()">🔄 视角</button>
  <button onclick="togglePanel()">👕 小人装扮</button>
</div>
<div id="panel">
  <h3>🚶 小人装扮</h3>
  <label>上衣颜色 <input type="color" id="cShirt"></label>
  <label>裤子颜色 <input type="color" id="cPants"></label>
  <label>帽子颜色 <input type="color" id="cHat"></label>
  <label>肤色 <input type="color" id="cSkin"></label>
  <label>戴帽子 <input type="checkbox" id="cHatOn"></label>
  <label>背背包 <input type="checkbox" id="cPackOn"></label>
  <label>背包颜色 <input type="color" id="cPack"></label>
  <button onclick="applyPrefs()">应用（记住）</button>
</div>
<div id="tip">拖动旋转 · 滚轮缩放 · 右键平移</div>

<script>
const RID = new URLSearchParams(location.search).get("route") || "classic";
let TERRAIN = null, ROUTES = [], POIS = [], CUR_ROUTE = null;
let scene, camera, renderer, controls, clock;
let walker, curve, walkT = 0, phase = 0, playing = true, speed = 1, follow = true;

const T = { b: null, nx: 0, nz: 0, elev: null, kmLat: 111.32, kmLng: 0, widthKm: 0, depthKm: 0, vScale: 1.5, minE: 0, maxE: 0, heightAt: null, toWorld: null };

const DEFAULT_DEF = { shirt: "#ffffff", pants: "#ffffff", hat: "#ffffff", hatOn: false, packOn: false, pack: "#8b5e34", skin: "#ffffff" };
let walkerDef = Object.assign({}, DEFAULT_DEF);

function loadPrefs() {
  try {
    const raw = localStorage.getItem("walker_prefs_v2");
    if (raw) walkerDef = Object.assign({}, DEFAULT_DEF, JSON.parse(raw));
  } catch (e) {}
}
function savePrefs() {
  try { localStorage.setItem("walker_prefs_v2", JSON.stringify(walkerDef)); } catch (e) {}
}

function setupT(terrain) {
  const b = terrain.bounds;
  T.b = b; T.nx = terrain.nx; T.nz = terrain.nz; T.elev = terrain.elevations;
  const midLat = (b.north + b.south) / 2;
  T.kmLng = 111.32 * Math.cos(midLat * Math.PI / 180);
  T.widthKm = (b.east - b.west) * T.kmLng;
  T.depthKm = (b.north - b.south) * T.kmLat;
  let mn = 9999, mx = -9999;
  for (let i = 0; i < T.elev.length; i++) {
    const v = T.elev[i] || 0;
    if (v < mn) mn = v;
    if (v > mx) mx = v;
  }
  T.minE = mn; T.maxE = mx;
  T.heightAt = function (lng, lat) {
    const fx = (lng - b.west) / (b.east - b.west) * (T.nx - 1);
    const fz = (b.north - lat) / (b.north - b.south) * (T.nz - 1);
    const i = Math.min(T.nx - 2, Math.max(0, Math.floor(fx)));
    const j = Math.min(T.nz - 2, Math.max(0, Math.floor(fz)));
    const tx = fx - i, tz = fz - j;
    function eAt(ii, jj) { return T.elev[jj * T.nx + ii] || 0; }
    const e00 = eAt(i, j), e10 = eAt(i + 1, j), e01 = eAt(i, j + 1), e11 = eAt(i + 1, j + 1);
    return (e00 * (1 - tx) + e10 * tx) * (1 - tz) + (e01 * (1 - tx) + e11 * tx) * tz;
  };
  T.toWorld = function (lng, lat, lift) {
    const x = (lng - b.west) * T.kmLng - T.widthKm / 2;
    const z = (b.north - lat) * T.kmLat - T.depthKm / 2;
    const y = (T.heightAt(lng, lat) / 1000) * T.vScale + (lift || 0);
    return new THREE.Vector3(x, y, z);
  };
}

function addTerrain() {
  const b = T.b, nx = T.nx, nz = T.nz, elev = T.elev;
  const pos = new Float32Array(nx * nz * 3);
  const col = new Float32Array(nx * nz * 3);
  const cLow = new THREE.Color(0x2c5f3e);
  const cMid = new THREE.Color(0x6f8f4f);
  const cHigh = new THREE.Color(0xa89a7c);
  const midLat = (b.north + b.south) / 2;

  for (let j = 0; j < nz; j++) {
    for (let i = 0; i < nx; i++) {
      const idx = j * nx + i;
      const lng = b.west + (b.east - b.west) * i / (nx - 1);
      const lat = b.north - (b.north - b.south) * j / (nz - 1);
      const e = elev[idx] || 0;
      const x = (lng - b.west) * T.kmLng - T.widthKm / 2;
      const z = (b.north - lat) * T.kmLat - T.depthKm / 2;
      const y = (e / 1000) * T.vScale;
      pos[idx * 3] = x; pos[idx * 3 + 1] = y; pos[idx * 3 + 2] = z;
      const tt = (e - T.minE) / ((T.maxE - T.minE) || 1);
      const c = tt < 0.55 ? cLow.clone().lerp(cMid, tt / 0.55) : cMid.clone().lerp(cHigh, (tt - 0.55) / 0.45);
      col[idx * 3] = c.r; col[idx * 3 + 1] = c.g; col[idx * 3 + 2] = c.b;
    }
  }

  const indices = [];
  for (let j = 0; j < nz - 1; j++) {
    for (let i = 0; i < nx - 1; i++) {
      const a = j * nx + i, b2 = a + 1, c2 = a + nx, d2 = c2 + 1;
      indices.push(a, c2, b2, b2, c2, d2);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  scene.add(new THREE.Mesh(geo, new THREE.MeshLambertMaterial({vertexColors: true, side: THREE.DoubleSide})));

  // 侧壁
  const skirtPos = [];
  const yBottom = (T.minE / 1000) * T.vScale - 0.6;
  function addSkirt(a, b2) {
    const ax = pos[a * 3], ay = pos[a * 3 + 1], az = pos[a * 3 + 2];
    const bx = pos[b2 * 3], by = pos[b2 * 3 + 1], bz = pos[b2 * 3 + 2];
    skirtPos.push(ax, ay, az, ax, yBottom, az, bx, by, bz,
                  bx, by, bz, ax, yBottom, az, bx, yBottom, bz);
  }
  for (let i = 0; i < nx - 1; i++) { addSkirt(i, i + 1); addSkirt((nz - 1) * nx + i, (nz - 1) * nx + i + 1); }
  for (let j = 0; j < nz - 1; j++) { addSkirt(j * nx, (j + 1) * nx); addSkirt(j * nx + nx - 1, (j + 1) * nx + nx - 1); }
  const sg = new THREE.BufferGeometry();
  sg.setAttribute("position", new THREE.BufferAttribute(new Float32Array(skirtPos), 3));
  sg.computeVertexNormals();
  scene.add(new THREE.Mesh(sg, new THREE.MeshLambertMaterial({color: 0x1b2a22, side: THREE.DoubleSide})));
}

function mergeTreeParts(parts) {
  const pos = [], norm = [], col = [];
  parts.forEach(function (pt) {
    const g = pt.g;
    if (!g.attributes.normal) g.computeVertexNormals();
    const p = g.attributes.position, n = g.attributes.normal, idx = g.index, c = pt.color;
    function push(vi) {
      pos.push(p.getX(vi), p.getY(vi), p.getZ(vi));
      norm.push(n.getX(vi), n.getY(vi), n.getZ(vi));
      col.push(c.r, c.g, c.b);
    }
    if (idx) {
      for (let i = 0; i < idx.count; i++) push(idx.getX(i));
    } else {
      for (let i = 0; i < p.count; i++) push(i);
    }
  });
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute("normal", new THREE.Float32BufferAttribute(norm, 3));
  geo.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
  return geo;
}

function makeTreeGeo() {
  const parts = [];
  const trunk = new THREE.CylinderGeometry(0.008, 0.014, 0.08, 5);
  trunk.translate(0, 0.04, 0);
  parts.push({g: trunk, color: new THREE.Color(0x5a4636)});
  const layers = [
    {r: 0.062, h: 0.13, y: 0.14, c: 0x2e7a44},
    {r: 0.048, h: 0.12, y: 0.22, c: 0x3a8a50},
    {r: 0.034, h: 0.11, y: 0.30, c: 0x47985c}
  ];
  layers.forEach(function (L) {
    const cg = new THREE.ConeGeometry(L.r, L.h, 7);
    cg.translate(0, L.y, 0);
    parts.push({g: cg, color: new THREE.Color(L.c)});
  });
  return mergeTreeParts(parts);
}

function addTrees(count) {
  const geo = makeTreeGeo();
  const mat = new THREE.MeshLambertMaterial({vertexColors: true});
  const inst = new THREE.InstancedMesh(geo, mat, count);
  const dummy = new THREE.Object3D();
  const col = new THREE.Color();
  let placed = 0, tries = 0;
  while (placed < count && tries < count * 20) {
    tries++;
    const lng = T.b.west + Math.random() * (T.b.east - T.b.west);
    const lat = T.b.south + Math.random() * (T.b.north - T.b.south);
    const e = T.heightAt(lng, lat);
    if (e < 450 || e > 1600) continue;
    const p = T.toWorld(lng, lat, 0.0);
    const s = 0.7 + Math.random() * 1.1;
    dummy.position.copy(p);
    dummy.scale.set(s, s, s);
    dummy.rotation.y = Math.random() * Math.PI * 2;
    dummy.updateMatrix();
    inst.setMatrixAt(placed, dummy.matrix);
    inst.setColorAt(placed, col.setHSL(0.31 + Math.random() * 0.07, 0.35 + Math.random() * 0.2, 0.42 + Math.random() * 0.16));
    placed++;
  }
  inst.count = placed;
  inst.instanceMatrix.needsUpdate = true;
  if (inst.instanceColor) inst.instanceColor.needsUpdate = true;
  scene.add(inst);
}

function addRoute(route) {
  CUR_ROUTE = route;
  const wps = route.waypoints;
  const pts = [];
  for (let s = 0; s < wps.length - 1; s++) {
    const a = wps[s], c = wps[s + 1];
    for (let k = 0; k < 12; k++) {
      const t = k / 12;
      pts.push(T.toWorld(a.lng + (c.lng - a.lng) * t, a.lat + (c.lat - a.lat) * t, 0.14));
    }
  }
  const lw = wps[wps.length - 1];
  pts.push(T.toWorld(lw.lng, lw.lat, 0.14));

  curve = new THREE.CatmullRomCurve3(pts, false, "centripetal");
  const tube = new THREE.Mesh(
    new THREE.TubeGeometry(curve, 240, 0.05, 6, false),
    new THREE.MeshBasicMaterial({color: route.color, transparent: true, opacity: 0.95})
  );
  scene.add(tube);

  wps.forEach(function (w) {
    const p = T.toWorld(w.lng, w.lat, 0.26);
    const s = new THREE.Mesh(new THREE.SphereGeometry(0.08, 10, 10),
      new THREE.MeshBasicMaterial({color: 0xffffff}));
    s.position.copy(p);
    scene.add(s);
    addLabel(w.name, p);
  });
}

function addLabel(text, pos) {
  const cv = document.createElement("canvas");
  cv.width = 256; cv.height = 64;
  const ctx = cv.getContext("2d");
  ctx.fillStyle = "rgba(11,27,43,.72)";
  ctx.fillRect(0, 0, 256, 64);
  ctx.font = "30px sans-serif";
  ctx.fillStyle = "#e6f0fa";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, 128, 32);
  const tex = new THREE.CanvasTexture(cv);
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({map: tex, transparent: true, depthTest: false}));
  sp.scale.set(1.5, 0.375, 1);
  sp.position.set(pos.x, pos.y + 0.35, pos.z);
  scene.add(sp);
}

function buildWalker(def) {
  const g = new THREE.Group();
  const skinMat = new THREE.MeshLambertMaterial({color: def.skin});
  const shirtMat = new THREE.MeshLambertMaterial({color: def.shirt});
  const pantsMat = new THREE.MeshLambertMaterial({color: def.pants});
  const hatMat = new THREE.MeshLambertMaterial({color: def.hat});
  const packMat = new THREE.MeshLambertMaterial({color: def.pack});
  const blackMat = new THREE.MeshBasicMaterial({color: 0x111111});

  // 身体
  const torso = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.15, 0.32, 12), shirtMat);
  torso.position.y = 0.49; g.add(torso);

  // 头（白色圆头）
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.16, 18, 18), skinMat);
  head.position.y = 0.82; g.add(head);

  // 笑脸（两只眼 + 一个上扬的嘴）
  const eyeL = new THREE.Mesh(new THREE.SphereGeometry(0.022, 8, 8), blackMat);
  eyeL.position.set(-0.055, 0.855, 0.148); g.add(eyeL);
  const eyeR = new THREE.Mesh(new THREE.SphereGeometry(0.022, 8, 8), blackMat);
  eyeR.position.set(0.055, 0.855, 0.148); g.add(eyeR);
  const smile = new THREE.Mesh(new THREE.TorusGeometry(0.06, 0.012, 8, 16, Math.PI), blackMat);
  smile.rotation.z = Math.PI;
  smile.position.set(0, 0.80, 0.150);
  g.add(smile);

  // 帽子（可选）
  if (def.hatOn === true) {
    const brim = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.26, 0.025, 14), hatMat);
    brim.position.y = 0.94; g.add(brim);
    const top = new THREE.Mesh(new THREE.ConeGeometry(0.14, 0.12, 14), hatMat);
    top.position.y = 1.01; g.add(top);
  }

  // 手臂（白色细条）
  const armGeo = new THREE.CylinderGeometry(0.032, 0.028, 0.3, 8);
  const armL = new THREE.Group(); armL.position.set(-0.17, 0.63, 0);
  const mL = new THREE.Mesh(armGeo, shirtMat); mL.position.y = -0.15; armL.add(mL); g.add(armL);
  const armR = new THREE.Group(); armR.position.set(0.17, 0.63, 0);
  const mR = new THREE.Mesh(armGeo, shirtMat); mR.position.y = -0.15; armR.add(mR); g.add(armR);

  // 腿（白色细条）
  const legGeo = new THREE.CylinderGeometry(0.036, 0.032, 0.28, 8);
  const legL = new THREE.Group(); legL.position.set(-0.07, 0.34, 0);
  const lL = new THREE.Mesh(legGeo, pantsMat); lL.position.y = -0.14; legL.add(lL); g.add(legL);
  const legR = new THREE.Group(); legR.position.set(0.07, 0.34, 0);
  const lR = new THREE.Mesh(legGeo, pantsMat); lR.position.y = -0.14; legR.add(lR); g.add(legR);

  // 背包（可选）
  if (def.packOn === true) {
    const pack = new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.24, 0.1), packMat);
    pack.position.set(0, 0.56, -0.14); g.add(pack);
  }

  g.userData = { armL: armL, armR: armR, legL: legL, legR: legR };
  g.scale.set(0.85, 0.85, 0.85);
  return g;
}

function addWalker() {
  if (walker) scene.remove(walker);
  walker = buildWalker(walkerDef);
  scene.add(walker);
  if (curve) {
    const p = curve.getPointAt(walkT);
    walker.position.set(p.x, p.y + 0.02, p.z);
  }
}

function resetView() {
  if (!curve) return;
  const pts = curve.getPoints(40);
  const box = new THREE.Box3();
  pts.forEach(function (p) { box.expandByPoint(p); });
  const center = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3());
  controls.target.copy(center);
  const dd = Math.max(size.x, size.z, 4);
  camera.position.set(center.x + dd * 0.5, center.y + dd * 0.75, center.z + dd * 1.0);
  controls.update();
}

function togglePlay() {
  playing = !playing;
  document.getElementById("btnPlay").textContent = playing ? "⏸ 暂停" : "▶ 播放";
}

function cycleSpeed() {
  speed = speed === 1 ? 2 : (speed === 2 ? 4 : 1);
  document.getElementById("btnSpeed").textContent = "速度 ×" + speed;
}

function toggleFollow() {
  follow = !follow;
  document.getElementById("btnFollow").classList.toggle("on", follow);
}

function togglePanel() {
  const p = document.getElementById("panel");
  p.style.display = p.style.display === "block" ? "none" : "block";
}

function applyPrefs() {
  walkerDef.shirt = document.getElementById("cShirt").value;
  walkerDef.pants = document.getElementById("cPants").value;
  walkerDef.hat = document.getElementById("cHat").value;
  walkerDef.skin = document.getElementById("cSkin").value;
  walkerDef.hatOn = document.getElementById("cHatOn").checked;
  walkerDef.packOn = document.getElementById("cPackOn").checked;
  walkerDef.pack = document.getElementById("cPack").value;
  savePrefs();
  addWalker();
}

function updateHud() {
  if (!CUR_ROUTE) return;
  const n = CUR_ROUTE.waypoints.length;
  const idx = Math.min(n - 1, Math.floor(walkT * n));
  const w = CUR_ROUTE.waypoints[idx];
  document.getElementById("hud").innerHTML =
    "<b>" + CUR_ROUTE.name + "</b><br>" +
    "🚶 第 " + (idx + 1) + " 站 " + w.name + " · " + Math.round(walkT * 100) + "%";
}

function animate() {
  requestAnimationFrame(animate);
  const dt = Math.min(clock.getDelta(), 0.1);
  if (playing) {
    walkT = (walkT + dt * speed / 26) % 1;
    phase += dt * speed * 10;
  }
  if (curve && walker) {
    const p = curve.getPointAt(walkT);
    const tan = curve.getTangentAt(walkT);
    walker.position.set(p.x, p.y + 0.02, p.z);
    walker.rotation.y = Math.atan2(tan.x, tan.z);
    const ud = walker.userData;
    if (ud && ud.legL) {
      ud.legL.rotation.x = Math.sin(phase) * 0.65;
      ud.legR.rotation.x = -Math.sin(phase) * 0.65;
      ud.armL.rotation.x = -Math.sin(phase) * 0.55;
      ud.armR.rotation.x = Math.sin(phase) * 0.55;
    }
    if (follow) {
      // 由后往前跟随：镜头在人物背后上方，朝人物前进方向看
      const dir = new THREE.Vector3(tan.x, 0, tan.z);
      if (dir.lengthSq() < 0.0001) dir.set(0, 0, 1);
      dir.normalize();
      const desired = new THREE.Vector3(
        p.x - dir.x * 3.2,
        p.y + 1.9,
        p.z - dir.z * 3.2
      );
      camera.position.lerp(desired, 0.06);
      controls.target.lerp(new THREE.Vector3(p.x + dir.x * 0.9, p.y + 0.55, p.z + dir.z * 0.9), 0.1);
    }
    updateHud();
  }
  controls.update();
  renderer.render(scene, camera);
}

(async function init() {
  loadPrefs();
  document.getElementById("cShirt").value = walkerDef.shirt;
  document.getElementById("cPants").value = walkerDef.pants;
  document.getElementById("cHat").value = walkerDef.hat;
  document.getElementById("cSkin").value = walkerDef.skin;
  document.getElementById("cHatOn").checked = walkerDef.hatOn !== false;
  document.getElementById("cPackOn").checked = walkerDef.packOn !== false;
  document.getElementById("cPack").value = walkerDef.pack;

  const [tres, rres] = await Promise.all([fetch("/api/terrain"), fetch("/api/routes")]);
  TERRAIN = await tres.json();
  const rd = await rres.json();
  ROUTES = rd.routes || [];
  POIS = rd.pois || [];
  setupT(TERRAIN);

  scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0b1b2b);
  scene.fog = new THREE.Fog(0x0b1b2b, 26, 70);

  camera = new THREE.PerspectiveCamera(45, window.innerWidth / window.innerHeight, 0.1, 600);
  renderer = new THREE.WebGLRenderer({antialias: true});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(window.innerWidth, window.innerHeight);
  document.body.appendChild(renderer.domElement);

  scene.add(new THREE.AmbientLight(0xffffff, 0.7));
  const dl = new THREE.DirectionalLight(0xffffff, 0.9);
  dl.position.set(-15, 25, 10);
  scene.add(dl);
  scene.add(new THREE.HemisphereLight(0x9fc5ff, 0x1a2b1a, 0.35));

  addTerrain();
  addTrees(1000);

  const route = ROUTES.find(function (r) { return r.id === RID; }) || ROUTES[0];
  if (!route) { document.getElementById("hud").textContent = "没有路线数据"; return; }
  addRoute(route);
  addWalker();

  controls = new THREE.OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.maxPolarAngle = Math.PI * 0.48;

  resetView();
  clock = new THREE.Clock();
  animate();

  window.addEventListener("resize", function () {
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(window.innerWidth, window.innerHeight);
  });
})();
</script>
</body>
</html>
"""


# ============================================================
# 服务器
# ============================================================
class Handler(BaseHTTPRequestHandler):
    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, "text/html; charset=utf-8", HTML.encode("utf-8"))
        elif self.path.startswith("/walk"):
            self._send(200, "text/html; charset=utf-8", WALK_HTML.encode("utf-8"))
        elif self.path.startswith("/api/routes"):
            self._send(200, "application/json; charset=utf-8",
                       json.dumps({"routes": ROUTES, "pois": POIS}, ensure_ascii=False).encode("utf-8"))
        elif self.path == "/api/posts":
            self._send(200, "application/json; charset=utf-8",
                       json.dumps(list_posts(), ensure_ascii=False).encode("utf-8"))
        elif self.path.startswith("/api/posts/"):
            pid = self.path[len("/api/posts/"):].split("?")[0]
            if pid.isdigit():
                self._send(200, "application/json; charset=utf-8",
                           json.dumps(get_post(int(pid)), ensure_ascii=False).encode("utf-8"))
            else:
                self._send(404, "text/plain; charset=utf-8", b"404")
        elif self.path.startswith("/api/data"):
            w = fetch_weather()
            if w.get("error"):
                self._send(200, "application/json; charset=utf-8",
                           json.dumps({"error": w["error"]}, ensure_ascii=False).encode())
                return
            photos = build_poi_photos()
            pois = [dict(p, photos=photos.get(p["name"], [])) for p in POIS]
            out = {"casts": w["casts"], "routes": ROUTES, "pois": pois}
            self._send(200, "application/json; charset=utf-8",
                       json.dumps(out, ensure_ascii=False).encode("utf-8"))
        elif self.path.startswith("/api/terrain"):
            self._send(200, "application/json; charset=utf-8",
                       json.dumps(build_terrain(), ensure_ascii=False).encode("utf-8"))
        else:
            self._send(404, "text/plain; charset=utf-8", b"404")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")

        if self.path == "/api/posts":
            res = create_post(body)
            self._send(200, "application/json; charset=utf-8",
                       json.dumps(res, ensure_ascii=False).encode("utf-8"))
        elif self.path.startswith("/api/posts/") and self.path.endswith("/replies"):
            pid = self.path.split("/")[3]
            if pid.isdigit():
                res = create_reply(int(pid), body)
                self._send(200, "application/json; charset=utf-8",
                           json.dumps(res, ensure_ascii=False).encode("utf-8"))
            else:
                self._send(404, "text/plain; charset=utf-8", b"404")
        elif self.path.startswith("/api/posts/") and self.path.endswith("/like"):
            pid = self.path.split("/")[3]
            if pid.isdigit():
                res = like_post(int(pid))
                self._send(200, "application/json; charset=utf-8",
                           json.dumps(res, ensure_ascii=False).encode("utf-8"))
            else:
                self._send(404, "text/plain; charset=utf-8", b"404")
        elif self.path == "/api/advice":
            date = body.get("date", "")
            w = fetch_weather()
            cast = next((c for c in w.get("casts", []) if c.get("date") == date), None)
            if not cast:
                self._send(200, "application/json; charset=utf-8",
                           json.dumps({"error": "没找到该日期天气"}, ensure_ascii=False).encode())
                return
            self._send(200, "application/json; charset=utf-8",
                       json.dumps(ai_advice(date, cast), ensure_ascii=False).encode("utf-8"))
        else:
            self._send(404, "text/plain; charset=utf-8", b"404")

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    init_db()
    print("准备地形数据（首次约 10 秒，之后读缓存）...")
    try:
        build_terrain()
    except Exception as e:
        print("  地形准备失败：", e)
    print("准备打卡点照片（首次约 20 秒，之后读缓存）...")
    try:
        build_poi_photos()
    except Exception as e:
        print("  照片准备失败：", e)

    url = f"http://{HOST}:{PORT}"
    print("=" * 52)
    print("  武功山 · 徒步推荐 已启动（2D/3D 地图 + 社区）")
    print(f"  在浏览器打开：{url}")
    print("  关闭：Ctrl + C")
    print("=" * 52)
    try:
        webbrowser.open(url)
    except Exception:
        pass
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
