# ============================================================
# 领材网 信息价 Excel 解析器
# 解析从领材网下载的信息价 .xls 文件（实际为 xlsx 格式）
# ============================================================

import os
import re
import openpyxl
from datetime import datetime


def parse_lingcai_excel(file_path):
    """解析领材网下载的信息价Excel文件。
    
    文件格式：
    - 单sheet "信息价"
    - 列: 序号, 价格类型, 材料名称, 规格型号, 单位, 除税价(元), 含税价(元), 
          期数名称, 期刊名称, 地区类型, 所属地区, 备注
    
    参数:
        file_path: Excel文件路径
    
    返回:
        dict: {
            "issue_date": "2026-06",     # 期刊日期
            "period_name": "...",         # 期数名称
            "data": [                     # 材料价格数据列表
                {
                    "material_name": "中砂",
                    "specification": "",
                    "unit": "m3",
                    "price": 100.0,
                    "price_with_tax": None,
                    "price_type": "信息价",
                    "region_type": "省属",
                    "sub_region": "宝兴县",
                    "remark": "",
                },
                ...
            ]
        }
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"文件不存在: {file_path}")
    
    # 领材网下载的.xls实际是xlsx格式，openpyxl按扩展名判断会报错
    # 解决方案：以read_only模式打开，先复制到临时.xlsx文件
    temp_path = file_path + ".xlsx"
    is_temp = False
    if file_path.endswith('.xls') and not os.path.exists(temp_path):
        import shutil
        shutil.copy2(file_path, temp_path)
        is_temp = True
        open_path = temp_path
    else:
        open_path = file_path
    
    try:
        wb = openpyxl.load_workbook(open_path, read_only=True, data_only=True)
        
        # 找到数据sheet（通常是第一个sheet，名为"信息价"）
        ws = None
        for name in wb.sheetnames:
            if '信息价' in name:
                ws = wb[name]
                break
        if ws is None:
            ws = wb[wb.sheetnames[0]]
        
        # 读取表头，确认列索引
        rows = ws.iter_rows(values_only=True)
        header = None
        data = []
        issue_date = None
        period_name = None
        
        for row in rows:
            row_list = list(row)
            
            # 第一行是表头
            if header is None:
                header = row_list
                col_map = _build_column_map(header)
                continue
            
            # 空行跳过
            if not any(row_list):
                continue
            
            # 提取数据
            item = _parse_row(row_list, col_map)
            if item and item.get("material_name"):
                data.append(item)
                
                # 从第一行数据提取期数信息
                if issue_date is None and item.get("period_name"):
                    period_name = item["period_name"]
                    issue_date = _extract_issue_date(period_name)
        
        wb.close()
        
        if issue_date is None:
            # 尝试从文件名提取
            issue_date = _extract_date_from_filename(file_path)
        
        return {
            "issue_date": issue_date,
            "period_name": period_name or "",
            "data": data,
            "total_count": len(data),
        }
        
    finally:
        # 清理临时文件
        if is_temp and os.path.exists(temp_path):
            os.remove(temp_path)


def _build_column_map(header):
    """根据表头建立列名到索引的映射"""
    col_map = {}
    if not header:
        return col_map
    
    keywords = {
        "序号": ["序号"],
        "price_type": ["价格类型"],
        "material_name": ["材料名称"],
        "specification": ["规格型号", "规格"],
        "unit": ["单位"],
        "price": ["除税价", "不含税"],
        "price_with_tax": ["含税价"],
        "period_name": ["期数名称"],
        "journal_name": ["期刊名称"],
        "region_type": ["地区类型"],
        "sub_region": ["所属地区", "地区"],
        "remark": ["备注"],
    }
    
    for i, cell in enumerate(header):
        cell_str = str(cell).strip() if cell else ""
        for key, patterns in keywords.items():
            for pattern in patterns:
                if pattern in cell_str:
                    col_map[key] = i
                    break
    
    return col_map


def _parse_row(row, col_map):
    """解析一行数据为字典"""
    def get_val(key, default=None):
        idx = col_map.get(key)
        if idx is None or idx >= len(row):
            return default
        val = row[idx]
        if val is None or (isinstance(val, str) and val.strip() == ""):
            return default
        return val
    
    # 价格转换
    price = _to_float(get_val("price"))
    price_with_tax = _to_float(get_val("price_with_tax"))
    
    return {
        "material_name": str(get_val("material_name", "")).strip(),
        "specification": str(get_val("specification", "")).strip(),
        "unit": str(get_val("unit", "")).strip(),
        "price": price,
        "price_with_tax": price_with_tax,
        "price_type": str(get_val("price_type", "")).strip(),
        "region_type": str(get_val("region_type", "")).strip(),
        "sub_region": str(get_val("sub_region", "")).strip(),
        "period_name": str(get_val("period_name", "")).strip(),
        "remark": str(get_val("remark", "")).strip(),
    }


def _to_float(val):
    """将值转换为浮点数"""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    try:
        s = str(val).strip()
        if s == "" or s == "-":
            return None
        return float(s)
    except (ValueError, TypeError):
        return None


def _extract_issue_date(period_name):
    """从期数名称中提取日期。
    
    示例：
    - "四川省2026年6月信息价表" → "2026-06"
    - "成都市2026年7月信息价表" → "2026-07"
    """
    if not period_name:
        return None
    
    match = re.search(r'(\d{4})年(\d{1,2})月', period_name)
    if match:
        year = int(match.group(1))
        month = int(match.group(2))
        return f"{year}-{month:02d}"
    
    return None


def _extract_date_from_filename(file_path):
    """从文件名中提取日期"""
    basename = os.path.basename(file_path)
    match = re.search(r'(\d{4})年(\d{1,2})月', basename)
    if match:
        year = int(match.group(1))
        month = int(match.group(2))
        return f"{year}-{month:02d}"
    return None


if __name__ == "__main__":
    # 测试解析
    test_file = "/app/data/所有对话/主对话/browser/screenshots/lingcai/downloads/四川省2026年6月信息价表_20260814111503.xls"
    if os.path.exists(test_file):
        result = parse_lingcai_excel(test_file)
        print(f"期数: {result['issue_date']}")
        print(f"期数名称: {result['period_name']}")
        print(f"数据量: {result['total_count']} 条")
        print()
        # 显示前10条
        for i, item in enumerate(result['data'][:10]):
            print(f"  {i+1}. {item['material_name']} | {item['specification']} | "
                  f"{item['unit']} | 除税:{item['price']} | 含税:{item['price_with_tax']} | "
                  f"{item['region_type']}/{item['sub_region']}")
        
        # 统计各地区数据量
        regions = {}
        for item in result['data']:
            key = f"{item['region_type']}-{item['sub_region']}"
            regions[key] = regions.get(key, 0) + 1
        print(f"\n地区分布 ({len(regions)} 个地区):")
        for region, count in sorted(regions.items()):
            print(f"  {region}: {count} 条")
    else:
        print(f"测试文件不存在: {test_file}")
