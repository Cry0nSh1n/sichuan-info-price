from .base import BaseCollector
from .panzhihua import PanzhihuaCollector
from .lingcai import LingcaiCollector
from .hongye_n10 import HongyeN10Collector

# ── 采集器注册表 ──────────────────────────────────────────────
# 专用官方源采集器（无需账号）
COLLECTOR_REGISTRY = {
    "攀枝花市": PanzhihuaCollector,
}

# 领材网覆盖的市州（全部21个）
LINGCAI_CITIES = [
    "成都市", "自贡市", "攀枝花市", "泸州市", "德阳市",
    "绵阳市", "广元市", "遂宁市", "内江市", "乐山市",
    "南充市", "宜宾市", "广安市", "达州市", "眉山市",
    "雅安市", "巴中市", "资阳市", "阿坝州", "甘孜州", "凉山州",
]

# 优先采集的市州（成都及周边，优先更新）
PRIORITY_CITIES = ["成都市", "德阳市", "绵阳市", "眉山市", "资阳市",
                   "乐山市", "遂宁市", "广安市", "雅安市"]


def get_collector(city_name):
    """根据市州名称获取对应的采集器实例。

    优先级：
    1. 宏业N10公开源（最优：无需账号，结构化数据，覆盖全部21市州）
    2. 专用官方源采集器（攀枝花等，无需账号）
    3. 领材网统一采集器（需配置账号，下载后自动上传共享）
    4. 社区共享（无领材网账号时从GitHub仓库获取）
    5. 手动上传模式（返回None，提示用户手动放PDF）
    """
    # 1. 宏业N10（最优先，公开源，无需认证）
    if _n10_available():
        if city_name in LINGCAI_CITIES or city_name == "四川省站":
            return HongyeN10Collector()

    # 2. 专用官方源采集器
    collector_class = COLLECTOR_REGISTRY.get(city_name)
    if collector_class:
        return collector_class()

    # 3. 领材网（有账号）
    from config import LINGCAI_USERNAME, LINGCAI_PASSWORD
    if LINGCAI_USERNAME and LINGCAI_PASSWORD:
        if city_name in LINGCAI_CITIES:
            return LingcaiCollector()

    # 4. 无账号但有社区共享
    from config import SHARING_ENABLED
    if SHARING_ENABLED and city_name in LINGCAI_CITIES:
        return SharingCollector(city_name)

    # 5. 啥都没有
    print(f"[采集器] {city_name}: 未配置领材网账号，请使用 --upload 手动上传PDF/Excel")


def get_all_available_cities():
    """返回所有可采集的市州列表"""
    return LINGCAI_CITIES[:]


# ── N10 可用性检查（只检测一次，结果缓存）────────────────────
_n10_cache = None

def _n10_available():
    global _n10_cache
    if _n10_cache is None:
        try:
            collector = HongyeN10Collector()
            _n10_cache = collector.local_master.exists()
        except FileNotFoundError:
            _n10_cache = False
    return _n10_cache
