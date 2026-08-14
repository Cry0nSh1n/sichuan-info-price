"""
宏业N10信息价采集器 - 直接从宏业公开下载服务器批量获取
数据源：http://www.hysware.com:902/（公开，无需认证）
覆盖：四川省全部21个市州信息价

流程：
  1. 读取 LOCALMASTER.DB3 获取全部期刊索引
  2. 检查 MATERINfOPRICEDB 已有哪些 .db3，找出缺失期
  3. 并发下载 zip → 解压 .db3
  4. 读取 cljgb 表，返回标准格式数据供 V2 系统入库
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
from datetime import datetime


# ── 常量 ────────────────────────────────────────────────────
BASE_URL    = "http://www.hysware.com:902/"
MAX_WORKERS = 5       # 并发下载线程
MAX_RETRIES = 3       # 单文件重试次数
TIMEOUT     = 30      # HTTP 超时秒数

# N10 内部城市 ID → 标准名称
CITY_ID_MAP = {
    "51":   "四川省站",
    "5101": "成都市",
    "5103": "自贡市",
    "5104": "攀枝花市",
    "5105": "泸州市",
    "5106": "德阳市",
    "5107": "绵阳市",
    "5108": "广元市",
    "5109": "遂宁市",
    "5110": "内江市",
    "5111": "乐山市",
    "5113": "南充市",
    "5115": "宜宾市",
    "5116": "广安市",   # 注：5116 官方编码为广安，N10 中可能存在偏差
    "5117": "达州市",
    "5118": "雅安市",
    "5119": "巴中市",
    "5120": "资阳市",
    "5132": "阿坝州",
    "5133": "甘孜州",
    "5134": "凉山州",
    "5120": "遂宁市",   # 5120 在 jgly 表中对应遂宁，按实际 jgly 为准
}


class HongyeN10Collector:
    """宏业 N10 公开源采集器"""

    SOURCE_NAME = "宏业N10"
    SOURCE_URL  = BASE_URL

    def __init__(self, n10_install_dir=None):
        self.install_dir = Path(n10_install_dir or self._detect_install_dir())
        self.db_dir      = self.install_dir / "DATABASE"
        self.materi_dir  = self.db_dir / "MATERINfOPRICEDB"
        self.local_master = self.db_dir / "LOCALMASTER.DB3"
        self.cl_master    = self.db_dir / "CLMASTER.DB3"

    # ── 安装路径探测 ──────────────────────────────────────────
    @staticmethod
    def _detect_install_dir():
        candidates = [
            r"D:\工作\清单计价专家N10",
            r"C:\Program Files\清单计价专家N10",
            r"C:\Program Files (x86)\清单计价专家N10",
        ]
        for p in candidates:
            if (Path(p) / "DATABASE").exists():
                return Path(p)
        raise FileNotFoundError(
            f"未找到宏业N10安装目录，请传入 n10_install_dir 参数。\n"
            f"已检查：{candidates}"
        )

    # ── 数据库连接工具 ────────────────────────────────────────
    @staticmethod
    def _connect(db_path):
        if not Path(db_path).exists():
            raise FileNotFoundError(f"数据库不存在：{db_path}")
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        return conn

    # ── 读取 jgly 城市 ID→名称映射 ────────────────────────────
    def load_city_id_map(self):
        """
        从 CLMASTER.DB3 的 jgly 表读取真实映射，
        返回 {"51": "四川省站", "5101": "成都市", ...}
        """
        mapping = dict(CITY_ID_MAP)   # 先用默认兜底
        try:
            conn = self._connect(self.cl_master)
            rows = conn.execute("SELECT id, mc FROM jgly").fetchall()
            conn.close()
            for r in rows:
                mapping[str(r['id'])] = r['mc']
            print(f"[N10] 从 jgly 加载 {len(rows)} 条城市映射")
        except Exception as e:
            print(f"[N10] 读取 jgly 失败，使用默认映射：{e}")
        return mapping

    # ── 已存在的 db3 文件集合 ─────────────────────────────────
    def get_existing_ids(self):
        self.materi_dir.mkdir(parents=True, exist_ok=True)
        return {f.stem.lower() for f in self.materi_dir.glob("*.db3")}

    # ── 解析全部期刊任务 ──────────────────────────────────────
    def list_all_periods(self):
        """
        读取 LOCALMASTER.DB3，返回全部期刊列表。
        每项：
          qkid, url_path, year, city_code, city_name, issue_name,
          issue_date(yyyymm), already_downloaded
        """
        conn = self._connect(self.local_master)
        rows = conn.execute(
            "SELECT qkid, url, gxlx FROM qkb "
            "WHERE url IS NOT NULL AND url != '' AND qkid != 'clmaster'"
        ).fetchall()

        city_map = self.load_city_id_map()
        existing = self.get_existing_ids()

        periods = []
        for r in rows:
            qkid     = r['qkid']
            url_path = r['url']   # e.g. clkwj_sc_n10/2026/5101/xxxx.zip

            # 解析年份和城市代码
            parts = url_path.split('/')
            year       = parts[1] if len(parts) >= 2 else ""
            city_code  = parts[2] if len(parts) >= 3 else ""
            city_name  = city_map.get(city_code, f"未知({city_code})")

            periods.append({
                "qkid":              qkid,
                "url_path":          url_path,
                "full_url":          BASE_URL + url_path,
                "year":              year,
                "city_code":         city_code,
                "city_name":         city_name,
                "already_downloaded": qkid.lower() in existing,
            })
        conn.close()
        return periods

    # ── 下载单个 zip 并解压 db3 ───────────────────────────────
    @staticmethod
    def _download_one(qkid, full_url, materi_dir):
        zip_path = materi_dir / f"{qkid}.zip"
        db3_path = materi_dir / f"{qkid}.db3"

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                req = urllib.request.Request(full_url)
                req.add_header('User-Agent', 'N10Collector/1.0')
                resp = urllib.request.urlopen(req, timeout=TIMEOUT)
                data = resp.read()
                resp.close()

                if len(data) < 100:
                    return qkid, 'skip', f"文件过小({len(data)}B)"

                with open(zip_path, 'wb') as f:
                    f.write(data)

                extracted = False
                with zipfile.ZipFile(zip_path, 'r') as zf:
                    for name in zf.namelist():
                        if name.lower().endswith('.db3'):
                            zf.extract(name, str(materi_dir))
                            extracted = True
                if zip_path.exists():
                    zip_path.unlink()

                if extracted and db3_path.exists():
                    size = db3_path.stat().st_size
                    return qkid, 'ok', f"{len(data)}B→db3({size}B)"
                elif extracted:
                    return qkid, 'warn', "解压成功但未找到db3"
                else:
                    return qkid, 'warn', "zip中无db3文件"

            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return qkid, 'skip', "404不存在"
                if attempt < MAX_RETRIES:
                    time.sleep(1)
                    continue
                return qkid, 'fail', f"HTTP {e.code}"
            except Exception as e:
                if attempt < MAX_RETRIES:
                    time.sleep(1)
                    continue
                return qkid, 'fail', str(e)[:60]

        return qkid, 'fail', "未知错误"

    # ── 获取城市分组摘要（用于交互式选择）──────────────────────
    def get_cities_summary(self, periods=None):
        """
        按城市分组统计，返回 [(city_code, city_name, total, downloaded)] 列表。
        """
        if periods is None:
            periods = self.list_all_periods()

        city_stats = {}
        for p in periods:
            code = p['city_code']
            if code not in city_stats:
                city_stats[code] = {
                    'city_code': code,
                    'city_name': p['city_name'],
                    'total': 0,
                    'downloaded': 0,
                }
            city_stats[code]['total'] += 1
            if p['already_downloaded']:
                city_stats[code]['downloaded'] += 1

        return sorted(city_stats.values(), key=lambda x: x['city_name'])

    # ── 批量下载缺失数据 ──────────────────────────────────────
    def download_missing(self, periods=None, max_workers=MAX_WORKERS,
                          city_codes=None):
        """
        下载 periods 中尚未下载的期刊。
        city_codes: 可选，只下载指定城市代码的数据。
        返回 (downloaded_count, failed_list)
        """
        if periods is None:
            periods = self.list_all_periods()

        pending = [p for p in periods if not p['already_downloaded']]
        if city_codes:
            codes = set(city_codes)
            pending = [p for p in pending if p['city_code'] in codes]
        total   = len(pending)
        print(f"[N10] 待下载 {total} 个期刊")

        if total == 0:
            return 0, []

        stats   = {'ok': 0, 'skip': 0, 'fail': 0, 'warn': 0}
        failed  = []
        t0      = time.time()

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {
                pool.submit(
                    self._download_one, p['qkid'], p['full_url'], self.materi_dir
                ): p
                for p in pending
            }
            for i, fut in enumerate(as_completed(futures), 1):
                qkid, status, msg = fut.result()
                stats[status] = stats.get(status, 0) + 1
                if status == 'fail':
                    failed.append((qkid, msg))
                if i % 10 == 0 or i == total:
                    speed = i / max(time.time() - t0, 0.1)
                    eta   = (total - i) / max(speed, 0.01)
                    print(
                        f"  [{i}/{total}] "
                        f"OK:{stats['ok']} 跳过:{stats['skip']} "
                        f"失败:{stats['fail']}  "
                        f"{speed:.1f}/s 剩余{eta:.0f}s"
                    )

        return stats['ok'], failed

    # ── 从 db3 读取价格数据 ───────────────────────────────────
    @staticmethod
    def read_prices_from_db3(db3_path):
        """
        读取单个 .db3 文件的 cljgb 表，返回标准价格条目列表。
        字段映射：
          clmc → material_name
          clgg → specification
          cldw → unit
          csj  → price         (除税价)
          hsj  → price_with_tax(含税价)
          clcd → remark        (产地)
          dqdm → sub_region    (区县代码)
          clpp → brand         (品牌)
        """
        conn = sqlite3.connect(str(db3_path))
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                "SELECT clmc, clgg, cldw, csj, hsj, clcd, dqdm, clpp, clms "
                "FROM cljgb "
                "WHERE clmc IS NOT NULL AND clmc != ''"
            ).fetchall()
        except sqlite3.OperationalError:
            conn.close()
            return []
        conn.close()

        items = []
        for r in rows:
            # 优先取除税价，为 0 则取含税价
            price     = r['csj'] or 0.0
            price_tax = r['hsj'] or 0.0
            if price == 0.0 and price_tax > 0:
                price     = price_tax
                price_tax = 0.0

            items.append({
                "material_name": r['clmc'] or "",
                "specification": r['clgg'] or "",
                "unit":          r['cldw'] or "",
                "price":         float(price) if price else 0.0,
                "price_with_tax":float(price_tax) if price_tax else 0.0,
                "price_type":    "除税价" if (r['csj'] or 0) > 0 else "含税价",
                "sub_region":    r['dqdm'] or "",
                "remark":        r['clms'] or r['clcd'] or "",
            })
        return items

    # ── 按城市分组读取所有价格 ─────────────────────────────────
    def read_all_prices(self, periods=None):
        """
        读取 MATERINfOPRICEDB 中所有 db3，按城市分组返回价格数据。

        返回：
          {
            "成都市": [
              {"issue_date": "2026-06", "items": [...]},
              ...
            ],
            ...
          }
        """
        if periods is None:
            periods = self.list_all_periods()

        existing = self.get_existing_ids()
        result   = {}

        for p in periods:
            if p['qkid'].lower() not in existing:
                continue
            db3 = self.materi_dir / f"{p['qkid']}.db3"
            if not db3.exists():
                continue

            items = self.read_prices_from_db3(db3)
            if not items:
                continue

            city = p['city_name']
            result.setdefault(city, []).append({
                "issue_date": p.get('issue_date', ''),
                "qkid":       p['qkid'],
                "year":       p.get('year', ''),
                "items":      items,
            })

        return result

    # ── 一键执行：下载 + 返回最新价格 ──────────────────────────
    def collect_latest(self):
        """
        供 V2 采集调度器调用。
        下载缺失数据后，返回每个城市最新一期的价格条目。
        """
        self.download_missing()

        periods = self.list_all_periods()
        all_prices = self.read_all_prices(periods)

        latest_by_city = {}
        for city, issues in all_prices.items():
            # 按 issue_date 倒序，取最新
            issues_sorted = sorted(issues, key=lambda x: x.get('issue_date', ''), reverse=True)
            if issues_sorted:
                latest_by_city[city] = issues_sorted[0]

        return latest_by_city


# ── 独立运行入口 ──────────────────────────────────────────────
if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description="宏业N10信息价批量下载工具")
    parser.add_argument("--n10-dir", default=None,
                        help="N10安装目录，默认自动检测")
    parser.add_argument("--download-only", action="store_true",
                        help="只下载，不显示价格摘要")
    args = parser.parse_args()

    print("=" * 60)
    print("  宏业N10 信息价批量采集工具")
    print("=" * 60)

    collector = HongyeN10Collector(args.n10_dir)
    print(f"\n安装目录 : {collector.install_dir}")
    print(f"数据目录 : {collector.materi_dir}")

    periods = collector.list_all_periods()
    existing_count = sum(1 for p in periods if p['already_downloaded'])
    print(f"总期刊数 : {len(periods)}")
    print(f"已下载   : {existing_count}")
    print(f"待下载   : {len(periods) - existing_count}")

    if not args.download_only:
        ok, failed = collector.download_missing(periods)
        print(f"\n下载完成：成功 {ok}，失败 {len(failed)}")
        if failed:
            print("失败列表：")
            for qkid, msg in failed[:20]:
                print(f"  {qkid}: {msg}")

        # 按城市汇总
        all_prices = collector.read_all_prices(periods)
        print(f"\n已获取 {len(all_prices)} 个城市数据：")
        for city, issues in sorted(all_prices.items()):
            total_rows = sum(len(i['items']) for i in issues)
            print(f"  {city}: {len(issues)}期，共 {total_rows} 条价格")
    else:
        collector.download_missing(periods)
        print("\n下载完成。")
