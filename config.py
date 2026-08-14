# ============================================================
# 四川省建设工程信息价汇总系统 - 配置文件
# ============================================================

import os

# 数据库路径
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "sichuan_info_price.db")

# 数据下载目录
DOWNLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "downloads")

# 日志路径
LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "collector.log")

# ============================================================
# 领材网配置
# 账号密码从本地 .env 文件读取，不要硬编码在代码里
# 首次运行 python main.py --setup 会自动引导配置
# ============================================================
LINGCAI_BASE_URL = "https://www.hylcw.cn"
LINGCAI_API_BASE = "https://api.hylcw.cn"

def _load_env():
    """从本地 .env 文件加载配置"""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    env = {}
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, val = line.split("=", 1)
                    env[key.strip()] = val.strip()
    return env

_env = _load_env()
LINGCAI_USERNAME = _env.get("LINGCAI_USERNAME", "")
LINGCAI_PASSWORD = _env.get("LINGCAI_PASSWORD", "")

# ============================================================
# GitHub社区共享配置
# 有领材网账号的用户下载后自动上传，其他人从仓库获取
# ============================================================
GITHUB_TOKEN = _env.get("GITHUB_TOKEN", "")
GITHUB_REPO_OWNER = "Cry0nSh1n"
GITHUB_REPO_NAME = "sichuan-info-price-data"
# 是否启用社区共享（开启后下载的数据自动上传，没有领材网账号时从仓库获取）
SHARING_ENABLED = True

# ============================================================
# 四川省21个市州信息源配置
# 统一通过领材网(hylcw.cn)采集，格式均为Excel
# ============================================================

CITY_SOURCES = {
    "成都市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "成都市站造价信息",
        "priority": 1,
    },
    "自贡市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "自贡市站造价信息",
    },
    "攀枝花市": {
        "url": "http://zjj.panzhihua.gov.cn/ztzl/gczjxx/index.shtml",
        "format": "web_table",
        "frequency": "monthly",
        "source": "官方",
        "source_name": "攀枝花市住建局",
        "backup_source": "领材网",
    },
    "泸州市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "泸州市站造价信息",
    },
    "德阳市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "德阳市站造价信息",
        "priority": 1,
    },
    "绵阳市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "绵阳市站造价信息",
        "priority": 1,
    },
    "广元市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "广元市站造价信息",
    },
    "遂宁市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "遂宁市站造价信息",
        "priority": 1,
    },
    "内江市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "内江市站造价信息",
    },
    "乐山市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "乐山市站造价信息",
        "priority": 1,
    },
    "南充市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "南充市站造价信息",
    },
    "宜宾市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "宜宾市站造价信息",
    },
    "广安市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "广安市站造价信息",
        "priority": 1,
    },
    "达州市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "达州市站造价信息",
    },
    "眉山市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "眉山市站造价信息",
        "priority": 1,
    },
    "雅安市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "雅安市站造价信息",
        "priority": 1,
    },
    "巴中市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "巴中市站造价信息",
    },
    "资阳市": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "资阳市站造价信息",
        "priority": 1,
    },
    "阿坝州": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "阿坝州站造价信息",
    },
    "甘孜州": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "甘孜州站造价信息",
    },
    "凉山州": {
        "url": "https://www.hylcw.cn/infoPrice/index.html",
        "format": "excel",
        "frequency": "monthly",
        "source": "领材网",
        "source_name": "凉山州站造价信息",
    },
}

# 请求配置
REQUEST_TIMEOUT = 30  # 秒
REQUEST_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}
