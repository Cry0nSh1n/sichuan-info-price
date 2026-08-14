"""
宏业N10信息价数据批量下载工具
从宏业服务器批量下载缺失的信息价数据文件（zip），解压到MATERINfOPRICEDB目录
"""
import sqlite3
import os
import sys
import zipfile
import time
import urllib.request
import urllib.error
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

# === 配置 ===
BASE_URL = "http://www.hysware.com:902/"
INSTALL_DIR = Path(r"D:\工作\清单计价专家N10")
DB_DIR = INSTALL_DIR / "DATABASE"
LOCAL_MASTER = DB_DIR / "LOCALMASTER.DB3"
MATERI_DIR = DB_DIR / "MATERINfOPRICEDB"
MAX_WORKERS = 5  # 并发下载线程数
MAX_RETRIES = 3  # 每个文件最大重试次数
TIMEOUT = 30     # 单个请求超时秒数


def get_existing_db3_ids():
    """获取已存在的db3文件ID集合（不含扩展名）"""
    if not MATERI_DIR.exists():
        MATERI_DIR.mkdir(parents=True, exist_ok=True)
    existing = set()
    for f in MATERI_DIR.glob("*.db3"):
        existing.add(f.stem.lower())
    return existing


def get_download_tasks(min_year=None):
    """从LOCALMASTER.DB3读取需要下载的任务
    
    min_year: 可选，只下载该年份及之后的数据（如 min_year=2025 只下载2025+）
    """
    if not LOCAL_MASTER.exists():
        print(f"[错误] 找不到 {LOCAL_MASTER}")
        sys.exit(1)
    
    conn = sqlite3.connect(str(LOCAL_MASTER))
    c = conn.cursor()
    c.execute("SELECT qkid, url, md5 FROM qkb WHERE url IS NOT NULL AND url != '' AND qkid != 'clmaster'")
    rows = c.fetchall()
    conn.close()
    
    tasks = []
    skipped_year = 0
    for qkid, url, expected_md5 in rows:
        # 检查本地是否已存在（通过文件名匹配）
        db3_path = MATERI_DIR / f"{qkid}.db3"
        if db3_path.exists() and db3_path.stat().st_size > 0:
            continue  # 已下载，跳过
        
        # 年份过滤：url格式 clkwj_sc_n10/{year}/{city_code}/{qkid}.zip
        if min_year:
            parts = url.split('/')
            if len(parts) >= 2:
                try:
                    year = int(parts[1])
                    if year < min_year:
                        skipped_year += 1
                        continue
                except ValueError:
                    pass
        
        full_url = BASE_URL + url
        tasks.append({
            'qkid': qkid,
            'url': full_url,
            'md5': expected_md5,
            'db3_path': db3_path,
        })
    
    if skipped_year > 0:
        print(f"[过滤] 跳过 {min_year} 年以前的 {skipped_year} 个文件")
    
    return tasks


def download_one(task):
    """下载单个zip文件并解压db3"""
    qkid = task['qkid']
    url = task['url']
    db3_path = task['db3_path']
    zip_path = MATERI_DIR / f"{qkid}.zip"
    
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            # 下载zip
            req = urllib.request.Request(url)
            req.add_header('User-Agent', 'N10DataDownloader/1.0')
            resp = urllib.request.urlopen(req, timeout=TIMEOUT)
            data = resp.read()
            resp.close()
            
            if len(data) < 100:
                return qkid, 'skip', f"文件太小({len(data)}B)，可能不存在"
            
            # 保存zip
            with open(zip_path, 'wb') as f:
                f.write(data)
            
            # 解压zip中的db3文件
            extracted = False
            with zipfile.ZipFile(zip_path, 'r') as zf:
                for name in zf.namelist():
                    if name.lower().endswith('.db3'):
                        # 提取到MATERINfOPRICEDB目录
                        zf.extract(name, str(MATERI_DIR))
                        extracted = True
            
            # 清理zip
            if zip_path.exists():
                zip_path.unlink()
            
            if extracted:
                size = db3_path.stat().st_size if db3_path.exists() else 0
                return qkid, 'ok', f"{len(data)}B -> {size}B"
            else:
                return qkid, 'warn', f"zip中无db3文件，内容: {zip_path.name}"
                
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return qkid, 'skip', f"404不存在"
            return qkid, 'fail', f"HTTP {e.code} (尝试{attempt}/{MAX_RETRIES})"
        except Exception as e:
            if attempt < MAX_RETRIES:
                time.sleep(1)
                continue
            return qkid, 'fail', f"{str(e)[:60]} (重试{MAX_RETRIES}次)"
    
    return qkid, 'fail', "未知错误"


def main(min_year=None):
    print("=" * 60)
    print("  宏业N10 信息价数据批量下载工具")
    print("=" * 60)
    
    # 检查环境
    print(f"\n安装目录: {INSTALL_DIR}")
    print(f"数据目录: {MATERI_DIR}")
    if min_year:
        print(f"年份过滤: {min_year}年及之后")
    
    # 统计已下载
    existing = get_existing_db3_ids()
    print(f"\n已下载: {len(existing)} 个db3文件")
    
    # 获取下载任务
    tasks = get_download_tasks(min_year=min_year)
    print(f"待下载: {len(tasks)} 个文件")
    
    if not tasks:
        print("\n所有数据已下载完成，无需操作！")
        return
    
    # 计算预估大小（按平均值估算）
    avg_size = 4 * 1024 * 1024  # 平均4MB
    total_est = len(tasks) * avg_size
    print(f"预估总量: ~{total_est / 1024 / 1024:.0f} MB")
    print(f"并发线程: {MAX_WORKERS}")
    print(f"\n开始下载...\n")
    
    # 开始下载
    stats = {'ok': 0, 'skip': 0, 'fail': 0, 'warn': 0}
    failed_tasks = []
    start_time = time.time()
    
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(download_one, t): t for t in tasks}
        
        for i, future in enumerate(as_completed(futures), 1):
            qkid, status, msg = future.result()
            stats[status] = stats.get(status, 0) + 1
            
            if status == 'fail':
                failed_tasks.append((qkid, msg))
            
            # 每10个或状态变化时打印进度
            if i % 10 == 0 or status != 'ok' or i == len(tasks):
                elapsed = time.time() - start_time
                speed = i / elapsed if elapsed > 0 else 0
                eta = (len(tasks) - i) / speed if speed > 0 else 0
                print(f"  [{i}/{len(tasks)}] {qkid[:8]}... {status} | "
                      f"速度:{speed:.1f}/s 预计剩余:{eta:.0f}s | "
                      f"成功:{stats['ok']} 跳过:{stats['skip']} 失败:{stats['fail']}")
    
    # 汇总报告
    elapsed = time.time() - start_time
    print(f"\n{'=' * 60}")
    print(f"  下载完成！耗时: {elapsed:.1f}秒")
    print(f"  成功: {stats['ok']}  跳过: {stats['skip']}  "
          f"失败: {stats['fail']}  警告: {stats['warn']}")
    
    if failed_tasks:
        print(f"\n  失败列表({len(failed_tasks)}个):")
        for qkid, msg in failed_tasks[:20]:
            print(f"    {qkid}: {msg}")
        if len(failed_tasks) > 20:
            print(f"    ... 等共{len(failed_tasks)}个")
    
    # 最终统计
    final_count = len(list(MATERI_DIR.glob("*.db3")))
    print(f"\n  当前MATERINfOPRICEDB目录共 {final_count} 个db3文件")
    print(f"{'=' * 60}")


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description="宏业N10信息价批量下载")
    parser.add_argument("--min-year", type=int, default=None,
                        help="只下载指定年份及之后的数据（如 --min-year 2025）")
    parser.add_argument("--years", type=int, default=None,
                        help="只下载最近N年的数据（如 --years 2）")
    args = parser.parse_args()

    min_year = args.min_year
    if args.years and not min_year:
        from datetime import datetime
        min_year = datetime.now().year - args.years + 1
        print(f"[设置] 只下载最近{args.years}年（{min_year}年及之后）的数据")

    main(min_year=min_year)
