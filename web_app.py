# ============================================================
# 四川省信息价查询系统 V2 - Web后端
# 技术栈：Flask + SQLite + ECharts
# ============================================================

import os
import sys
import json
import io
from datetime import datetime
from flask import Flask, render_template, jsonify, request, send_file
from database import (
    init_database, init_cities, get_connection,
    get_all_cities_status, get_latest_issue, get_prices_by_issue,
    export_to_excel, check_and_store_issue
)
from collectors import get_collector, get_all_available_cities
from config import CITY_SOURCES

app = Flask(__name__)
app.config['JSON_AS_ASCII'] = False


# ============================================================
# 页面路由
# ============================================================

@app.route('/')
def index():
    return render_template('index.html')


# ============================================================
# 基础API
# ============================================================

@app.route('/api/cities')
def api_cities():
    """获取所有市州列表及状态"""
    conn = get_connection()
    rows = conn.execute('''
        SELECT c.id, c.name, c.source_url, c.source_format, 
               c.last_check_time, c.last_issue_date,
               COALESCE(SUM(i.material_count), 0) as total_records
        FROM cities c
        LEFT JOIN issues i ON i.city_id = c.id
        GROUP BY c.id
        ORDER BY c.name
    ''').fetchall()
    conn.close()
    return jsonify({"cities": [dict(r) for r in rows]})


@app.route('/api/issues/<int:city_id>')
def api_issues(city_id):
    """获取某市州的所有期刊列表"""
    conn = get_connection()
    issues = conn.execute(
        "SELECT id, issue_date, issue_number, material_count, is_latest, crawl_time "
        "FROM issues WHERE city_id = ? ORDER BY issue_date DESC",
        (city_id,)
    ).fetchall()
    conn.close()
    return jsonify({"issues": [dict(row) for row in issues]})


@app.route('/api/prices/<int:issue_id>')
def api_prices(issue_id):
    """获取某期数据（支持搜索和分页）"""
    material = request.args.get('keyword', '')
    mode = request.args.get('mode', 'fuzzy')
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 50))
    offset = (page - 1) * per_page
    
    conn = get_connection()
    
    base_query = """
        SELECT p.id, p.material_name, p.specification, p.unit, 
               p.price, p.price_with_tax, p.price_type, p.remark,
               c.name as category_name
        FROM prices p 
        LEFT JOIN categories c ON p.category_id = c.id 
        WHERE p.issue_id = ?
    """
    params = [issue_id]
    
    if material:
        if mode == 'exact':
            base_query += " AND p.material_name = ?"
        else:
            base_query += " AND p.material_name LIKE ?"
        params.append(f"%{material}%")
    
    # 总数
    count_query = f"SELECT COUNT(*) as cnt FROM ({base_query}) t"
    total = conn.execute(count_query, params).fetchone()['cnt']
    
    # 分页数据
    query = base_query + " ORDER BY p.material_name LIMIT ? OFFSET ?"
    params.extend([per_page, offset])
    rows = conn.execute(query, params).fetchall()
    
    issue = conn.execute(
        "SELECT issue_date, issue_number FROM issues WHERE id = ?", (issue_id,)
    ).fetchone()
    
    city = conn.execute(
        "SELECT c2.name FROM issues i JOIN cities c2 ON i.city_id = c2.id WHERE i.id = ?",
        (issue_id,)
    ).fetchone()
    
    conn.close()
    
    return jsonify({
        "issue": dict(issue) if issue else None,
        "city": dict(city) if city else None,
        "total": total,
        "page": page,
        "per_page": per_page,
        "prices": [dict(row) for row in rows]
    })


# ============================================================
# 核心：智能搜索API（跨市州、跨期刊）
# ============================================================

@app.route('/api/search')
def api_search():
    """全局搜索：跨所有市州最新期刊搜索材料"""
    keyword = request.args.get('keyword', '').strip()
    mode = request.args.get('mode', 'fuzzy')
    city_id = request.args.get('city_id', '')
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 50))
    offset = (page - 1) * per_page
    sort = request.args.get('sort', 'name')  # name / price_asc / price_desc / update_time
    
    if not keyword:
        return jsonify({"total": 0, "results": [], "page": page})
    
    conn = get_connection()
    
    # 搜索最新期刊中的数据
    base_where = ["i.is_latest = 1"]
    params = []
    
    if city_id:
        base_where.append("i.city_id = ?")
        params.append(int(city_id))
    
    if keyword:
        if mode == 'exact':
            base_where.append("p.material_name = ?")
        else:
            base_where.append("p.material_name LIKE ?")
        params.append(f"%{keyword}%")
    
    where_clause = " AND ".join(base_where)
    
    # 排序
    order_map = {
        'name': 'p.material_name, c.name',
        'price_asc': 'p.price_with_tax ASC',
        'price_desc': 'p.price_with_tax DESC',
        'update_time': 'i.issue_date DESC, c.name',
    }
    order = order_map.get(sort, 'p.material_name, c.name')
    
    # 总数
    count_sql = f"""
        SELECT COUNT(*) as cnt FROM prices p
        JOIN issues i ON p.issue_id = i.id
        JOIN cities c ON i.city_id = c.id
        WHERE {where_clause}
    """
    total = conn.execute(count_sql, params).fetchone()['cnt']
    
    # 分页数据
    data_sql = f"""
        SELECT p.id, p.material_name, p.specification, p.unit, 
               p.price, p.price_with_tax, p.price_type, p.remark,
               i.issue_date, c.name as city_name, c.id as city_id, 
               i.id as issue_id
        FROM prices p
        JOIN issues i ON p.issue_id = i.id
        JOIN cities c ON i.city_id = c.id
        WHERE {where_clause}
        ORDER BY {order}
        LIMIT ? OFFSET ?
    """
    rows = conn.execute(data_sql, params + [per_page, offset]).fetchall()
    conn.close()
    
    return jsonify({
        "total": total,
        "page": page,
        "per_page": per_page,
        "results": [dict(r) for r in rows]
    })


# ============================================================
# 材料详情（含历史价格走势）
# ============================================================

@app.route('/api/material/detail')
def api_material_detail():
    """获取某材料的详细信息和历史价格走势"""
    name = request.args.get('name', '')
    spec = request.args.get('spec', '')
    city_id = request.args.get('city_id', '')
    months = int(request.args.get('months', 12))
    
    if not name:
        return jsonify({"error": "缺少材料名称"}), 400
    
    conn = get_connection()
    
    # 获取当前价格（最新期刊）
    current_sql = """
        SELECT p.id, p.material_name, p.specification, p.unit, 
               p.price, p.price_with_tax, p.price_type, p.remark,
               i.issue_date, c.name as city_name, c.id as city_id
        FROM prices p
        JOIN issues i ON p.issue_id = i.id
        JOIN cities c ON i.city_id = c.id
        WHERE p.material_name = ? AND i.is_latest = 1
    """
    params = [name]
    
    if spec:
        current_sql += " AND p.specification = ?"
        params.append(spec)
    if city_id:
        current_sql += " AND c.id = ?"
        params.append(int(city_id))
    
    current = conn.execute(current_sql, params).fetchall()
    
    # 获取历史价格趋势（按月，多地区）
    history_sql = """
        SELECT p.material_name, p.specification, p.unit,
               p.price, p.price_with_tax, p.price_type,
               i.issue_date, c.name as city_name, c.id as city_id
        FROM prices p
        JOIN issues i ON p.issue_id = i.id
        JOIN cities c ON i.city_id = c.id
        WHERE p.material_name = ?
    """
    hist_params = [name]
    
    if spec:
        history_sql += " AND p.specification = ?"
        hist_params.append(spec)
    if city_id:
        history_sql += " AND c.id = ?"
        hist_params.append(int(city_id))
    
    history_sql += " ORDER BY i.issue_date DESC LIMIT 500"
    
    history_rows = conn.execute(history_sql, hist_params).fetchall()
    conn.close()
    
    # 按城市+月份组织历史数据
    trend = {}
    for row in history_rows:
        city = row['city_name']
        date = row['issue_date']
        if city not in trend:
            trend[city] = []
        trend[city].append({
            "date": date,
            "price": row['price'],
            "price_with_tax": row['price_with_tax'],
            "unit": row['unit'],
        })
    
    # 计算涨跌幅
    changes = []
    for city, records in trend.items():
        records_sorted = sorted(records, key=lambda x: x['date'])
        for i in range(1, len(records_sorted)):
            prev = records_sorted[i-1]['price_with_tax'] or 0
            curr = records_sorted[i]['price_with_tax'] or 0
            if prev > 0:
                pct = round((curr - prev) / prev * 100, 2)
                changes.append({
                    "date": records_sorted[i]['date'],
                    "city": city,
                    "change_pct": pct,
                    "old_price": prev,
                    "new_price": curr,
                })
    
    return jsonify({
        "name": name,
        "spec": spec,
        "current": [dict(r) for r in current],
        "trend": trend,
        "changes": sorted(changes, key=lambda x: x['date'], reverse=True)[:20],
    })


# ============================================================
# 价格对比分析
# ============================================================

@app.route('/api/compare')
def api_compare():
    """多地区横向价格对比"""
    materials = request.args.get('materials', '')  # 逗号分隔的材料名
    city_ids = request.args.get('city_ids', '')     # 逗号分隔的城市ID
    issue_date = request.args.get('issue_date', '') # 指定期份
    
    if not materials:
        return jsonify({"error": "请指定对比材料"}), 400
    
    material_list = [m.strip() for m in materials.split(',') if m.strip()]
    
    conn = get_connection()
    
    # 获取最新数据
    city_filter = ""
    params = []
    if city_ids:
        id_list = [int(x) for x in city_ids.split(',') if x.strip()]
        placeholders = ','.join(['?' for _ in id_list])
        city_filter = f"AND c.id IN ({placeholders})"
        params.extend(id_list)
    
    date_filter = ""
    if issue_date:
        date_filter = "AND i.issue_date = ?"
        params.append(issue_date)
    else:
        date_filter = "AND i.is_latest = 1"
    
    results = []
    for mat in material_list:
        sql = f"""
            SELECT p.material_name, p.specification, p.unit,
                   p.price, p.price_with_tax, p.price_type,
                   c.name as city_name, c.id as city_id,
                   i.issue_date
            FROM prices p
            JOIN issues i ON p.issue_id = i.id
            JOIN cities c ON i.city_id = c.id
            WHERE p.material_name = ? {city_filter} {date_filter}
            ORDER BY p.price_with_tax DESC
        """
        rows = conn.execute(sql, [mat] + params).fetchall()
        results.append({
            "material": mat,
            "data": [dict(r) for r in rows]
        })
    
    conn.close()
    return jsonify({"compare": results})


# ============================================================
# 价格指数看板
# ============================================================

@app.route('/api/dashboard')
def api_dashboard():
    """首页数据概览"""
    conn = get_connection()
    
    # 总数据量
    total_records = conn.execute("SELECT COUNT(*) as cnt FROM prices").fetchone()['cnt']
    total_cities = conn.execute("SELECT COUNT(*) as cnt FROM cities").fetchone()['cnt']
    total_issues = conn.execute("SELECT COUNT(*) as cnt FROM issues").fetchone()['cnt']
    
    # 各市州最新数据
    city_stats = conn.execute('''
        SELECT c.name, c.id, i.issue_date, i.material_count, i.is_latest
        FROM cities c
        LEFT JOIN issues i ON i.city_id = c.id AND i.is_latest = 1
        ORDER BY c.name
    ''').fetchall()
    
    # 最近更新的期刊
    recent_issues = conn.execute('''
        SELECT c.name as city_name, i.issue_date, i.material_count, i.crawl_time
        FROM issues i
        JOIN cities c ON i.city_id = c.id
        ORDER BY i.crawl_time DESC
        LIMIT 10
    ''').fetchall()
    
    # 常用材料（按出现频次）
    hot_materials = conn.execute('''
        SELECT p.material_name, COUNT(*) as freq
        FROM prices p
        JOIN issues i ON p.issue_id = i.id
        WHERE i.is_latest = 1
        GROUP BY p.material_name
        ORDER BY freq DESC
        LIMIT 20
    ''').fetchall()
    
    conn.close()
    
    return jsonify({
        "total_records": total_records,
        "total_cities": total_cities,
        "total_issues": total_issues,
        "city_stats": [dict(r) for r in city_stats],
        "recent_issues": [dict(r) for r in recent_issues],
        "hot_materials": [dict(r) for r in hot_materials],
    })


# ============================================================
# 价格走势（单材料多地区折线图数据）
# ============================================================

@app.route('/api/trend')
def api_trend():
    """获取材料价格趋势数据"""
    name = request.args.get('name', '')
    months = int(request.args.get('months', 12))
    
    if not name:
        return jsonify({"error": "缺少材料名称"}), 400
    
    conn = get_connection()
    
    rows = conn.execute('''
        SELECT p.material_name, p.specification, p.price, p.price_with_tax,
               i.issue_date, c.name as city_name
        FROM prices p
        JOIN issues i ON p.issue_id = i.id
        JOIN cities c ON i.city_id = c.id
        WHERE p.material_name = ?
        ORDER BY i.issue_date ASC
    ''', (name,)).fetchall()
    conn.close()
    
    # 按城市组织
    trend_data = {}
    for r in rows:
        city = r['city_name']
        if city not in trend_data:
            trend_data[city] = []
        trend_data[city].append({
            "date": r['issue_date'],
            "price": r['price'],
            "price_with_tax": r['price_with_tax'],
        })
    
    return jsonify({"name": name, "trend": trend_data})


# ============================================================
# 涨跌榜
# ============================================================

@app.route('/api/price-changes')
def api_price_changes():
    """价格涨跌榜"""
    city_id = request.args.get('city_id', '')
    limit = int(request.args.get('limit', 20))
    
    conn = get_connection()
    
    # 找最近两期数据
    if city_id:
        issues = conn.execute(
            "SELECT id, issue_date FROM issues WHERE city_id = ? ORDER BY issue_date DESC LIMIT 2",
            (city_id,)
        ).fetchall()
    else:
        # 用成都的数据作为示例
        city_row = conn.execute("SELECT id FROM cities WHERE name = '成都市'").fetchone()
        if city_row:
            issues = conn.execute(
                "SELECT id, issue_date FROM issues WHERE city_id = ? ORDER BY issue_date DESC LIMIT 2",
                (city_row['id'],)
            ).fetchall()
        else:
            conn.close()
            return jsonify({"changes": []})
    
    if len(issues) < 2:
        conn.close()
        return jsonify({"changes": [], "message": "历史数据不足，需要至少2期数据"})
    
    current_id = issues[0]['id']
    prev_id = issues[1]['id']
    
    # 对比两期数据
    changes_sql = '''
        SELECT curr.material_name, curr.specification, curr.unit,
               curr.price_with_tax as current_price,
               prev.price_with_tax as prev_price,
               ROUND((curr.price_with_tax - prev.price_with_tax) / 
                     NULLIF(prev.price_with_tax, 0) * 100, 2) as change_pct
        FROM prices curr
        JOIN prices prev ON curr.material_name = prev.material_name 
                         AND COALESCE(curr.specification, '') = COALESCE(prev.specification, '')
        WHERE curr.issue_id = ? AND prev.issue_id = ?
          AND curr.price_with_tax IS NOT NULL 
          AND prev.price_with_tax IS NOT NULL
          AND prev.price_with_tax != 0
        ORDER BY ABS(change_pct) DESC
        LIMIT ?
    '''
    
    changes = conn.execute(changes_sql, (current_id, prev_id, limit)).fetchall()
    conn.close()
    
    return jsonify({
        "current_period": issues[0]['issue_date'],
        "prev_period": issues[1]['issue_date'],
        "changes": [dict(r) for r in changes],
    })


# ============================================================
# 收藏功能
# ============================================================

@app.route('/api/favorites', methods=['GET'])
def api_get_favorites():
    conn = get_connection()
    rows = conn.execute("SELECT * FROM favorites ORDER BY folder_name, material_name").fetchall()
    conn.close()
    return jsonify({"favorites": [dict(r) for r in rows]})


@app.route('/api/favorites', methods=['POST'])
def api_add_favorite():
    data = request.json
    conn = get_connection()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO favorites (material_name, specification, city_name, folder_name, note) "
            "VALUES (?, ?, ?, ?, ?)",
            (data['material_name'], data.get('specification', ''), 
             data.get('city_name', ''), data.get('folder_name', '默认分组'),
             data.get('note', ''))
        )
        conn.commit()
        conn.close()
        return jsonify({"success": True})
    except Exception as e:
        conn.close()
        return jsonify({"error": str(e)}), 500


@app.route('/api/favorites/<int:fid>', methods=['DELETE'])
def api_delete_favorite(fid):
    conn = get_connection()
    conn.execute("DELETE FROM favorites WHERE id = ?", (fid,))
    conn.commit()
    conn.close()
    return jsonify({"success": True})


# ============================================================
# 自定义价目表
# ============================================================

@app.route('/api/price-lists', methods=['GET'])
def api_get_price_lists():
    conn = get_connection()
    rows = conn.execute("SELECT * FROM price_lists ORDER BY updated_at DESC").fetchall()
    result = []
    for r in rows:
        items_count = conn.execute(
            "SELECT COUNT(*) as cnt FROM price_list_items WHERE list_id = ?", (r['id'],)
        ).fetchone()['cnt']
        d = dict(r)
        d['items_count'] = items_count
        result.append(d)
    conn.close()
    return jsonify({"lists": result})


@app.route('/api/price-lists', methods=['POST'])
def api_create_price_list():
    data = request.json
    conn = get_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO price_lists (name, description) VALUES (?, ?)",
            (data['name'], data.get('description', ''))
        )
        conn.commit()
        list_id = cursor.lastrowid
        conn.close()
        return jsonify({"success": True, "id": list_id})
    except Exception as e:
        conn.close()
        return jsonify({"error": str(e)}), 500


@app.route('/api/price-lists/<int:list_id>', methods=['GET'])
def api_get_price_list_items(list_id):
    conn = get_connection()
    items = conn.execute(
        "SELECT * FROM price_list_items WHERE list_id = ? ORDER BY material_name",
        (list_id,)
    ).fetchall()
    lst = conn.execute("SELECT * FROM price_lists WHERE id = ?", (list_id,)).fetchone()
    conn.close()
    return jsonify({"list": dict(lst) if lst else None, "items": [dict(r) for r in items]})


@app.route('/api/price-lists/<int:list_id>/items', methods=['POST'])
def api_add_price_list_item(list_id):
    data = request.json
    conn = get_connection()
    conn.execute(
        "INSERT INTO price_list_items (list_id, material_name, specification, unit, "
        "unit_price, unit_price_with_tax, city_name, issue_date, transport_fee, "
        "purchase_fee, remark) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (list_id, data['material_name'], data.get('specification', ''),
         data.get('unit', ''), data.get('unit_price'), data.get('unit_price_with_tax'),
         data.get('city_name', ''), data.get('issue_date', ''),
         data.get('transport_fee', 0), data.get('purchase_fee', 0),
         data.get('remark', ''))
    )
    conn.execute("UPDATE price_lists SET updated_at = datetime('now','localtime') WHERE id = ?", (list_id,))
    conn.commit()
    conn.close()
    return jsonify({"success": True})


@app.route('/api/price-lists/<int:list_id>', methods=['DELETE'])
def api_delete_price_list(list_id):
    conn = get_connection()
    conn.execute("DELETE FROM price_list_items WHERE list_id = ?", (list_id,))
    conn.execute("DELETE FROM price_lists WHERE id = ?", (list_id,))
    conn.commit()
    conn.close()
    return jsonify({"success": True})


# ============================================================
# 导出
# ============================================================

@app.route('/api/export')
def api_export_data():
    """导出数据到Excel"""
    keyword = request.args.get('keyword', '')
    city_id = request.args.get('city_id', '')
    
    conn = get_connection()
    
    sql = """
        SELECT c.name as city_name, i.issue_date, p.material_name, 
               p.specification, p.unit, p.price, p.price_with_tax, 
               p.price_type, p.remark
        FROM prices p
        JOIN issues i ON p.issue_id = i.id
        JOIN cities c ON i.city_id = c.id
        WHERE i.is_latest = 1
    """
    params = []
    
    if keyword:
        sql += " AND p.material_name LIKE ?"
        params.append(f"%{keyword}%")
    if city_id:
        sql += " AND c.id = ?"
        params.append(int(city_id))
    
    sql += " ORDER BY c.name, p.material_name"
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    
    if not rows:
        return jsonify({"error": "没有可导出的数据"}), 404
    
    # 生成Excel
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    
    wb = Workbook()
    ws = wb.active
    ws.title = "信息价数据"
    
    # 标题行
    headers = ["市州", "期刊", "材料名称", "规格型号", "单位", "不含税价", "含税价", "价格类型", "备注"]
    header_fill = PatternFill(start_color="1B3A5C", end_color="1B3A5C", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center')
    
    # 数据行
    for i, row in enumerate(rows, 2):
        ws.cell(row=i, column=1, value=row['city_name'])
        ws.cell(row=i, column=2, value=row['issue_date'])
        ws.cell(row=i, column=3, value=row['material_name'])
        ws.cell(row=i, column=4, value=row['specification'] or '')
        ws.cell(row=i, column=5, value=row['unit'] or '')
        ws.cell(row=i, column=6, value=row['price'])
        ws.cell(row=i, column=7, value=row['price_with_tax'])
        ws.cell(row=i, column=8, value=row['price_type'] or '')
        ws.cell(row=i, column=9, value=row['remark'] or '')
    
    # 调整列宽
    for col in range(1, 10):
        ws.column_dimensions[chr(64 + col)].width = 15
    
    # 保存到内存
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    
    filename = f"信息价数据_{keyword or '全部'}_{city_id or '全省'}.xlsx"
    return send_file(output, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                     as_attachment=True, download_name=filename)


# ============================================================
# 手动导入
# ============================================================

@app.route('/api/import', methods=['POST'])
def api_import_data():
    """手动导入信息价文件（Excel / PDF）
    
    表单参数：
        file: 上传的文件（.xls/.xlsx/.pdf）
        city_id: 目标市州ID
        issue_date: 期刊日期，如 2026-07
        issue_number: 期号（可选）
    """
    if 'file' not in request.files:
        return jsonify({"error": "请选择要上传的文件"}), 400
    
    file = request.files['file']
    if not file.filename:
        return jsonify({"error": "文件名为空"}), 400
    
    city_id = request.form.get('city_id', '')
    issue_date = request.form.get('issue_date', '')
    issue_number = request.form.get('issue_number', '')
    
    if not city_id or not issue_date:
        return jsonify({"error": "请选择市州和期刊日期"}), 400
    
    city_id = int(city_id)
    
    # 检查文件类型
    filename = file.filename.lower()
    if not (filename.endswith('.xls') or filename.endswith('.xlsx') or filename.endswith('.pdf')):
        return jsonify({"error": "仅支持 .xls / .xlsx / .pdf 格式"}), 400
    
    # 保存上传文件
    upload_dir = os.path.join(os.path.dirname(__file__), 'data', 'uploads')
    os.makedirs(upload_dir, exist_ok=True)
    
    safe_name = f"import_{city_id}_{issue_date}_{filename}"
    save_path = os.path.join(upload_dir, safe_name)
    file.save(save_path)
    
    try:
        # 解析文件
        data_list = []
        
        if filename.endswith('.pdf'):
            # PDF解析
            from pdf_parser import parse_info_price_pdf
            data_list = parse_info_price_pdf(save_path)
        else:
            # Excel解析（领材网格式）
            from collectors.lingcai_parser import parse_lingcai_excel
            result = parse_lingcai_excel(save_path)
            data_list = result.get("data", [])
            if not issue_date:
                issue_date = result.get("issue_date", issue_date)
            if not issue_number:
                issue_number = result.get("period_name", "")
        
        if not data_list:
            return jsonify({"error": "文件中未解析到有效数据，请检查文件格式", "count": 0}), 400
        
        # 存入数据库
        store_result = check_and_store_issue(
            city_id=city_id,
            issue_date=issue_date,
            issue_number=issue_number or f"手动导入-{issue_date}",
            data_list=data_list,
            source_url="手动导入",
            file_format="pdf" if filename.endswith('.pdf') else "excel_upload",
        )
        
        # 更新市州最后检查时间
        conn = get_connection()
        conn.execute(
            "UPDATE cities SET last_check_time = ? WHERE id = ?",
            (datetime.now().isoformat(), city_id)
        )
        conn.commit()
        conn.close()
        
        return jsonify({
            "success": True,
            "message": f"导入成功：{len(data_list)} 条记录",
            "count": len(data_list),
            "stored": store_result["stored"],
            "store_message": store_result["message"],
            "city_id": city_id,
            "issue_date": issue_date,
        })
        
    except Exception as e:
        return jsonify({"error": f"导入失败: {str(e)}", "count": 0}), 500


# ============================================================
# 启动
# ============================================================

def main():
    init_database()
    init_cities(CITY_SOURCES)
    
    # V2 数据库迁移
    from migrate_v2 import migrate as migrate_v2
    migrate_v2()
    
    port = int(os.environ.get('PORT', 5000))
    print(f"\n{'='*50}")
    print(f"  四川省信息价查询系统 V2")
    print(f"  访问: http://localhost:{port}")
    print(f"{'='*50}\n")
    
    app.run(host='0.0.0.0', port=port, debug=False)


if __name__ == "__main__":
    main()
