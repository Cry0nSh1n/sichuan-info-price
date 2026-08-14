# ============================================================
# 数据库迁移脚本 V1 → V2
# 为现有数据库添加新表和新字段
# ============================================================

import sqlite3
import os
import sys

def migrate(db_path=None):
    if db_path is None:
        db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "sichuan_info_price.db")
    
    if not os.path.exists(db_path):
        print(f"数据库不存在: {db_path}，跳过迁移")
        return False
    
    print(f"迁移数据库: {db_path}")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    
    # 获取已有表
    tables = [r['name'] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()]
    
    changes = 0
    
    # 1. 添加 prices 表的 sub_region 列
    if 'prices' in tables:
        cols = [r['name'] for r in conn.execute("PRAGMA table_info(prices)").fetchall()]
        if 'sub_region' not in cols:
            conn.execute("ALTER TABLE prices ADD COLUMN sub_region TEXT DEFAULT ''")
            print("  + prices.sub_region")
            changes += 1
    
    # 2. 创建 favorites 表
    if 'favorites' not in tables:
        conn.execute("""
            CREATE TABLE favorites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                material_name TEXT NOT NULL,
                specification TEXT DEFAULT '',
                city_name TEXT DEFAULT '',
                folder_name TEXT DEFAULT '默认分组',
                note TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now', 'localtime')),
                UNIQUE(material_name, specification, city_name, folder_name)
            )
        """)
        print("  + favorites 表")
        changes += 1
    
    # 3. 创建 price_lists 表
    if 'price_lists' not in tables:
        conn.execute("""
            CREATE TABLE price_lists (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                description TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
        """)
        print("  + price_lists 表")
        changes += 1
    
    # 4. 创建 price_list_items 表
    if 'price_list_items' not in tables:
        conn.execute("""
            CREATE TABLE price_list_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                list_id INTEGER NOT NULL,
                material_name TEXT NOT NULL,
                specification TEXT DEFAULT '',
                unit TEXT DEFAULT '',
                unit_price REAL,
                unit_price_with_tax REAL,
                city_name TEXT DEFAULT '',
                issue_date TEXT DEFAULT '',
                transport_fee REAL DEFAULT 0,
                purchase_fee REAL DEFAULT 0,
                remark TEXT DEFAULT '',
                FOREIGN KEY (list_id) REFERENCES price_lists(id) ON DELETE CASCADE
            )
        """)
        print("  + price_list_items 表")
        changes += 1
    
    # 5. 添加索引
    try:
        conn.execute("CREATE INDEX IF NOT EXISTS idx_prices_spec ON prices(specification)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_prices_sub_region ON prices(sub_region)")
        changes += 1
    except:
        pass
    
    conn.commit()
    conn.close()
    
    if changes:
        print(f"迁移完成，共 {changes} 项变更")
    else:
        print("数据库已是最新版本，无需迁移")
    
    return changes > 0


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else None
    migrate(path)
