# ============================================================
# 四川省信息价汇总系统 - 桌面版 (ALL-IN-ONE)
# 
# 双击运行，所有功能一个应用搞定：
#   ✅ GUI状态面板 — 查看21市州数据状态
#   ✅ Web查询界面 — http://127.0.0.1:5000
#   ✅ 月度自动采集 — 每月1日08:30自动跑
#   ✅ 系统托盘常驻 — 最小化后台运行
#   ✅ 一键导出Excel — 按市州导出
# ============================================================

import sys
import os
import threading
import queue
import webbrowser
from datetime import datetime

# 路径处理（兼容打包后的exe和源码运行）
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
os.chdir(BASE_DIR)

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, filedialog


# ============================================================
# 主应用
# ============================================================

class InfoPriceApp:
    """信息价汇总系统 - 一体化桌面版"""
    
    # 21市州列表（按优先级排序）
    ALL_CITIES = [
        "成都市", "德阳市", "绵阳市", "眉山市", "资阳市", 
        "乐山市", "遂宁市", "广安市", "雅安市",  # 优先9市
        "攀枝花市", "泸州市", "宜宾市", "自贡市",
        "南充市", "达州市", "广元市", "内江市",
        "巴中市", "凉山州", "阿坝州", "甘孜州",
    ]
    
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("四川省建设工程信息价汇总系统")
        self.root.geometry("960x700")
        self.root.minsize(860, 600)
        self.root.iconbitmap(self._find_icon())
        
        # 状态
        self.log_queue = queue.Queue()
        self.is_collecting = False
        self.collect_thread = None
        self.web_thread = None
        self.web_running = False
        self.web_port = 5000
        self.schedule_active = True  # 默认启动定时采集
        self.last_auto_collect = None  # 防止同月重复采集
        
        # 初始化数据库
        self._init_db()
        
        # 构建界面
        self._build_ui()
        
        # 处理日志队列
        self._process_log_queue()
        
        # 系统托盘
        self.tray_icon = None
        self._try_create_tray()
        
        # 关闭窗口行为 → 最小化到托盘
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        
        # 启动调度
        self._start_scheduler()
        
        # 启动Web（自动）
        self.root.after(2000, self._auto_start_web)
        
        # 初始加载状态
        self.root.after(500, self._refresh_status)
        
        # 启动欢迎日志
        self._log(f"系统启动 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        self._log(f"数据库: {os.path.join('data', 'sichuan_info_price.db')}")
        self._log(f"定时采集: 已启用（每月1日 08:30 自动采集）")
        
        # 检查领材网账号
        try:
            from config import LINGCAI_USERNAME
            if LINGCAI_USERNAME:
                self._log(f"领材网账号: {LINGCAI_USERNAME[:3]}****{LINGCAI_USERNAME[-4:]} ✅")
            else:
                self._log("⚠️ 未配置领材网账号，请在 .env 文件中配置")
        except:
            pass
    
    # ============================================================
    # 初始化
    # ============================================================
    
    def _init_db(self):
        """初始化数据库"""
        try:
            from database import init_database, init_cities
            from config import CITY_SOURCES
            init_database()
            init_cities(CITY_SOURCES)
            # V2迁移
            try:
                from migrate_v2 import migrate as migrate_v2
                migrate_v2()
            except:
                pass
        except Exception as e:
            print(f"数据库初始化失败: {e}")
    
    def _find_icon(self):
        """查找图标文件"""
        for name in ['icon.ico', 'app.ico', 'logo.ico']:
            path = os.path.join(BASE_DIR, name)
            if os.path.exists(path):
                return path
        return ''
    
    # ============================================================
    # UI构建
    # ============================================================
    
    def _build_ui(self):
        """构建主界面"""
        style = ttk.Style()
        style.theme_use("clam")
        
        # 主Notebook（Tab页签）
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Tab1: 数据面板
        self._build_dashboard_tab()
        
        # Tab2: 定时采集设置
        self._build_schedule_tab()
        
        # Tab3: 运行日志
        self._build_log_tab()
        
        # 底部状态栏
        self._build_statusbar()
    
    def _build_dashboard_tab(self):
        """Tab1: 数据面板"""
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="  📊 数据面板  ")
        
        # 顶部工具栏
        toolbar = ttk.Frame(tab)
        toolbar.pack(fill=tk.X, padx=10, pady=10)
        
        ttk.Label(toolbar, text="四川省建设工程信息价", 
                  font=("Microsoft YaHei", 14, "bold")).pack(side=tk.LEFT)
        
        btn_frame = ttk.Frame(toolbar)
        btn_frame.pack(side=tk.RIGHT)
        
        ttk.Button(btn_frame, text="立即采集全部", 
                   command=self._start_collect).pack(side=tk.LEFT, padx=3)
        ttk.Button(btn_frame, text="导出Excel", 
                   command=self._export_excel).pack(side=tk.LEFT, padx=3)
        ttk.Button(btn_frame, text="打开Web查询", 
                   command=self._open_web).pack(side=tk.LEFT, padx=3)
        ttk.Button(btn_frame, text="刷新状态", 
                   command=self._refresh_status).pack(side=tk.LEFT, padx=3)
        
        # 统计信息卡片
        stats_frame = ttk.Frame(tab)
        stats_frame.pack(fill=tk.X, padx=10)
        
        self.lbl_total_cities = ttk.Label(stats_frame, text="市州: -", font=("", 10))
        self.lbl_total_cities.pack(side=tk.LEFT, padx=15)
        
        self.lbl_total_records = ttk.Label(stats_frame, text="总记录: -", font=("", 10))
        self.lbl_total_records.pack(side=tk.LEFT, padx=15)
        
        self.lbl_web_status = ttk.Label(stats_frame, text="Web: 未启动", 
                                         font=("", 10), foreground="gray")
        self.lbl_web_status.pack(side=tk.RIGHT, padx=15)
        
        # 市州数据表
        tree_frame = ttk.Frame(tab)
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        
        columns = ("city", "source", "latest", "count", "last_check")
        self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=15)
        
        self.tree.heading("city", text="市州")
        self.tree.heading("source", text="数据来源")
        self.tree.heading("latest", text="最新期")
        self.tree.heading("count", text="材料数")
        self.tree.heading("last_check", text="上次检查")
        
        self.tree.column("city", width=100, minwidth=80)
        self.tree.column("source", width=90, minwidth=70)
        self.tree.column("latest", width=100, minwidth=80)
        self.tree.column("count", width=80, minwidth=60)
        self.tree.column("last_check", width=150, minwidth=100)
        
        # 交替行颜色
        self.tree.tag_configure("odd", background="#F5F5F5")
        
        vsb = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
    
    def _build_schedule_tab(self):
        """Tab2: 定时采集设置"""
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="  ⏰ 定时采集  ")
        
        # 标题
        ttk.Label(tab, text="自动采集设置", 
                  font=("Microsoft YaHei", 13, "bold")).pack(anchor=tk.W, padx=20, pady=15)
        
        # 设置区
        settings_frame = ttk.LabelFrame(tab, text="采集计划", padding=15)
        settings_frame.pack(fill=tk.X, padx=20, pady=5)
        
        row = ttk.Frame(settings_frame)
        row.pack(fill=tk.X, pady=5)
        ttk.Label(row, text="采集频率:").pack(side=tk.LEFT)
        self.schedule_freq = ttk.Label(row, text="每月1次", foreground="blue")
        self.schedule_freq.pack(side=tk.LEFT, padx=10)
        
        row2 = ttk.Frame(settings_frame)
        row2.pack(fill=tk.X, pady=5)
        ttk.Label(row2, text="执行时间:").pack(side=tk.LEFT)
        self.schedule_time = ttk.Label(row2, text="每月 1 日  08:30", foreground="blue")
        self.schedule_time.pack(side=tk.LEFT, padx=10)
        
        row3 = ttk.Frame(settings_frame)
        row3.pack(fill=tk.X, pady=5)
        ttk.Label(row3, text="采集范围:").pack(side=tk.LEFT)
        self.schedule_range = ttk.Label(row3, text="全部 21 个市州", foreground="blue")
        self.schedule_range.pack(side=tk.LEFT, padx=10)
        
        row4 = ttk.Frame(settings_frame)
        row4.pack(fill=tk.X, pady=5)
        ttk.Label(row4, text="当前状态:").pack(side=tk.LEFT)
        self.schedule_state_label = ttk.Label(row4, text="✅ 已启用", foreground="green",
                                               font=("", 10, "bold"))
        self.schedule_state_label.pack(side=tk.LEFT, padx=10)
        
        # 开关按钮
        btn_frame = ttk.Frame(settings_frame)
        btn_frame.pack(fill=tk.X, pady=(15, 5))
        self.btn_toggle_schedule = ttk.Button(btn_frame, text="暂停定时采集", 
                                               command=self._toggle_schedule)
        self.btn_toggle_schedule.pack(side=tk.LEFT)
        ttk.Button(btn_frame, text="立即执行一次", 
                   command=self._start_collect).pack(side=tk.LEFT, padx=10)
        
        # 历史记录
        history_frame = ttk.LabelFrame(tab, text="采集历史", padding=10)
        history_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=(10, 20))
        
        cols = ("time", "result", "detail")
        self.history_tree = ttk.Treeview(history_frame, columns=cols, show="headings", height=8)
        self.history_tree.heading("time", text="时间")
        self.history_tree.heading("result", text="结果")
        self.history_tree.heading("detail", text="详情")
        self.history_tree.column("time", width=160)
        self.history_tree.column("result", width=80)
        self.history_tree.column("detail", width=400)
        self.history_tree.pack(fill=tk.BOTH, expand=True)
        
        # 加载历史
        self._load_collect_history()
    
    def _build_log_tab(self):
        """Tab3: 运行日志"""
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="  📝 运行日志  ")
        
        # 日志工具栏
        log_toolbar = ttk.Frame(tab)
        log_toolbar.pack(fill=tk.X, padx=10, pady=5)
        ttk.Button(log_toolbar, text="清空日志", command=self._clear_log).pack(side=tk.RIGHT)
        
        # 日志区
        self.log_text = scrolledtext.ScrolledText(
            tab, height=25, font=("Consolas", 9),
            bg="#1E1E1E", fg="#D4D4D4",
            insertbackground="white"
        )
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        
        # 日志颜色标签
        self.log_text.tag_configure("success", foreground="#4EC9B0")
        self.log_text.tag_configure("error", foreground="#F48771")
        self.log_text.tag_configure("warning", foreground="#DCDCAA")
        self.log_text.tag_configure("info", foreground="#9CDCFE")
        self.log_text.tag_configure("timestamp", foreground="#808080")
    
    def _build_statusbar(self):
        """底部状态栏"""
        bar = ttk.Frame(self.root)
        bar.pack(fill=tk.X, side=tk.BOTTOM)
        
        self.status_left = ttk.Label(bar, text="就绪", relief=tk.SUNKEN, anchor=tk.W, width=40)
        self.status_left.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        self.status_right = ttk.Label(bar, text="v1.0", relief=tk.SUNKEN, anchor=tk.E, width=20)
        self.status_right.pack(side=tk.RIGHT)
    
    # ============================================================
    # 核心功能
    # ============================================================
    
    def _refresh_status(self):
        """从数据库读取并刷新表格"""
        try:
            from database import get_connection
            conn = get_connection()
            
            rows = conn.execute('''
                SELECT c.name, 
                       COALESCE(i.issue_date, '-') as latest,
                       COALESCE(i.material_count, 0) as count,
                       c.last_check_time,
                       CASE WHEN i.id IS NOT NULL THEN '领材网' ELSE '-' END as source
                FROM cities c
                LEFT JOIN issues i ON i.city_id = c.id AND i.is_latest = 1
                ORDER BY c.name
            ''').fetchall()
            conn.close()
            
            # 清空
            for item in self.tree.get_children():
                self.tree.delete(item)
            
            total_count = 0
            total_cities = 0
            idx = 0
            
            for row in rows:
                total_cities += 1
                total_count += row['count'] or 0
                
                count_str = f"{row['count']:,}" if row['count'] else "-"
                check_time = row['last_check_time'] or "从未"
                if check_time and len(check_time) > 16:
                    check_time = check_time[:16]
                
                tag = "odd" if idx % 2 else ""
                self.tree.insert("", tk.END, values=(
                    row['name'], row['source'], row['latest'], count_str, check_time
                ), tags=(tag,))
                idx += 1
            
            # 更新统计
            self.lbl_total_cities.config(text=f"市州: {total_cities}")
            self.lbl_total_records.config(text=f"总记录: {total_count:,}")
            
            self.status_left.config(text=f"共 {total_cities} 个市州 | {total_count:,} 条记录")
            self.status_right.config(text=datetime.now().strftime("%Y-%m-%d %H:%M"))
            
        except Exception as e:
            self._log(f"刷新状态失败: {e}", "error")
    
    def _start_collect(self):
        """启动采集任务"""
        if self.is_collecting:
            messagebox.showinfo("提示", "采集任务正在进行中，请稍候...")
            return
        
        # 确认
        confirm = messagebox.askyesno("确认采集", 
                                      "即将采集全部 21 个市州的信息价数据\n（与上月对比，有变化才更新入库）\n\n是否继续？")
        if not confirm:
            return
        
        self.is_collecting = True
        self.schedule_state_label.config(text="🔄 采集中...", foreground="orange")
        self._log("=" * 50, "info")
        self._log(f"开始采集全部 21 市州 - {datetime.now().strftime('%H:%M:%S')}", "info")
        
        def worker():
            try:
                from main import run_lingcai_collect
                results = run_lingcai_collect()
                
                ok = sum(1 for r in results if r['status'] == 'ok')
                no_change = sum(1 for r in results if r['status'] == 'no_change')
                errors = sum(1 for r in results if r['status'] == 'error')
                empty = sum(1 for r in results if r['status'] == 'empty')
                
                # 记录结果
                for r in results:
                    if r['status'] == 'ok':
                        self._log(f"  ✅ {r['city']}: {r.get('message', '')}", "success")
                    elif r['status'] == 'error':
                        self._log(f"  ❌ {r['city']}: {r.get('message', '')}", "error")
                    elif r['status'] == 'empty':
                        self._log(f"  ⚪ {r['city']}: {r.get('message', '')}", "warning")
                    else:
                        self._log(f"  ➖ {r['city']}: {r.get('message', '')}")
                
                self._log("=" * 50, "info")
                self._log(f"采集完成: 更新 {ok} | 无变化 {no_change} | 无数据 {empty} | 错误 {errors}", "success")
                
                # 写入历史
                self.root.after(0, lambda: self._add_history_entry(
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "成功" if errors == 0 else "部分失败",
                    f"更新{ok} 无变化{no_change} 无数据{empty} 错误{errors}"
                ))
                
                # 更新最后自动采集时间
                self.last_auto_collect = datetime.now().strftime("%Y-%m")
                
            except Exception as e:
                self._log(f"采集出错: {e}", "error")
            finally:
                self.root.after(0, self._collect_done)
        
        self.collect_thread = threading.Thread(target=worker, daemon=True)
        self.collect_thread.start()
    
    def _collect_done(self):
        """采集完成回调"""
        self.is_collecting = False
        if self.schedule_active:
            self.schedule_state_label.config(text="✅ 已启用", foreground="green")
        else:
            self.schedule_state_label.config(text="⏸️ 已暂停", foreground="gray")
        self._refresh_status()
    
    def _auto_start_web(self):
        """自动启动Web服务"""
        if self.web_running:
            return
        self._log("正在启动 Web 查询服务...", "info")
        self._start_web()
    
    def _start_web(self):
        """启动Web查询服务"""
        def web_worker():
            try:
                from web_app import app as flask_app
                flask_app.run(host="127.0.0.1", port=self.web_port, 
                             debug=False, use_reloader=False)
            except Exception as e:
                self._log(f"Web 服务启动失败: {e}", "error")
                self.web_running = False
                self.root.after(0, lambda: self.lbl_web_status.config(
                    text=f"Web: 启动失败", foreground="red"))
        
        self.web_thread = threading.Thread(target=web_worker, daemon=True)
        self.web_thread.start()
        self.web_running = True
        self.root.after(1000, lambda: self.lbl_web_status.config(
            text=f"Web: http://127.0.0.1:{self.web_port}", foreground="green"))
        self._log(f"Web 查询服务已启动 → http://127.0.0.1:{self.web_port}", "success")
    
    def _open_web(self):
        """在浏览器中打开Web查询"""
        webbrowser.open(f"http://127.0.0.1:{self.web_port}")
    
    def _export_excel(self):
        """导出选中市州的数据到Excel"""
        # 获取选中项
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo("提示", "请先在表格中选中要导出的市州（可多选）")
            return
        
        cities = []
        for item in selected:
            values = self.tree.item(item, 'values')
            cities.append(values[0])
        
        # 选择保存路径
        path = filedialog.asksaveasfilename(
            title="导出到Excel",
            defaultextension=".xlsx",
            initialfile=f"四川信息价_{'_'.join(c[:2] for c in cities)}.xlsx",
            filetypes=[("Excel文件", "*.xlsx")]
        )
        
        if not path:
            return
        
        self._log(f"导出 {', '.join(cities)} → {path}")
        
        try:
            from database import export_to_excel, get_connection, get_latest_issue
            conn = get_connection()
            
            all_data = []
            for city in cities:
                issue = get_latest_issue(conn, city)
                if issue:
                    all_data.extend(issue)
                    self._log(f"  {city}: {len(issue)} 条", "success")
                else:
                    self._log(f"  {city}: 无数据", "warning")
            
            if all_data:
                export_to_excel(all_data, path)
                self._log(f"导出完成: {path}", "success")
                messagebox.showinfo("导出成功", f"已导出到:\n{path}")
            else:
                messagebox.showwarning("无数据", "所选市州暂无数据")
            
            conn.close()
        except Exception as e:
            self._log(f"导出失败: {e}", "error")
            messagebox.showerror("导出失败", str(e))
    
    # ============================================================
    # 定时调度
    # ============================================================
    
    def _start_scheduler(self):
        """启动后台定时调度"""
        def scheduler_loop():
            import time
            while True:
                try:
                    now = datetime.now()
                    month_key = now.strftime("%Y-%m")
                    
                    # 每月1日 08:30 自动采集
                    if self.schedule_active and not self.is_collecting:
                        if now.day == 1 and now.hour == 8 and 30 <= now.minute < 35:
                            if self.last_auto_collect != month_key:
                                self._log(f"[定时] {now.strftime('%Y-%m-%d %H:%M')} 触发月度自动采集", "info")
                                self.root.after(0, self._auto_collect)
                                self.last_auto_collect = month_key
                except:
                    pass
                time.sleep(30)  # 每30秒检查一次
        
        t = threading.Thread(target=scheduler_loop, daemon=True)
        t.start()
    
    def _auto_collect(self):
        """定时触发的自动采集（无需确认）"""
        if self.is_collecting:
            return
        
        self.is_collecting = True
        self.schedule_state_label.config(text="🔄 自动采集中...", foreground="orange")
        self._log("[定时] 开始自动采集...", "info")
        
        def worker():
            try:
                from main import run_lingcai_collect
                results = run_lingcai_collect()
                ok = sum(1 for r in results if r['status'] == 'ok')
                no_change = sum(1 for r in results if r['status'] == 'no_change')
                self._log(f"[定时] 自动采集完成: 更新{ok} 无变化{no_change}", "success")
                
                self.root.after(0, lambda: self._add_history_entry(
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "自动采集",
                    f"更新{ok} 无变化{no_change}"
                ))
            except Exception as e:
                self._log(f"[定时] 自动采集出错: {e}", "error")
            finally:
                self.root.after(0, self._collect_done)
        
        self.collect_thread = threading.Thread(target=worker, daemon=True)
        self.collect_thread.start()
    
    def _toggle_schedule(self):
        """切换定时采集开关"""
        self.schedule_active = not self.schedule_active
        if self.schedule_active:
            self.schedule_state_label.config(text="✅ 已启用", foreground="green")
            self.btn_toggle_schedule.config(text="暂停定时采集")
            self._log("定时采集已启用", "success")
        else:
            self.schedule_state_label.config(text="⏸️ 已暂停", foreground="gray")
            self.btn_toggle_schedule.config(text="启用定时采集")
            self._log("定时采集已暂停", "warning")
    
    def _load_collect_history(self):
        """从文件加载采集历史"""
        history_file = os.path.join('data', 'collect_history.json')
        try:
            if os.path.exists(history_file):
                with open(history_file, 'r', encoding='utf-8') as f:
                    history = json.load(f)
                for h in history[-20:]:  # 最近20条
                    self.history_tree.insert("", tk.END, values=(h['time'], h['result'], h['detail']))
        except:
            pass
    
    def _add_history_entry(self, time_str, result, detail):
        """添加采集历史"""
        self.history_tree.insert("", 0, values=(time_str, result, detail))
        
        # 保存到文件
        history_file = os.path.join('data', 'collect_history.json')
        os.makedirs('data', exist_ok=True)
        try:
            history = []
            if os.path.exists(history_file):
                with open(history_file, 'r', encoding='utf-8') as f:
                    history = json.load(f)
            history.append({"time": time_str, "result": result, "detail": detail})
            history = history[-50:]  # 保留最近50条
            with open(history_file, 'w', encoding='utf-8') as f:
                json.dump(history, f, ensure_ascii=False, indent=2)
        except:
            pass
    
    # ============================================================
    # 日志系统
    # ============================================================
    
    def _log(self, msg, level=None):
        """线程安全日志"""
        self.log_queue.put((msg, level))
        
        # 同时写入日志文件
        try:
            log_dir = os.path.join('data', 'logs')
            os.makedirs(log_dir, exist_ok=True)
            log_file = os.path.join(log_dir, f"{datetime.now().strftime('%Y%m')}.log")
            with open(log_file, 'a', encoding='utf-8') as f:
                f.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
        except:
            pass
    
    def _process_log_queue(self):
        """主线程处理日志（仅UI显示）"""
        while True:
            try:
                msg, level = self.log_queue.get_nowait()
                self.log_text.configure(state=tk.NORMAL)
                ts = datetime.now().strftime("%H:%M:%S")
                
                if level:
                    self.log_text.insert(tk.END, f"[{ts}] ", "timestamp")
                    self.log_text.insert(tk.END, f"{msg}\n", level)
                else:
                    self.log_text.insert(tk.END, f"[{ts}] {msg}\n")
                
                self.log_text.see(tk.END)
                self.log_text.configure(state=tk.DISABLED)
            except queue.Empty:
                break
        
        self.root.after(200, self._process_log_queue)
    
    def _clear_log(self):
        """清空日志"""
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state=tk.DISABLED)
    
    # ============================================================
    # 系统托盘
    # ============================================================
    
    def _try_create_tray(self):
        """尝试创建系统托盘图标"""
        try:
            import pystray
            from PIL import Image, ImageDraw
            
            # 创建简单图标（蓝底白字）
            img = Image.new('RGB', (64, 64), color=(41, 128, 185))
            d = ImageDraw.Draw(img)
            d.rectangle([4, 4, 60, 60], outline='white', width=2)
            d.text((14, 16), "IP", fill='white')
            
            def on_show(icon, item):
                self.root.after(0, self._restore)
            
            def on_quit(icon, item):
                icon.stop()
                self.root.after(0, self.root.destroy)
            
            menu = pystray.Menu(
                pystray.MenuItem("显示主窗口", on_show, default=True),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("退出程序", on_quit)
            )
            
            self.tray_icon = pystray.Icon("info_price", img, "四川信息价汇总系统", menu)
            threading.Thread(target=self.tray_icon.run, daemon=True).start()
            self._log("系统托盘图标已启用（关闭窗口将最小化到托盘）", "info")
            
        except ImportError:
            self._log("提示: 安装 pystray 可启用系统托盘 (pip install pystray Pillow)", "warning")
        except Exception as e:
            self._log(f"系统托盘创建失败: {e}", "warning")
    
    def _on_close(self):
        """关闭按钮行为"""
        if self.tray_icon:
            # 有托盘 → 最小化到托盘
            self.root.withdraw()
            if self.tray_icon:
                self.tray_icon.notify(
                    "信息价系统正在后台运行",
                    "每月1日08:30自动采集\nWeb查询: http://127.0.0.1:5000"
                )
        else:
            # 无托盘 → 弹确认
            if messagebox.askyesno("退出", "确定退出信息价汇总系统吗？"):
                self.root.destroy()
    
    def _restore(self):
        """从托盘恢复"""
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
    
    # ============================================================
    # 启动
    # ============================================================
    
    def run(self):
        """启动主循环"""
        self._log("所有服务就绪，系统运行中")
        self.root.mainloop()


# ============================================================
# 入口
# ============================================================

if __name__ == "__main__":
    app = InfoPriceApp()
    app.run()
