# ============================================================
# 领材网统一采集器（纯HTTP API版）
# 通过领材网(hylcw.cn)采集四川省全部21个市州的信息价
# 无需浏览器，直接调用API完成登录→下载→解析全流程
# ============================================================

import os
import json
import requests
from datetime import datetime

from config import (DOWNLOAD_DIR, LINGCAI_USERNAME, LINGCAI_PASSWORD,
                    LINGCAI_BASE_URL, LINGCAI_API_BASE)

# API端点
API_BASE = LINGCAI_API_BASE
LOGIN_URL = f"{API_BASE}/API/Token/LoginReceptionGetTokenV2"
SOURCE_LIST_URL = f"{API_BASE}/API/InfoPrice/MaterialInfoReception/GetJglyList"
PERIOD_LIST_URL = f"{API_BASE}/API/InfoPrice/MaterialInfoReception/GetPeriodList"
TREE_LIST_URL = f"{API_BASE}/API/InfoPrice/MaterialInfoReception/GetTreeList"
DOWNLOAD_URL = f"{API_BASE}/API/InfoPrice/MaterialInfoReception/DownloadInfoPrice"

# 领材网来源ID对照表（来自API GetJglyList?bmhz=51）
CITY_SOURCE_ID = {
    "四川省": "51",
    "成都市": "5111",
    "乐山市": "5101",
    # 攀枝花市 5102 源无数据，改走省级来源
    "南充市": "5104",
    "德阳市": "5110",
    "泸州市": "5113",
    "眉山市": "5115",
    "绵阳市": "5116",
    "自贡市": "5117",
    "达州市": "5119",
    "遂宁市": "5120",
    "巴中市": "5106",
}

# 省级来源地区编码映射（来自GetTreeList）
# 用于没有独立来源的市州，从"四川省站"整期下载中按子地区拆分
PROVINCE_REGION_CODE = {
    "攀枝花市": "511200",
    "广元市": "510700",
    "内江市": "510200",
    "宜宾市": "510500",
    "广安市": "510800",
    "雅安市": "512200",
    "资阳市": "511800",
    "阿坝州": "512100",
    "甘孜州": "511400",
    "凉山州": "510300",
}

# 子地区 → 市州映射（用于从整期文件中拆分）
# 格式: {市州名: [子地区关键字列表]}
SUB_REGION_MAPPING = {
    "攀枝花市": ["攀枝花", "米易", "盐边"],
    "广元市": ["广元"],
    "内江市": ["内江"],
    "宜宾市": ["宜宾"],
    "广安市": ["广安"],
    "雅安市": ["雅安"],
    "资阳市": ["资阳"],
    "阿坝州": ["阿坝"],
    "甘孜州": ["甘孜"],
    "凉山州": ["凉山", "西昌"],
}


class LingcaiCollector:
    """领材网信息价采集器（纯HTTP API）
    
    流程：
    1. HTTP登录 → 获取JWT token
    2. HTTP调用API获取来源列表、期刊列表
    3. HTTP下载Excel文件 → 解析 → 入库
    """
    
    CITY_NAME = "领材网"
    
    def __init__(self, username=None, password=None):
        self.username = username or LINGCAI_USERNAME
        self.password = password or LINGCAI_PASSWORD
        self._jwt = None          # JWT bearer token
        self._refresh_token = None  # refreshToken for download API
        self._source_map = {}     # {city_name: source_id}
        self._logged_in = False
        self._province_cache = {}  # {year: file_path} 省级整期文件缓存
        os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    
    def __enter__(self):
        return self
    
    def __exit__(self, *args):
        pass
    
    # ============================================================
    # 登录
    # ============================================================
    
    def login(self):
        """纯HTTP登录，获取JWT和refreshToken"""
        try:
            resp = requests.get(
                LOGIN_URL,
                params={"loginAccount": self.username, "passWord": self.password},
                timeout=15
            )
            data = resp.json()
            
            if data.get("code") == 200:
                self._jwt = data["token"]
                self._refresh_token = data["refreshToken"]
                self._logged_in = True
                print(f"[领材网] 登录成功: {data.get('userName', '')} (ID:{data.get('userId', '')})")
                self._init_source_map()
                return True
            else:
                print(f"[领材网] 登录失败: {data.get('msg', '未知错误')}")
                return False
        except Exception as e:
            print(f"[领材网] 登录异常: {e}")
            return False
    
    def _init_source_map(self):
        """从API获取来源列表，建立市州→来源ID映射"""
        try:
            resp = requests.get(SOURCE_LIST_URL, params={"bmhz": "51"}, timeout=10)
            data = resp.json()
            if data.get("data"):
                name_to_id = {item["text"]: item["id"] for item in data["data"]}
                # 从来源名称反向映射到市州名称
                source_name_map = {
                    "四川省站造价信息": "四川省",
                    "成都市站造价信息": "成都市",
                    "自贡市站造价信息": "自贡市",
                    "攀枝花市站造价信息": "攀枝花市",
                    "泸州市站造价信息": "泸州市",
                    "德阳市站造价信息": "德阳市",
                    "绵阳市站造价信息": "绵阳市",
                    "广元市站造价信息": "广元市",
                    "遂宁市站造价信息": "遂宁市",
                    "内江市站造价信息": "内江市",
                    "乐山市站造价信息": "乐山市",
                    "南充市站造价信息": "南充市",
                    "宜宾市站造价信息": "宜宾市",
                    "广安市站造价信息": "广安市",
                    "达州市站造价信息": "达州市",
                    "眉山市站造价信息": "眉山市",
                    "雅安市站造价信息": "雅安市",
                    "巴中市站造价信息": "巴中市",
                    "资阳市站造价信息": "资阳市",
                    "阿坝州站造价信息": "阿坝州",
                    "甘孜州站造价信息": "甘孜州",
                    "凉山州站造价信息": "凉山州",
                }
                for source_name, city_name in source_name_map.items():
                    if source_name in name_to_id:
                        self._source_map[city_name] = name_to_id[source_name]
                
                # 合并静态映射中已知的ID
                for city, sid in CITY_SOURCE_ID.items():
                    if city not in self._source_map and sid:
                        self._source_map[city] = sid
                
                print(f"[领材网] 来源映射: {len(self._source_map)}/{len(source_name_map)} 个市州")
        except Exception as e:
            print(f"[领材网] 加载来源映射失败: {e}")
            for city, sid in CITY_SOURCE_ID.items():
                if sid:
                    self._source_map[city] = sid
    
    def _ensure_login(self):
        """确保已登录"""
        if not self._logged_in:
            if not self.login():
                raise RuntimeError("领材网登录失败，请检查账号密码")
    
    def _headers(self):
        """带Authorization的通用请求头"""
        return {"Authorization": f"Bearer {self._jwt}"}
    
    # ============================================================
    # API 查询
    # ============================================================
    
    def get_periods(self, city_name, year):
        """获取某市州某年的期刊列表"""
        self._ensure_login()
        source_id = self._source_map.get(city_name)
        if not source_id:
            print(f"[领材网] 未找到 {city_name} 的来源ID")
            return []
        
        try:
            resp = requests.get(
                PERIOD_LIST_URL,
                params={"xjglyid": source_id, "nd": year},
                headers=self._headers(),
                timeout=10
            )
            data = resp.json()
            if data.get("data"):
                return [
                    {"id": p["id"], "name": p.get("mc", ""), "year": p.get("nd", year)}
                    for p in data["data"]
                ]
            return []
        except Exception as e:
            print(f"[领材网] 获取期刊列表失败: {e}")
            return []
    
    # ============================================================
    # 下载
    # ============================================================
    
    def download_info_price(self, city_name, year):
        """通过API下载信息价Excel文件
        
        对于有独立来源的市州（如成都市5111），直接下载。
        对于没有独立来源的市州（如广元市），从四川省站(51)筛选地区下载。
        """
        self._ensure_login()
        
        # 方式1：有独立来源 → 直接下载
        source_id = self._source_map.get(city_name)
        if source_id and source_id != "51":
            periods = self.get_periods(city_name, year)
            if not periods:
                return None
            latest = periods[0]
            print(f"[领材网] 下载 {city_name} {year}年: {latest['name']}")
            return self._do_download(source_id, year, latest["id"])
        
        # 方式2：从省级来源下载整期，后续按子地区拆分
        region_code = PROVINCE_REGION_CODE.get(city_name)
        if region_code and "51" in self._source_map.values():
            # 使用缓存避免重复下载
            if year in self._province_cache and os.path.exists(self._province_cache[year]):
                print(f"[领材网] {city_name}: 复用已下载的省级整期文件")
                return self._province_cache[year]
            
            periods = self._get_province_periods(year)
            if not periods:
                return None
            latest = periods[0]
            print(f"[领材网] 从省级来源下载 {city_name} {year}年: {latest['name']}")
            path = self._do_download("51", year, latest["id"])
            if path:
                self._province_cache[year] = path
            return path
        
        # 方式3：整期下载四川省站（适用于"四川省"本身）
        if city_name == "四川省" or source_id == "51":
            periods = self._get_province_periods(year)
            if not periods:
                return None
            latest = periods[0]
            print(f"[领材网] 下载四川省 {year}年: {latest['name']}")
            return self._do_download("51", year, latest["id"])
        
        print(f"[领材网] 未找到 {city_name} 的下载路径")
        return None
    
    def _get_province_periods(self, year):
        """获取四川省站的期刊列表"""
        try:
            resp = requests.get(
                PERIOD_LIST_URL,
                params={"xjglyid": "51", "nd": year},
                headers=self._headers(),
                timeout=10
            )
            data = resp.json()
            if data.get("data"):
                return [
                    {"id": p["id"], "name": p.get("mc", ""), "year": p.get("nd", year)}
                    for p in data["data"]
                ]
            return []
        except Exception as e:
            print(f"[领材网] 获取省级期刊失败: {e}")
            return []
    
    def _do_download(self, source_id, year, qsid, dqdm=None):
        """执行下载请求
        
        参数:
            source_id: 来源ID
            year: 年份
            qsid: 期刊ID
            dqdm: 地区代码（可选，用于从省级来源筛选）
        """
        try:
            params = {
                "nd": year,
                "qsid": qsid,
                "bmhz": source_id,
                "token": self._refresh_token,
            }
            if dqdm:
                params["dqdm"] = dqdm
            
            resp = requests.post(
                DOWNLOAD_URL,
                data=params,
                headers=self._headers(),
                timeout=30
            )
            result = resp.json()
            
            if result.get("code") == 200 and result.get("url"):
                download_url = result["url"]
                if download_url.startswith("//"):
                    download_url = "https:" + download_url
                
                filename = os.path.basename(download_url)
                save_path = os.path.join(DOWNLOAD_DIR, filename)
                
                file_resp = requests.get(download_url, timeout=60)
                with open(save_path, 'wb') as f:
                    f.write(file_resp.content)
                
                print(f"[领材网] 下载完成: {filename} ({len(file_resp.content)} bytes)")
                return save_path
            else:
                print(f"[领材网] 下载API错误: {result}")
                return None
        except Exception as e:
            print(f"[领材网] 下载异常: {e}")
            return None
    
    # ============================================================
    # 高级采集方法
    # ============================================================
    
    def collect_city(self, city_name, year=None):
        """采集某市州最新一期信息价
        
        对于有独立来源的市州，直接下载该市州数据。
        对于走省级来源的市州，下载整期文件后按子地区筛选。
        """
        from collectors.lingcai_parser import parse_lingcai_excel
        
        if year is None:
            year = datetime.now().year
        
        file_path = self.download_info_price(city_name, year)
        if file_path is None:
            file_path = self.download_info_price(city_name, year - 1)
        if file_path is None:
            print(f"[领材网] {city_name} 无可用数据")
            return None
        
        result = parse_lingcai_excel(file_path)
        
        # 如果是省级来源的市州，需要从整期数据中筛选
        if city_name in PROVINCE_REGION_CODE:
            keywords = SUB_REGION_MAPPING.get(city_name, [])
            if keywords:
                filtered = []
                for item in result["data"]:
                    sub_region = item.get("sub_region", "")
                    if any(kw in sub_region for kw in keywords):
                        filtered.append(item)
                result["data"] = filtered
                result["total_count"] = len(filtered)
                print(f"[领材网] {city_name}: 从省级整期中筛选出 {len(filtered)} 条（关键字: {keywords}）")
        
        result["file_path"] = file_path
        result["city_name"] = city_name
        result["source"] = "领材网"
        
        print(f"[领材网] {city_name} 采集完成: {result['issue_date']}, {result['total_count']}条")
        return result
    
    def get_available_sources(self):
        """获取可用来源列表"""
        self._ensure_login()
        return list(self._source_map.keys())


# ============================================================
# 快速测试
# ============================================================
if __name__ == "__main__":
    with LingcaiCollector() as c:
        if c.login():
            print(f"\n可用来源: {c.get_available_sources()}")
            
            # 测试成都市
            periods = c.get_periods("成都市", 2026)
            print(f"\n成都市2026年: {len(periods)}期")
            for p in periods[:3]:
                print(f"  {p['name']}")
            
            # 测试下载
            path = c.download_info_price("成都市", 2026)
            if path:
                print(f"\n下载成功: {path}")
