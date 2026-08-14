# ============================================================
# 数据库操作模块
# 功能：SQLite 数据库的初始化、读写、变化检测
# ============================================================

import os
import sqlite3
import hashlib
import json
from datetime import datetime

from config import DB_PATH


def ensure_dirs():
    """确保数据目录存在"""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)


def get_connection():
    """获取数据库连接"""
    ensure_dirs()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_database():
    """初始化数据库（创建表结构）"""
    schema_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")
    conn = get_connection()
    
    with open(schema_path, 'r', encoding='utf-8') as f:
        conn.executescript(f.read())
    
    conn.commit()
    conn.close()
    print("[数据库] 初始化完成")


def init_cities(city_sources):
    """初始化市州信息到数据库"""
    conn = get_connection()
    for city_name, info in city_sources.items():
        try:
            conn.execute(
                "INSERT OR IGNORE INTO cities (name, source_url, source_format, publish_frequency) "
                "VALUES (?, ?, ?, ?)",
                (city_name, info.get("url", ""), info.get("format", ""), info.get("frequency", "monthly"))
            )
        except Exception as e:
            print(f"[数据库] 初始化 {city_name} 失败: {e}")
    conn.commit()
    conn.close()


def compute_data_hash(data_list):
    """计算数据列表的hash值，用于判断是否有变化。
    
    data_list: 包含字典的列表，每个字典代表一条材料价格记录
    返回: hash字符串
    """
    # 按材料名称排序，确保顺序一致
    sorted_data = sorted(data_list, key=lambda x: x.get("material_name", ""))
    json_str = json.dumps(sorted_data, ensure_ascii=False, sort_keys=True)
    return hashlib.md5(json_str.encode('utf-8')).hexdigest()


def check_and_store_issue(city_id, issue_date, issue_number, data_list, source_url="", file_format="web"):
    """检查并存储一期数据。对比上一期，有变化才入库。
    
    参数:
        city_id: 市州ID
        issue_date: 期刊日期，如"2026-06"
        issue_number: 期号
        data_list: 材料价格数据列表
        source_url: 数据来源URL
        file_format: 数据格式
    
    返回:
        dict: {
            "stored": bool,       # 是否存入了新数据
            "changes": list,      # 变化列表
            "message": str,       # 描述信息
        }
    """
    conn = get_connection()
    data_hash = compute_data_hash(data_list)
    
    # 检查这一期是否已经存在
    existing = conn.execute(
        "SELECT id, hash_value FROM issues WHERE city_id = ? AND issue_date = ?",
        (city_id, issue_date)
    ).fetchone()
    
    changes = []
    
    if existing:
        # 已存在，对比hash
        if existing["hash_value"] == data_hash:
            conn.close()
            return {
                "stored": False,
                "changes": [],
                "message": f"{issue_date} 期数据无变化，跳过"
            }
        else:
            # 数据有变化，更新
            issue_id = existing["id"]
            changes = _detect_changes(conn, issue_id, data_list)
            
            conn.execute("UPDATE issues SET hash_value = ?, crawl_time = ?, material_count = ? WHERE id = ?",
                         (data_hash, datetime.now().isoformat(), len(data_list), issue_id))
            
            # 删除旧数据，插入新数据
            conn.execute("DELETE FROM prices WHERE issue_id = ?", (issue_id,))
            _insert_prices(conn, issue_id, data_list)
            
            # 记录变化日志
            for change in changes:
                conn.execute(
                    "INSERT INTO change_log (issue_id, change_type, material_name, old_value, new_value) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (issue_id, change["type"], change.get("material_name", ""),
                     change.get("old_value", ""), change.get("new_value", ""))
                )
            
            conn.commit()
            conn.close()
            return {
                "stored": True,
                "changes": changes,
                "message": f"{issue_date} 期数据有 {len(changes)} 处变化，已更新"
            }
    else:
        # 新期刊，直接入库
        # 先把同城市的其他期刊标记为非最新
        conn.execute("UPDATE issues SET is_latest = 0 WHERE city_id = ?", (city_id,))
        
        cursor = conn.execute(
            "INSERT INTO issues (city_id, issue_date, issue_number, source_url, file_format, "
            "crawl_time, material_count, is_latest, hash_value) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)",
            (city_id, issue_date, issue_number, source_url, file_format,
             datetime.now().isoformat(), len(data_list), data_hash)
        )
        issue_id = cursor.lastrowid
        
        _insert_prices(conn, issue_id, data_list)
        
        # 记录变化日志
        conn.execute(
            "INSERT INTO change_log (issue_id, change_type, material_name, old_value, new_value) "
            "VALUES (?, 'new_issue', NULL, NULL, ?)",
            (issue_id, f"新增 {len(data_list)} 条记录")
        )
        
        # 更新城市的最新检查时间和最新期号
        conn.execute(
            "UPDATE cities SET last_check_time = ?, last_issue_date = ? WHERE id = ?",
            (datetime.now().isoformat(), issue_date, city_id)
        )
        
        conn.commit()
        conn.close()
        return {
            "stored": True,
            "changes": [{"type": "new_issue", "material_name": f"共 {len(data_list)} 条材料"}],
            "message": f"{issue_date} 期新数据已入库，共 {len(data_list)} 条记录"
        }


def _detect_changes(conn, issue_id, new_data_list):
    """对比新旧数据的差异"""
    changes = []
    
    # 获取旧数据
    old_prices = conn.execute(
        "SELECT material_name, specification, unit, price, price_with_tax FROM prices WHERE issue_id = ?",
        (issue_id,)
    ).fetchall()
    
    old_dict = {}
    for row in old_prices:
        key = f"{row['material_name']}|{row['specification'] or ''}"
        old_dict[key] = row
    
    new_dict = {}
    for item in new_data_list:
        key = f"{item.get('material_name', '')}|{item.get('specification', '')}"
        new_dict[key] = item
    
    # 检查新增和变化的
    for key, new_item in new_dict.items():
        if key not in old_dict:
            changes.append({
                "type": "material_added",
                "material_name": new_item.get("material_name", ""),
                "new_value": str(new_item.get("price", ""))
            })
        else:
            old_item = old_dict[key]
            old_price = old_item["price"]
            new_price = new_item.get("price")
            if old_price != new_price:
                changes.append({
                    "type": "price_changed",
                    "material_name": new_item.get("material_name", ""),
                    "old_value": str(old_price),
                    "new_value": str(new_price)
                })
    
    # 检查删除的
    for key, old_item in old_dict.items():
        if key not in new_dict:
            changes.append({
                "type": "material_removed",
                "material_name": old_item["material_name"],
                "old_value": str(old_item["price"])
            })
    
    return changes


def _insert_prices(conn, issue_id, data_list):
    """批量插入材料价格数据"""
    for item in data_list:
        conn.execute(
            "INSERT INTO prices (issue_id, category_id, material_name, specification, unit, "
            "price, price_with_tax, price_type, sub_region, remark) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (issue_id, item.get("category_id"),
             item.get("material_name", ""),
             item.get("specification", ""),
             item.get("unit", ""),
             item.get("price"),
             item.get("price_with_tax"),
             item.get("price_type", "不含税"),
             item.get("sub_region", ""),
             item.get("remark", ""))
        )


def get_latest_issue(city_id):
    """获取某个市州的最新一期数据"""
    conn = get_connection()
    issue = conn.execute(
        "SELECT * FROM issues WHERE city_id = ? AND is_latest = 1",
        (city_id,)
    ).fetchone()
    conn.close()
    return issue


def get_prices_by_issue(issue_id, material_name=None, category_name=None):
    """查询某一期数据中的材料价格"""
    conn = get_connection()
    
    query = "SELECT p.*, c.name as category_name FROM prices p LEFT JOIN categories c ON p.category_id = c.id WHERE p.issue_id = ?"
    params = [issue_id]
    
    if material_name:
        query += " AND p.material_name LIKE ?"
        params.append(f"%{material_name}%")
    
    if category_name:
        query += " AND c.name LIKE ?"
        params.append(f"%{category_name}%")
    
    query += " ORDER BY c.name, p.material_name"
    
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def export_to_excel(city_id, output_path=None):
    """导出某个市州的所有数据到Excel"""
    import openpyxl
    
    conn = get_connection()
    city = conn.execute("SELECT name FROM cities WHERE id = ?", (city_id,)).fetchone()
    
    issues = conn.execute(
        "SELECT * FROM issues WHERE city_id = ? ORDER BY issue_date DESC",
        (city_id,)
    ).fetchall()
    
    if not output_path:
        output_path = os.path.join(os.path.dirname(DB_PATH), f"{city['name']}_信息价汇总.xlsx")
    
    wb = openpyxl.Workbook()
    
    for issue in issues:
        ws = wb.create_sheet(title=f"{issue['issue_date']}")
        
        # 表头
        ws.append(["材料名称", "规格型号", "单位", "信息价(不含税)", "信息价(含税)", "价格类型", "备注"])
        
        # 数据
        prices = conn.execute(
            "SELECT * FROM prices WHERE issue_id = ? ORDER BY material_name",
            (issue["id"],)
        ).fetchall()
        
        for p in prices:
            ws.append([p["material_name"], p["specification"], p["unit"],
                       p["price"], p["price_with_tax"], p["price_type"], p["remark"]])
    
    # 删除默认空sheet
    if "Sheet" in wb.sheetnames:
        del wb["Sheet"]
    
    wb.save(output_path)
    conn.close()
    print(f"[导出] {city['name']} 信息价已导出到: {output_path}")
    return output_path


def get_all_cities_status():
    """获取所有市州的采集状态"""
    conn = get_connection()
    rows = conn.execute("""
        SELECT c.name, c.source_url, c.source_format, c.last_check_time, 
               c.last_issue_date,
               (SELECT COUNT(*) FROM issues i WHERE i.city_id = c.id) as total_issues
        FROM cities c ORDER BY c.name
    """).fetchall()
    conn.close()
    return [dict(row) for row in rows]


if __name__ == "__main__":
    from config import CITY_SOURCES
    
    init_database()
    init_cities(CITY_SOURCES)
    print("[数据库] 表结构和初始数据创建完成")
    
    # 打印所有市州状态
    status = get_all_cities_status()
    print(f"\n{'='*60}")
    print(f"  四川省信息价采集系统 - 市州状态")
    print(f"{'='*60}")
    for s in status:
        url_status = "✓" if s["source_url"] else "✗ 待配置"
        print(f"  {s['name']:8s} | 来源: {url_status:8s} | "
              f"格式: {s['source_format'] or '未知':6s} | "
              f"已采集: {s['total_issues']} 期 | "
              f"最新: {s['last_issue_date'] or '无'}")
