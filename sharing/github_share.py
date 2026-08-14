# ============================================================
# GitHub社区共享模块
# 功能：一人下载领材网数据后，自动上传到GitHub仓库
#       其他用户从仓库直接获取，无需领材网账号
# ============================================================

import os
import json
import base64
import requests
from datetime import datetime

from config import GITHUB_TOKEN, GITHUB_REPO_OWNER, GITHUB_REPO_NAME, DOWNLOAD_DIR

# GitHub API
GH_API = "https://api.github.com"
REPO_PATH = f"{GITHUB_REPO_OWNER}/{GITHUB_REPO_NAME}"


def _gh_headers(token=None):
    """GitHub API请求头"""
    t = token or GITHUB_TOKEN
    return {
        "Authorization": f"token {t}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
    }


def _gh_headers_upload(token=None):
    """上传文件用的请求头（不需要Content-Type: json）"""
    t = token or GITHUB_TOKEN
    return {
        "Authorization": f"token {t}",
        "Accept": "application/vnd.github+json",
    }


def get_repo_file_list(path="", token=None):
    """获取仓库中指定路径下的文件列表
    
    返回:
        list: [{"name": "filename", "path": "full/path", "size": 123, "download_url": "..."}, ...]
    """
    try:
        resp = requests.get(
            f"{GH_API}/repos/{REPO_PATH}/contents/{path}",
            headers=_gh_headers(token),
            timeout=15
        )
        if resp.status_code == 200:
            items = resp.json()
            if isinstance(items, list):
                return [
                    {
                        "name": item["name"],
                        "path": item["path"],
                        "size": item.get("size", 0),
                        "download_url": item.get("download_url", ""),
                    }
                    for item in items
                ]
        elif resp.status_code == 404:
            return []
        else:
            print(f"[共享] 获取文件列表失败: {resp.status_code}")
            return []
    except Exception as e:
        print(f"[共享] 获取文件列表异常: {e}")
        return []


def upload_file(local_path, remote_path=None, commit_msg=None, token=None):
    """上传文件到GitHub仓库
    
    参数:
        local_path: 本地文件路径
        remote_path: 远程路径（相对于仓库根目录），默认 data/{filename}
        commit_msg: 提交信息
        token: GitHub token（默认用config中的）
    
    返回:
        bool: 是否成功
    """
    if not os.path.exists(local_path):
        print(f"[共享] 文件不存在: {local_path}")
        return False
    
    filename = os.path.basename(local_path)
    if remote_path is None:
        # 自动按 数据/{城市}/{年份}/{文件名} 组织
        remote_path = f"data/{filename}"
    
    if commit_msg is None:
        commit_msg = f"上传信息价数据: {filename}"
    
    try:
        # 读取文件并base64编码
        with open(local_path, 'rb') as f:
            content = base64.b64encode(f.read()).decode('utf-8')
        
        # 检查文件是否已存在（需要先获取SHA）
        existing = None
        try:
            check_resp = requests.get(
                f"{GH_API}/repos/{REPO_PATH}/contents/{remote_path}",
                headers=_gh_headers(token),
                timeout=10
            )
            if check_resp.status_code == 200:
                existing = check_resp.json().get("sha")
        except Exception:
            pass
        
        # 上传/更新文件
        payload = {
            "message": commit_msg,
            "content": content,
        }
        if existing:
            payload["sha"] = existing
        
        resp = requests.put(
            f"{GH_API}/repos/{REPO_PATH}/contents/{remote_path}",
            headers=_gh_headers(token),
            json=payload,
            timeout=60
        )
        
        if resp.status_code in (200, 201):
            print(f"[共享] 上传成功: {remote_path}")
            return True
        else:
            print(f"[共享] 上传失败: {resp.status_code} - {resp.text[:200]}")
            return False
    except Exception as e:
        print(f"[共享] 上传异常: {e}")
        return False


def download_file(remote_path, local_path=None, token=None):
    """从GitHub仓库下载文件
    
    参数:
        remote_path: 仓库中的文件路径
        local_path: 本地保存路径（默认保存到 DOWNLOAD_DIR）
        token: GitHub token（公开仓库可以不提供）
    
    返回:
        str: 下载后的本地文件路径，失败返回None
    """
    try:
        # 优先使用 raw URL（公开仓库无需token）
        raw_url = f"https://raw.githubusercontent.com/{REPO_PATH}/main/{remote_path}"
        resp = requests.get(raw_url, timeout=60)
        
        if resp.status_code != 200:
            # 尝试用API获取
            if token:
                api_resp = requests.get(
                    f"{GH_API}/repos/{REPO_PATH}/contents/{remote_path}",
                    headers=_gh_headers(token),
                    timeout=15
                )
                if api_resp.status_code == 200:
                    content = base64.b64decode(api_resp.json()["content"])
                else:
                    print(f"[共享] API获取失败: {api_resp.status_code}")
                    return None
            else:
                print(f"[共享] 下载失败: HTTP {resp.status_code}")
                return None
        else:
            content = resp.content
        
        # 保存文件
        if local_path is None:
            filename = os.path.basename(remote_path)
            local_path = os.path.join(DOWNLOAD_DIR, filename)
        
        os.makedirs(os.path.dirname(local_path), exist_ok=True)
        with open(local_path, 'wb') as f:
            f.write(content)
        
        print(f"[共享] 下载成功: {os.path.basename(local_path)} ({len(content)} bytes)")
        return local_path
    except Exception as e:
        print(f"[共享] 下载异常: {e}")
        return None


def check_data_available(city_name, year, month=None):
    """检查共享仓库中是否有指定数据
    
    参数:
        city_name: 市州名称
        year: 年份
        month: 月份（可选，不指定则检查该年是否有任何数据）
    
    返回:
        list: 匹配的文件列表
    """
    remote_dir = f"data/{city_name}/{year}"
    files = get_repo_file_list(remote_dir)
    
    if month:
        month_str = f"{month:02d}"
        files = [f for f in files if month_str in f["name"]]
    
    return files


def get_shared_data_index():
    """获取共享仓库中所有数据的索引
    
    返回:
        dict: {city_name: {year: [file_info, ...]}}
    """
    index = {}
    root_files = get_repo_file_list("data")
    
    for item in root_files:
        city_name = item["name"]
        if item.get("download_url") is None:  # 是目录
            year_files = get_repo_file_list(f"data/{city_name}")
            index[city_name] = {}
            for yf in year_files:
                year = yf["name"]
                if yf.get("download_url") is None:  # 是年份目录
                    month_files = get_repo_file_list(f"data/{city_name}/{year}")
                    index[city_name][year] = month_files
    
    return index


def upload_collected_data(city_name, year, local_path, token=None):
    """将采集到的数据上传到共享仓库
    
    自动组织路径: data/{city_name}/{year}/{filename}
    """
    filename = os.path.basename(local_path)
    remote_path = f"data/{city_name}/{year}/{filename}"
    commit_msg = f"上传 {city_name} {year}年 信息价: {filename}"
    return upload_file(local_path, remote_path, commit_msg, token)
