# 武功山 · 徒步推荐（本机版）

一个在电脑上运行的小工具：看天气 → 选路线 → 3D 小人行走 → 看打卡照 → 和游客讨论。

## 功能清单

| 模块 | 说明 |
|---|---|
| 🌤 天气 | 高德天气 API，未来 4 天预报，自动判断适不适合登山 |
| 🗺 2D 地图 | Leaflet + 高德瓦片，3 条路线 + 13 个打卡点，点开能看到打卡照 |
| 🏔 3D 地形 | 真实海拔数据（Open-Meteo）生成 33×33 山地，含树木、沙盘侧壁 |
| 🚶 3D 行走向导 | 点路线卡片弹出独立窗口：小人沿路线走，镜头由后往前跟随，可暂停/变速 |
| 👕 小人装扮 | 上衣/裤子/帽子/肤色/背包都可改，记忆在浏览器里 |
| ✨ AI 建议 | DeepSeek 按当天天气推荐路线 + 安全提示 + 装备清单 |
| 💬 社区讨论 | 发帖 / 回复 / 点赞，数据存本地 SQLite |

## 运行方式

1. 安装 **Python 3.10+**（自带 `http.server`、`sqlite3`，无需 pip 安装任何包）
2. 准备两个 key 文件（放在本文件夹里）：
   - `amap_key.txt` —— 高德开放平台「Web服务」Key（https://lbs.amap.com）
   - `api_key.txt` —— DeepSeek API Key（https://platform.deepseek.com）
3. 双击 **`run_hike.bat`**（或命令行 `python hike.py`）
4. 浏览器打开 **http://127.0.0.1:8001**

首次启动会生成地形缓存（约 10 秒）和打卡点照片缓存（约 20 秒），之后秒开。

## 文件说明

| 文件 | 作用 |
|---|---|
| `hike.py` | 主程序（服务 + 页面 + AI + 社区，单文件） |
| `run_hike.bat` | Windows 一键启动 |
| `hike_community.db` | 社区数据（SQLite，自动生成） |
| `terrain_cache.json` | 地形海拔缓存（自动生成） |
| `poi_photos.json` | 打卡点照片缓存（自动生成） |
| `amap_key.txt` | 高德 Key（**不要公开**） |
| `api_key.txt` | DeepSeek Key（**不要公开**） |

## 数据来源

- 天气 / 打卡点 / 照片：高德开放平台（Web 服务 API）
- 海拔：Open-Meteo Elevation API（免费）
- 地图瓦片：高德瓦片（网页端）
- AI 建议：DeepSeek API
- 3D 渲染：Three.js + OrbitControls

## 注意

- `amap_key.txt`、`api_key.txt` 是本机密钥，**不要上传到 GitHub / 不要发截图**。
- 路线坐标来自高德 POI 实测；连线为示意，实际以景区步道为准。
- 3D 小人的「行走」是沿路线模拟动画，不是真实 GPS 定位。
