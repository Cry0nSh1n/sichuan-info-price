# ============================================================
# 攀枝花市信息价采集器（第一个验证对象）
# 官方页面：http://zjj.panzhihua.gov.cn/ztzl/gczjxx/index.shtml
# ============================================================

import re
import requests
from datetime import datetime
from bs4 import BeautifulSoup

from config import REQUEST_TIMEOUT, REQUEST_HEADERS, DOWNLOAD_DIR


class PanzhihuaCollector:
    """攀枝花市建设工程信息价采集器"""
    
    BASE_URL = "http://zjj.panzhihua.gov.cn"
    LIST_URL = f"{BASE_URL}/ztzl/gczjxx/index.shtml"
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(REQUEST_HEADERS)
        self.session.timeout = REQUEST_TIMEOUT
    
    def fetch_issue_list(self):
        """获取信息价列表页，返回所有期刊条目。
        
        返回:
            list: [{"date": "2026-06", "title": "攀枝花市2026年6月材料不含税信息价", 
                     "url": "http://...", "pub_date": "2026-07-15"}, ...]
        """
        try:
            resp = self.session.get(self.LIST_URL, timeout=REQUEST_TIMEOUT)
            resp.encoding = resp.apparent_encoding  # 自动检测编码
            
            soup = BeautifulSoup(resp.text, 'html.parser')
            
            issues = []
            # 查找列表项（通常是 <li> 标签包含链接和日期）
            for item in soup.find_all('li'):
                link = item.find('a')
                if not link or not link.get('href'):
                    continue
                
                title = link.get_text(strip=True)
                if '信息价' not in title and '造价信息' not in title:
                    continue
                
                href = link['href']
                if not href.startswith('http'):
                    href = self.BASE_URL + href
                
                # 提取日期
                date_span = item.find('span') or item.find(class_=re.compile(r'date|time'))
                pub_date = ""
                if date_span:
                    pub_date = date_span.get_text(strip=True)
                else:
                    # 尝试从文本中提取日期
                    date_match = re.search(r'(\d{4}-\d{2}-\d{2})', item.get_text())
                    if date_match:
                        pub_date = date_match.group(1)
                
                # 从标题提取月份
                month_match = re.search(r'(\d{4})年(\d{1,2})月', title)
                if month_match:
                    year = month_match.group(1)
                    month = month_match.group(2).zfill(2)
                    issue_date = f"{year}-{month}"
                else:
                    issue_date = pub_date[:7] if pub_date else ""
                
                issues.append({
                    "date": issue_date,
                    "title": title,
                    "url": href,
                    "pub_date": pub_date,
                })
            
            print(f"[攀枝花] 找到 {len(issues)} 期信息价")
            return issues
            
        except Exception as e:
            print(f"[攀枝花] 获取列表失败: {e}")
            return []
    
    def fetch_issue_detail(self, issue_url):
        """获取某一期信息价的详情页面，提取材料价格数据。
        
        返回:
            list: [{"material_name": "水泥", "specification": "P.O 42.5", 
                    "unit": "吨", "price": 380.0, ...}, ...]
        """
        try:
            resp = self.session.get(issue_url, timeout=REQUEST_TIMEOUT)
            resp.encoding = resp.apparent_encoding
            
            soup = BeautifulSoup(resp.text, 'html.parser')
            
            # 情况1：页面直接有表格数据
            tables = soup.find_all('table')
            if tables:
                return self._parse_table(tables[0])
            
            # 情况2：页面有附件下载链接（Excel/PDF）
            attachments = self._find_attachments(soup, issue_url)
            if attachments:
                return self._download_and_parse(attachments)
            
            # 情况3：数据在正文中
            content = soup.find(class_=re.compile(r'content|article|detail'))
            if content:
                tables_in_content = content.find_all('table')
                if tables_in_content:
                    return self._parse_table(tables_in_content[0])
            
            print(f"[攀枝花] 未在页面中找到数据: {issue_url}")
            return []
            
        except Exception as e:
            print(f"[攀枝花] 获取详情失败: {e}")
            return []
    
    def _parse_table(self, table):
        """解析HTML表格，提取材料价格数据"""
        prices = []
        rows = table.find_all('tr')
        
        if not rows:
            return prices
        
        # 获取表头
        headers = []
        header_row = rows[0]
        for th in header_row.find_all(['th', 'td']):
            headers.append(th.get_text(strip=True))
        
        # 解析数据行
        for row in rows[1:]:
            cells = row.find_all('td')
            if len(cells) < 3:
                continue
            
            item = {}
            for i, cell in enumerate(cells):
                text = cell.get_text(strip=True)
                if i < len(headers):
                    header = headers[i]
                    # 智能映射列名
                    if any(k in header for k in ['名称', '材料', '品名']):
                        item['material_name'] = text
                    elif any(k in header for k in ['规格', '型号']):
                        item['specification'] = text
                    elif '单位' in header:
                        item['unit'] = text
                    elif any(k in header for k in ['价格', '单价', '信息价']):
                        try:
                            item['price'] = float(text.replace(',', ''))
                        except ValueError:
                            item['price'] = None
                    elif '备注' in header:
                        item['remark'] = text
                else:
                    # 没有对应表头，按位置猜测
                    if i == 0:
                        item['material_name'] = text
                    elif i == 1:
                        item['specification'] = text
                    elif i == 2:
                        item['unit'] = text
                    elif i == 3:
                        try:
                            item['price'] = float(text.replace(',', ''))
                        except ValueError:
                            item['price'] = None
            
            if item.get('material_name'):
                prices.append(item)
        
        print(f"[攀枝花] 解析到 {len(prices)} 条材料价格")
        return prices
    
    def _find_attachments(self, soup, base_url):
        """查找页面中的附件下载链接"""
        attachments = []
        
        for link in soup.find_all('a'):
            href = link.get('href', '')
            text = link.get_text(strip=True).lower()
            
            if any(ext in href.lower() for ext in ['.xls', '.xlsx', '.pdf']):
                if not href.startswith('http'):
                    href = self.BASE_URL + href
                attachments.append({
                    "url": href,
                    "filename": text or href.split('/')[-1],
                    "type": "excel" if '.xls' in href.lower() else "pdf"
                })
        
        return attachments
    
    def _download_and_parse(self, attachments):
        """下载并解析附件"""
        import os
        os.makedirs(DOWNLOAD_DIR, exist_ok=True)
        
        all_prices = []
        for att in attachments:
            if att["type"] == "excel":
                prices = self._parse_excel(att["url"])
                all_prices.extend(prices)
            elif att["type"] == "pdf":
                # PDF解析需要pdfplumber，后续实现
                print(f"[攀枝花] PDF解析暂未实现: {att['filename']}")
        
        return all_prices
    
    def _parse_excel(self, url):
        """下载并解析Excel文件"""
        import os
        import openpyxl
        
        try:
            resp = self.session.get(url, timeout=60)
            filename = url.split('/')[-1]
            filepath = os.path.join(DOWNLOAD_DIR, filename)
            
            with open(filepath, 'wb') as f:
                f.write(resp.content)
            
            wb = openpyxl.load_workbook(filepath)
            prices = []
            
            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                rows = list(ws.iter_rows(values_only=True))
                
                if len(rows) < 2:
                    continue
                
                # 找表头行
                header_row_idx = 0
                for i, row in enumerate(rows[:10]):
                    row_text = ' '.join([str(c) for c in row if c])
                    if '名称' in row_text or '材料' in row_text:
                        header_row_idx = i
                        break
                
                headers = [str(c).strip() if c else '' for c in rows[header_row_idx]]
                
                # 解析数据行
                for row in rows[header_row_idx + 1:]:
                    if not any(row):
                        continue
                    
                    item = {}
                    for i, cell in enumerate(row):
                        if i >= len(headers):
                            break
                        text = str(cell).strip() if cell else ''
                        header = headers[i]
                        
                        if any(k in header for k in ['名称', '材料']):
                            item['material_name'] = text
                        elif any(k in header for k in ['规格', '型号']):
                            item['specification'] = text
                        elif '单位' in header:
                            item['unit'] = text
                        elif any(k in header for k in ['信息价', '价格', '单价']):
                            try:
                                item['price'] = float(text.replace(',', ''))
                            except (ValueError, AttributeError):
                                pass
                        elif '含税' in header:
                            try:
                                item['price_with_tax'] = float(text.replace(',', ''))
                            except (ValueError, AttributeError):
                                pass
                    
                    if item.get('material_name'):
                        prices.append(item)
            
            print(f"[攀枝花] Excel解析完成，共 {len(prices)} 条")
            return prices
            
        except Exception as e:
            print(f"[攀枝花] Excel解析失败: {e}")
            return []
    
    def collect_latest(self):
        """采集最新一期数据。
        
        返回:
            dict: {
                "issue_date": "2026-06",
                "issue_number": "",
                "data": [...],
                "source_url": "...",
            }
        """
        issues = self.fetch_issue_list()
        if not issues:
            print("[攀枝花] 未找到任何期刊")
            return None
        
        latest = issues[0]  # 第一条通常是最新的
        print(f"[攀枝花] 最新一期: {latest['title']} ({latest['date']})")
        
        data = self.fetch_issue_detail(latest['url'])
        
        return {
            "issue_date": latest['date'],
            "issue_number": "",
            "title": latest['title'],
            "data": data,
            "source_url": latest['url'],
        }


if __name__ == "__main__":
    collector = PanzhihuaCollector()
    print("=" * 50)
    print("  攀枝花市信息价采集测试")
    print("=" * 50)
    
    # 测试1：获取列表
    issues = collector.fetch_issue_list()
    print(f"\n找到 {len(issues)} 期:")
    for issue in issues[:5]:
        print(f"  {issue['date']} | {issue['title']}")
    
    # 测试2：采集最新一期
    print("\n--- 采集最新一期 ---")
    result = collector.collect_latest()
    if result:
        print(f"期号: {result['issue_date']}")
        print(f"数据量: {len(result['data'])} 条")
        if result['data']:
            print(f"前5条:")
            for item in result['data'][:5]:
                print(f"  {item}")
