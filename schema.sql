-- ============================================================
-- 四川省建设工程信息价本地数据库 V2
-- 产品级架构：采集 + 查询 + 分析 + 收藏 + 导出
-- ============================================================

-- 市州信息表
CREATE TABLE IF NOT EXISTS cities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    code TEXT,
    source_url TEXT,
    source_format TEXT,
    publish_frequency TEXT DEFAULT 'monthly',
    last_check_time TEXT,
    last_issue_date TEXT
);

-- 信息价期刊表
CREATE TABLE IF NOT EXISTS issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id INTEGER NOT NULL,
    issue_date TEXT NOT NULL,
    issue_number TEXT,
    source_url TEXT,
    file_format TEXT,
    crawl_time TEXT,
    material_count INTEGER DEFAULT 0,
    is_latest INTEGER DEFAULT 0,
    hash_value TEXT,
    UNIQUE(city_id, issue_date)
);

-- 材料分类表
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    parent_id INTEGER,
    code TEXT,
    UNIQUE(name, parent_id)
);

-- 材料信息价主表
CREATE TABLE IF NOT EXISTS prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    issue_id INTEGER NOT NULL,
    category_id INTEGER,
    material_name TEXT NOT NULL,
    specification TEXT,
    unit TEXT,
    price REAL,
    price_with_tax REAL,
    price_type TEXT DEFAULT '不含税',
    sub_region TEXT DEFAULT '',
    remark TEXT,
    hash_value TEXT
);

-- 变化记录表
CREATE TABLE IF NOT EXISTS change_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    issue_id INTEGER NOT NULL,
    change_type TEXT NOT NULL,
    material_name TEXT,
    old_value TEXT,
    new_value TEXT,
    change_time TEXT DEFAULT (datetime('now', 'localtime'))
);

-- ============================================================
-- V2 新增表
-- ============================================================

-- 收藏材料表
CREATE TABLE IF NOT EXISTS favorites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    material_name TEXT NOT NULL,
    specification TEXT DEFAULT '',
    city_name TEXT DEFAULT '',
    folder_name TEXT DEFAULT '默认分组',
    note TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now', 'localtime')),
    UNIQUE(material_name, specification, city_name, folder_name)
);

-- 自定义价目表
CREATE TABLE IF NOT EXISTS price_lists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT DEFAULT (datetime('now', 'localtime'))
);

-- 价目表明细
CREATE TABLE IF NOT EXISTS price_list_items (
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
);

-- 索引
CREATE INDEX IF NOT EXISTS idx_prices_issue ON prices(issue_id);
CREATE INDEX IF NOT EXISTS idx_prices_material ON prices(material_name);
CREATE INDEX IF NOT EXISTS idx_prices_category ON prices(category_id);
CREATE INDEX IF NOT EXISTS idx_prices_spec ON prices(specification);
CREATE INDEX IF NOT EXISTS idx_issues_city ON issues(city_id);
CREATE INDEX IF NOT EXISTS idx_issues_latest ON issues(is_latest);
CREATE INDEX IF NOT EXISTS idx_prices_sub_region ON prices(sub_region);
