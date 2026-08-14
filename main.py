# ============================================================
# 主入口 - 四川省信息价汇总系统
# 用法：
#   python main.py                            # 采集所有市州（领材网）
#   python main.py --city 成都市               # 只采集指定市州
#   python main.py --city 成都市 --year 2026   # 采集指定年份
#   python main.py --priority                  # 只采集成都及周边9市
#   python main.py --status                    # 查看所有市州采集状态
#   python main.py --export 成都市             # 导出某市州数据到Excel
#   python main.py --web                       # 启动Web查询服务
#   python main.py --schedule                  # 启动定时采集守护进程（每月1日自动采集）
#   python main.py --serve                     # 同时启动Web + 定时采集
#   python main.py --collect-now               # 立即执行一次定时采集
#   python main.py --init                      # 初始化数据库
#   python main.py --sources                   # 查看领材网可用来源
#   python main.py --setup                     # 配置领材网账号
# ============================================================

import sys
import os
import argparse
from datetime import datetime

# 确保能找到同目录模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import CITY_SOURCES
from database import (
    init_database, init_cities, check_and_store_issue,
    get_all_cities_status, get_latest_issue, get_prices_by_issue,
    export_to_excel, get_connection
)
from collectors import (
    get_collector, get_all_available_cities, COLLECTOR_REGISTRY,
    LINGCAI_CITIES, PRIORITY_CITIES
)


def run_lingcai_collect(cities=None, year=None):
    """通过领材网采集信息价。
    
    参数:
        cities: 市州列表（默认全部21个）
        year: 年份（默认当年）
    """
    from collectors.lingcai import LingcaiCollector
    from collectors.lingcai_parser import parse_lingcai_excel
    
    if year is None:
        year = datetime.now().year
    if cities is None:
        cities = LINGCAI_CITIES[:]
    
    print(f"\n{'='*60}")
    print(f"  四川省信息价采集（领材网）- {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  目标: {len(cities)} 个市州, {year}年")
    print(f"{'='*60}")
    
    conn = get_connection()
    results = []
    
    with LingcaiCollector() as collector:
        # 登录
        if not collector.login():
            print("[错误] 领材网登录失败")
            conn.close()
            return results
        
        # 逐个市州采集
        for city_name in cities:
            print(f"\n--- {city_name} ---")
            
            city_row = conn.execute(
                "SELECT id FROM cities WHERE name = ?", (city_name,)
            ).fetchone()
            if not city_row:
                results.append({"city": city_name, "status": "error", 
                               "message": "数据库中未找到"})
                continue
            
            city_id = city_row["id"]
            
            try:
                # 下载Excel
                file_path = collector.download_info_price(city_name, year)
                if file_path is None:
                    print(f"  {year}年无数据，尝试{year-1}年...")
                    file_path = collector.download_info_price(city_name, year - 1)
                
                if file_path is None:
                    results.append({"city": city_name, "status": "empty",
                                   "message": "无可用数据"})
                    continue
                
                # 解析Excel
                data = parse_lingcai_excel(file_path)
                if not data["data"]:
                    results.append({"city": city_name, "status": "empty",
                                   "message": "文件解析无数据"})
                    continue
                
                # 省级来源市州：按子地区筛选数据
                from collectors.lingcai import PROVINCE_REGION_CODE, SUB_REGION_MAPPING
                if city_name in PROVINCE_REGION_CODE:
                    keywords = SUB_REGION_MAPPING.get(city_name, [])
                    if keywords:
                        filtered = [item for item in data["data"]
                                    if any(kw in item.get("sub_region", "") for kw in keywords)]
                        data["data"] = filtered
                        data["total_count"] = len(filtered)
                        print(f"  省级来源筛选: {city_name} → {len(filtered)}条（{keywords}）")
                
                # 对比并存储
                store_result = check_and_store_issue(
                    city_id=city_id,
                    issue_date=data["issue_date"],
                    issue_number=data.get("period_name", ""),
                    data_list=data["data"],
                    source_url="https://www.hylcw.cn",
                    file_format="xls_from_lingcai",
                )
                
                # 社区共享：自动上传到GitHub
                from config import SHARING_ENABLED
                if SHARING_ENABLED:
                    try:
                        from sharing.github_share import upload_collected_data
                        y = year if data["issue_date"].startswith(str(year)) else year - 1
                        upload_collected_data(city_name, y, file_path)
                    except Exception as e:
                        print(f"  [共享] 上传失败: {e}")
                
                results.append({
                    "city": city_name,
                    "status": "ok" if store_result["stored"] else "no_change",
                    "message": store_result["message"],
                    "data_count": data["total_count"],
                    "issue_date": data["issue_date"],
                })
                
            except Exception as e:
                results.append({"city": city_name, "status": "error",
                               "message": str(e)})
    
    conn.close()
    
    # 打印汇总
    print(f"\n{'='*60}")
    print(f"  采集结果汇总")
    print(f"{'='*60}")
    
    ok_count = 0
    no_change_count = 0
    error_count = 0
    
    for r in results:
        status_icon = {
            "ok": "✅ 已更新",
            "no_change": "➖ 无变化",
            "skip": "⏭️ 跳过",
            "empty": "❓ 无数据",
            "error": "❌ 错误",
        }.get(r["status"], "❓")
        
        issue_info = f"({r.get('issue_date', '')})" if r.get("issue_date") else ""
        print(f"  {r['city']:8s} | {status_icon} | {r['message']} {issue_info}")
        
        if r["status"] == "ok":
            ok_count += 1
        elif r["status"] == "no_change":
            no_change_count += 1
        elif r["status"] == "error":
            error_count += 1
    
    print(f"\n  合计: {len(results)} 市州 | 更新: {ok_count} | 无变化: {no_change_count} | 错误: {error_count}")
    
    return results


def run_single_collect(city_name):
    """通过专用采集器采集单个市州（攀枝花等官方源）"""
    print(f"\n{'='*60}")
    print(f"  四川省信息价采集 - {city_name}")
    print(f"{'='*60}")
    
    conn = get_connection()
    city_row = conn.execute("SELECT id FROM cities WHERE name = ?", (city_name,)).fetchone()
    
    if not city_row:
        print(f"[错误] 数据库中未找到 {city_name}")
        conn.close()
        return
    
    city_id = city_row["id"]
    collector = get_collector(city_name)
    
    if not collector:
        print(f"[错误] {city_name} 的采集器尚未开发")
        conn.close()
        return
    
    try:
        result = collector.collect_latest()
        if not result or not result.get("data"):
            print("[结果] 未采集到数据")
            conn.close()
            return
        
        store_result = check_and_store_issue(
            city_id=city_id,
            issue_date=result["issue_date"],
            issue_number=result.get("title", ""),
            data_list=result["data"],
            source_url=result.get("source_url", ""),
        )
        
        print(f"[结果] {store_result['message']}")
        
    except Exception as e:
        print(f"[错误] {e}")
    finally:
        conn.close()


def show_status():
    """显示所有市州的采集状态"""
    status = get_all_cities_status()
    
    print(f"\n{'='*75}")
    print(f"  四川省信息价采集系统 - 全部市州状态")
    print(f"{'='*75}")
    print(f"  {'市州':8s} | {'来源':6s} | {'格式':8s} | {'已采集':6s} | {'最新期':10s}")
    print(f"  {'-'*8}-+-{'-'*6}-+-{'-'*8}-+-{'-'*6}-+-{'-'*10}")
    
    for s in status:
        source = s.get("source", "") or ("领材网" if s["source_url"] else "待配置")
        if "hylcw" in (s.get("source_url") or ""):
            source = "领材网"
        elif s["source_url"]:
            source = "官方"
        else:
            source = "领材网"  # 默认都是领材网
        
        fmt = s["source_format"] or "excel"
        latest = s["last_issue_date"] or "无"
        
        print(f"  {s['name']:8s} | {source:6s} | {fmt:8s} | "
              f"{s['total_issues']:4d} 期 | {latest}")


def show_lingcai_sources():
    """查看领材网可用来源"""
    from collectors.lingcai import LingcaiCollector
    
    print("\n正在连接领材网...")
    with LingcaiCollector() as collector:
        if collector.login():
            sources = collector.get_available_sources()
            print(f"\n可用信息价来源 ({len(sources)} 个):")
            for s in sources:
                print(f"  - {s}")


def setup_lingcai():
    """首次配置领材网账号（交互式）"""
    from config import LINGCAI_USERNAME, LINGCAI_PASSWORD
    
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    
    print("\n=== 领材网账号配置 ===")
    print("领材网(www.hylcw.cn)是信息价数据来源，需要配置账号才能自动下载。\n")
    
    if LINGCAI_USERNAME:
        print(f"当前已配置账号: {LINGCAI_USERNAME[:3]}****{LINGCAI_USERNAME[-4:]}")
        answer = input("是否重新配置？(y/N): ").strip().lower()
        if answer != 'y':
            print("保持不变")
            return
    
    username = input("请输入领材网手机号: ").strip()
    password = input("请输入领材网密码: ").strip()
    
    if not username or not password:
        print("❌ 账号密码不能为空")
        return
    
    with open(env_path, "w", encoding="utf-8") as f:
        f.write(f"# 领材网账号配置（请勿分享此文件）\n")
        f.write(f"LINGCAI_USERNAME={username}\n")
        f.write(f"LINGCAI_PASSWORD={password}\n")
    
    os.chmod(env_path, 0o600)  # 只限当前用户读写
    print(f"✅ 已保存到 {env_path}")
    
    # 验证登录
    print("\n正在验证登录...")
    from collectors.lingcai import LingcaiCollector
    with LingcaiCollector(username=username, password=password) as collector:
        if collector.login():
            print("✅ 登录验证成功！后续运行将自动采集。")
        else:
            print("❌ 登录失败，请检查账号密码")


def check_credentials():
    """检查是否已配置领材网账号"""
    from config import LINGCAI_USERNAME, LINGCAI_PASSWORD
    if not LINGCAI_USERNAME or not LINGCAI_PASSWORD:
        print("\n⚠️  尚未配置领材网账号！")
        print("请先运行: python main.py --setup")
        return False
    return True


def _ask_year_range():
    """询问用户要下载哪个年份范围，返回 min_year（None 表示全部）"""
    current_year = datetime.now().year
    print()
    print("  选择下载年份范围：")
    print(f"  [a] 全部年份（数据量较大）")
    print(f"  [b] 最近2年（{current_year-1}-{current_year}）")
    print(f"  [c] 最近3年（{current_year-2}-{current_year}）")
    print(f"  [d] 自定义（输入起始年份）")
    print()
    yc = input("  请选择 [a/b/c/d]（默认 b）: ").strip().lower() or "b"

    if yc == "a":
        return None
    elif yc == "b":
        return current_year - 1
    elif yc == "c":
        return current_year - 2
    elif yc == "d":
        try:
            y = int(input(f"  请输入起始年份（2000-{current_year}）: ").strip())
            if 2000 <= y <= current_year:
                return y
            print("  年份超出范围，使用默认最近2年")
            return current_year - 1
        except ValueError:
            print("  输入无效，使用默认最近2年")
            return current_year - 1
    else:
        print("  无效选择，使用默认最近2年")
        return current_year - 1


def first_run_wizard():
    """首次启动交互向导：让用户选择下载范围"""
    marker = os.path.join(os.path.dirname(__file__), "data", ".setup_done")
    if os.path.exists(marker):
        return  # 已完成过首次设置，跳过

    print()
    print("=" * 62)
    print("  欢迎使用四川省建设工程信息价汇总系统！")
    print("=" * 62)
    print()
    print("  检测到宏业N10已安装，是否现在下载信息价数据？")
    print()
    print("  [1] 下载全部信息价（覆盖所有城市、所有年份）")
    print("  [2] 自选城市和年份下载")
    print("  [3] 稍后再说")
    print()

    choice = input("  请选择 [1/2/3]: ").strip()

    if choice == "1":
        min_year = _ask_year_range()
        print(f"\n  开始下载信息价（{'全部年份' if not min_year else str(min_year) + '年起'}）...\n")
        run_n10_collect(min_year=min_year)

    elif choice == "2":
        try:
            from collectors.hongye_n10 import HongyeN10Collector
            collector = HongyeN10Collector()
            periods = collector.list_all_periods()
            cities = collector.get_cities_summary(periods)

            print()
            print("  可用城市列表：")
            print("  " + "-" * 55)
            print(f"  {'序号':>4s}  {'城市':12s}  {'总期数':>6s}  {'已下载':>6s}")
            print("  " + "-" * 55)

            for i, c in enumerate(cities, 1):
                print(
                    f"  {i:4d}  {c['city_name']:12s}  "
                    f"{c['total']:6d}  {c['downloaded']:6d}"
                )
            print("  " + "-" * 55)

            sel = input(
                "\n  输入城市序号（多个用逗号分隔，如 1,3,5）: "
            ).strip()
            if not sel:
                print("  未选择任何城市，跳过下载")
            else:
                try:
                    indices = [int(x.strip()) for x in sel.split(",")]
                    selected = [cities[i - 1] for i in indices
                                if 1 <= i <= len(cities)]

                    if not selected:
                        print("  无效选择，跳过下载")
                    else:
                        print(f"\n  已选择城市: {', '.join(c['city_name'] for c in selected)}")
                        min_year = _ask_year_range()
                        print()
                        city_codes = [c['city_code'] for c in selected]
                        collector.download_missing(
                            periods=periods, city_codes=city_codes
                        )
                        print("\n  下载完成，正在写入数据库...")
                        run_n10_collect(
                            cities=[c['city_name'] for c in selected],
                            min_year=min_year,
                        )
                except (ValueError, IndexError) as e:
                    print(f"  输入错误: {e}，跳过下载")

        except (FileNotFoundError, ImportError) as e:
            print(f"  错误: {e}")

    elif choice == "3":
        print("\n  稍后可通过以下命令手动下载：")
        print("    python main.py --n10                 # 全量下载")
        print("    python batch_download_n10.py --years 2  # 只下载最近2年")

    else:
        print("  无效选择，跳过")

    # 写入标记文件，不再重复询问
    os.makedirs(os.path.dirname(marker), exist_ok=True)
    with open(marker, "w") as f:
        f.write(datetime.now().isoformat())
    print()


def run_daemon():
    """月度定时采集守护进程
    
    每月1日 08:30 自动采集全部21市州。
    采集完成后自动上传GitHub共享。
    """
    import time
    from config import SHARING_ENABLED
    
    print(f"\n{'='*60}")
    print(f"  信息价定时采集已启动")
    print(f"  采集计划: 每月1日 08:30 自动采集")
    print(f"  按 Ctrl+C 停止")
    print(f"{'='*60}\n")
    
    # 记录上次采集的年月，避免重复
    last_collected = None
    
    while True:
        try:
            now = datetime.now()
            # 每月1日 08:30 之后执行
            if now.day == 1 and now.hour == 8 and now.minute >= 30:
                month_key = now.strftime("%Y-%m")
                if month_key != last_collected:
                    print(f"\n[{now.strftime('%Y-%m-%d %H:%M:%S')}] 开始月度采集...")
                    try:
                        # 优先使用宏业N10公开源
                        try:
                            from collectors.hongye_n10 import HongyeN10Collector
                            n10 = HongyeN10Collector()
                            if n10.local_master.exists():
                                print("[定时] 检测到N10，使用宏业公开源...")
                                results = run_n10_collect()
                            else:
                                results = run_lingcai_collect()
                        except (FileNotFoundError, ImportError):
                            results = run_lingcai_collect()
                        last_collected = month_key
                        # 写日志
                        log_dir = os.path.join(os.path.dirname(__file__), "data", "logs")
                        os.makedirs(log_dir, exist_ok=True)
                        log_file = os.path.join(log_dir, f"collect_{now.strftime('%Y%m')}.log")
                        with open(log_file, "w", encoding="utf-8") as f:
                            f.write(f"采集时间: {now}\n")
                            for r in results:
                                f.write(f"  {r['city']}: {r['status']} - {r['message']}\n")
                        print(f"[日志] 已写入 {log_file}")
                    except Exception as e:
                        print(f"[错误] 采集失败: {e}")
                
                # 等到下一分钟，避免同一小时内重复触发
                time.sleep(60)
            else:
                # 每5分钟检查一次
                time.sleep(300)
                
        except KeyboardInterrupt:
            print("\n\n定时采集已停止。")
            break


def run_schedule_once():
    """立即执行一次采集（优先N10，无N10则走领材网）"""
    print("[定时] 立即执行一次采集...")
    try:
        from collectors.hongye_n10 import HongyeN10Collector
        c = HongyeN10Collector()
        if c.local_master.exists():
            print("[定时] 检测到宏业N10，优先使用N10公开源...")
            return run_n10_collect()
    except (FileNotFoundError, ImportError):
        pass
    print("[定时] N10不可用，使用领材网...")
    return run_lingcai_collect()


def run_web_server():
    """启动Web查询服务"""
    from web_app import app
    print(f"\n{'='*60}")
    print(f"  信息价Web查询服务")
    print(f"  地址: http://127.0.0.1:5000")
    print(f"  按 Ctrl+C 停止")
    print(f"{'='*60}\n")
    app.run(host="127.0.0.1", port=5000, debug=False)


def run_full_service():
    """同时启动Web服务 + 定时采集"""
    import threading
    
    print(f"\n{'='*60}")
    print(f"  信息价完整服务启动")
    print(f"  Web查询: http://127.0.0.1:5000")
    print(f"  定时采集: 每月1日 08:30 自动")
    print(f"  按 Ctrl+C 停止")
    print(f"{'='*60}\n")
    
    # 定时采集在后台线程
    daemon_thread = threading.Thread(target=run_daemon, daemon=True)
    daemon_thread.start()
    
    # Web服务在前台
    from web_app import app
    app.run(host="127.0.0.1", port=5000, debug=False)


def main():
    parser = argparse.ArgumentParser(description="四川省建设工程信息价汇总系统")
    parser.add_argument("--city", type=str, help="只采集指定市州")
    parser.add_argument("--year", type=int, help="指定采集年份")
    parser.add_argument("--priority", action="store_true", help="只采集成都及周边9市")
    parser.add_argument("--status", action="store_true", help="查看所有市州采集状态")
    parser.add_argument("--export", type=str, help="导出指定市州数据到Excel")
    parser.add_argument("--sources", action="store_true", help="查看领材网可用来源")
    parser.add_argument("--init", action="store_true", help="初始化数据库")
    parser.add_argument("--setup", action="store_true", help="配置领材网账号")
    parser.add_argument("--schedule", action="store_true", help="启动定时采集（每月1日自动采集）")
    parser.add_argument("--collect-now", action="store_true", help="立即执行一次定时采集")
    parser.add_argument("--n10", action="store_true", help="通过宏业N10公开源采集（优先推荐）")
    parser.add_argument("--web", action="store_true", help="启动Web查询服务")
    parser.add_argument("--serve", action="store_true", help="同时启动Web + 定时采集")
    args = parser.parse_args()
    
    # 确保数据库已初始化
    init_database()
    init_cities(CITY_SOURCES)

    # 首次启动：检测N10，弹出下载向导（仅在没有明确命令参数时）
    no_wizard_args = {
        'status', 'export', 'sources', 'init', 'setup', 'web'
    }
    needs_wizard = not any(getattr(args, a, None) for a in no_wizard_args)
    if needs_wizard:
        # 只有检测到N10存在时才显示向导
        try:
            from collectors.hongye_n10 import HongyeN10Collector
            _n10 = HongyeN10Collector()
            if _n10.local_master.exists():
                first_run_wizard()
        except (FileNotFoundError, ImportError):
            pass  # 没有N10，不显示向导

    if args.setup:
        setup_lingcai()
    elif args.n10:
        run_n10_collect(cities=[args.city] if args.city else None)
    elif args.schedule:
        run_daemon()   # N10优先逻辑已内置到 run_daemon → run_schedule_once
    elif args.collect_now:
        run_schedule_once()   # 同上，自动选择N10或领材网
    elif args.web:
        run_web_server()
    elif args.serve:
        run_full_service()   # N10优先逻辑已内置
    elif args.sources:
        if check_credentials():
            show_lingcai_sources()
    elif args.status:
        show_status()
    elif args.export:
        conn = get_connection()
        city_row = conn.execute("SELECT id FROM cities WHERE name = ?", (args.export,)).fetchone()
        conn.close()
        if city_row:
            path = export_to_excel(city_row["id"])
            print(f"导出完成: {path}")
        else:
            print(f"未找到市州: {args.export}")
    elif args.init:
        print("[初始化] 数据库已就绪")
        show_status()
    elif args.priority:
        if check_credentials():
            run_lingcai_collect(cities=PRIORITY_CITIES, year=args.year)
    elif args.city:
        # 如果是领材网覆盖的市州，走领材网采集
        if args.city in LINGCAI_CITIES:
            if check_credentials():
                run_lingcai_collect(cities=[args.city], year=args.year)
        else:
            run_single_collect(args.city)
    else:
        # 默认采集所有市州
        if check_credentials():
            run_lingcai_collect(year=args.year)



# ── 宏业N10采集流程 ────────────────────────────────────────────

def run_n10_collect(cities=None, min_year=None):
    """通过宏业N10公开源采集信息价（最优方案，无需账号）。
    
    流程：
      1. 下载所有缺失的 zip 到 MATERINfOPRICEDB
      2. 读取每个城市的最新 .db3，提取价格数据
      3. 写入 V2 本地 SQLite 数据库
    
    参数:
        cities: 市州列表，默认全部已覆盖城市
        min_year: 只导入该年份及之后的数据
    """
    from collectors.hongye_n10 import HongyeN10Collector
    
    print(f"\n{'='*60}")
    print(f"  信息价采集（宏业N10公开源）")
    print(f"  时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*60}")
    
    try:
        collector = HongyeN10Collector()
    except FileNotFoundError as e:
        print(f"[错误] {e}")
        return []
    
    print(f"\n安装目录: {collector.install_dir}")
    
    # 第一步：下载缺失数据
    print(f"\n[1/3] 下载缺失数据...")
    periods = collector.list_all_periods()
    existing_count = sum(1 for p in periods if p['already_downloaded'])
    print(f"  总期刊: {len(periods)}，已下载: {existing_count}，待下载: {len(periods)-existing_count}")
    
    ok, failed = collector.download_missing(periods)
    print(f"  本次下载: 成功 {ok}，失败 {len(failed)}")
    
    # 第二步：读取价格数据
    print(f"\n[2/3] 读取价格数据...")
    all_prices = collector.read_all_prices(periods)
    # 按年份过滤
    if min_year:
        filtered_count = 0
        for city, issues in all_prices.items():
            original_len = len(issues)
            all_prices[city] = [
                i for i in issues
                if i.get('year', '') and int(i['year']) >= min_year
                or not i.get('year')  # 保留无年份信息的
            ]
            filtered_count += original_len - len(all_prices[city])
        # 清除空城市
        all_prices = {k: v for k, v in all_prices.items() if v}
        if filtered_count:
            print(f"  年份过滤({min_year}年+): 跳过 {filtered_count} 期")
    print(f"  已获取 {len(all_prices)} 个城市数据")
    
    # 第三步：写入数据库
    print(f"\n[3/3] 写入本地数据库...")
    conn = get_connection()
    results = []
    
    for city_name, issues in all_prices.items():
        if cities and city_name not in cities:
            continue
        
        city_row = conn.execute(
            "SELECT id FROM cities WHERE name = ?", (city_name,)
        ).fetchone()
        if not city_row:
            results.append({"city": city_name, "status": "error",
                           "message": f"数据库中没有 {city_name}"})
            continue
        
        city_id = city_row["id"]
        city_ok = 0
        
        for issue in issues:
            # 用 qkid 作为 issue_number 避免重复导入
            store_result = check_and_store_issue(
                city_id=city_id,
                issue_date=issue.get('issue_date', ''),
                issue_number=issue.get('qkid', ''),
                data_list=issue['items'],
                source_url=collector.SOURCE_URL,
                file_format="db3_from_hongye_n10",
            )
            if store_result['stored']:
                city_ok += 1
        
        total_items = sum(len(i['items']) for i in issues)
        status = "ok" if city_ok > 0 else "no_change"
        results.append({
            "city": city_name,
            "status": status,
            "message": f"{len(issues)}期，{total_items}条，新增{city_ok}期",
            "data_count": total_items,
        })
        print(f"  {city_name}: {len(issues)}期 {total_items}条 新增{city_ok}期")
    
    conn.close()
    
    # 汇总
    print(f"\n{'='*60}")
    print(f"  N10采集结果汇总")
    print(f"{'='*60}")
    ok_count   = sum(1 for r in results if r['status'] == 'ok')
    no_change  = sum(1 for r in results if r['status'] == 'no_change')
    err_count  = sum(1 for r in results if r['status'] == 'error')
    total_rows = sum(r.get('data_count', 0) for r in results)
    print(f"  更新: {ok_count}  无变化: {no_change}  错误: {err_count}")
    print(f"  数据总量: {total_rows} 条")
    print(f"{'='*60}")
    
    return results


if __name__ == "__main__":
    main()
