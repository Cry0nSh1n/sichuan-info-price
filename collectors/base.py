# ============================================================
# 采集器基类
# 所有市州的采集器都继承这个基类
# ============================================================

import requests
from config import REQUEST_TIMEOUT, REQUEST_HEADERS


class BaseCollector:
    """信息价采集器基类"""
    
    CITY_NAME = ""       # 市州名称，子类必须覆盖
    LIST_URL = ""        # 列表页URL，子类必须覆盖
    BASE_URL = ""        # 网站根URL
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(REQUEST_HEADERS)
        self.session.timeout = REQUEST_TIMEOUT
    
    def fetch_issue_list(self):
        """获取期刊列表。子类必须实现。
        
        返回:
            list: [{"date": "2026-06", "title": "...", "url": "...", "pub_date": "..."}, ...]
        """
        raise NotImplementedError
    
    def fetch_issue_detail(self, issue_url):
        """获取某一期详情数据。子类必须实现。
        
        返回:
            list: [{"material_name": "...", "specification": "...", "unit": "...", 
                    "price": 0.0, ...}, ...]
        """
        raise NotImplementedError
    
    def collect_latest(self):
        """采集最新一期数据。通用实现。
        
        返回:
            dict: {"issue_date": str, "data": list, "source_url": str}
        """
        issues = self.fetch_issue_list()
        if not issues:
            print(f"[{self.CITY_NAME}] 未找到任何期刊")
            return None
        
        latest = issues[0]
        print(f"[{self.CITY_NAME}] 最新一期: {latest['title']} ({latest['date']})")
        
        data = self.fetch_issue_detail(latest['url'])
        
        return {
            "issue_date": latest['date'],
            "title": latest['title'],
            "data": data,
            "source_url": latest['url'],
        }
