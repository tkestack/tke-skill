#!/usr/bin/env python3
"""
腾讯云 TKE CLI - 轻量级 TKE 集群管理、K8s 操作与 TCR 镜像仓库命令行工具

支持通过环境变量或命令行参数传入腾讯云凭证。
依赖：pip install tencentcloud-sdk-python-tke tencentcloud-sdk-python-tcr
外部依赖：kubectl、helm（用于集群内操作）
"""

import argparse
import json
import os
import sys
import subprocess
import shutil
import time
from pathlib import Path


# ========== 常量配置 ==========
KUBECONFIG_CACHE_DIR = Path.home() / ".tke-skill"
KUBECONFIG_CACHE_TTL = 3600  # kubeconfig 缓存有效期（秒），默认 1 小时

# TCR 个人版镜像仓库地址（按地域）
TCR_PERSONAL_DOMAINS = {
    "ap-guangzhou": "ccr.ccs.tencentyun.com",
    "ap-shanghai": "ccr.ccs.tencentyun.com",
    "ap-beijing": "ccr.ccs.tencentyun.com",
    "ap-chengdu": "ccr.ccs.tencentyun.com",
    "ap-chongqing": "ccr.ccs.tencentyun.com",
    "ap-nanjing": "ccr.ccs.tencentyun.com",
    "ap-hongkong": "hkccr.ccs.tencentyun.com",
    "ap-singapore": "sgccr.ccs.tencentyun.com",
    "ap-tokyo": "jpccr.ccs.tencentyun.com",
    "ap-seoul": "krccr.ccs.tencentyun.com",
    "ap-mumbai": "inccr.ccs.tencentyun.com",
    "ap-bangkok": "thccr.ccs.tencentyun.com",
    "na-siliconvalley": "usw.ccr.ccs.tencentyun.com",
    "na-toronto": "caccr.ccs.tencentyun.com",
    "eu-frankfurt": "deccr.ccs.tencentyun.com",
}
TCR_DEFAULT_DOMAIN = "ccr.ccs.tencentyun.com"


def get_credentials(args):
    """获取腾讯云凭证（命令行参数优先，环境变量兜底）"""
    secret_id = getattr(args, 'secret_id', None) or os.getenv("TENCENTCLOUD_SECRET_ID")
    secret_key = getattr(args, 'secret_key', None) or os.getenv("TENCENTCLOUD_SECRET_KEY")
    if not secret_id or not secret_key:
        print("错误：未提供腾讯云凭证。请通过 --secret-id/--secret-key 参数或环境变量 TENCENTCLOUD_SECRET_ID/TENCENTCLOUD_SECRET_KEY 配置。", file=sys.stderr)
        sys.exit(1)
    return secret_id, secret_key


def create_common_client(secret_id, secret_key, region, version="2018-05-25"):
    """创建腾讯云通用客户端"""
    from tencentcloud.common import credential
    from tencentcloud.common.profile.client_profile import ClientProfile
    from tencentcloud.common.profile.http_profile import HttpProfile
    from tencentcloud.common.common_client import CommonClient

    cred = credential.Credential(secret_id, secret_key)
    http_profile = HttpProfile()
    http_profile.endpoint = "tke.tencentcloudapi.com"
    client_profile = ClientProfile()
    client_profile.httpProfile = http_profile
    return CommonClient("tke", version, cred, region, profile=client_profile)


def create_tcr_client(secret_id, secret_key, region, version="2019-09-24"):
    """创建腾讯云 TCR 客户端"""
    from tencentcloud.common import credential
    from tencentcloud.common.profile.client_profile import ClientProfile
    from tencentcloud.common.profile.http_profile import HttpProfile
    from tencentcloud.common.common_client import CommonClient

    cred = credential.Credential(secret_id, secret_key)
    http_profile = HttpProfile()
    http_profile.endpoint = "tcr.tencentcloudapi.com"
    client_profile = ClientProfile()
    client_profile.httpProfile = http_profile
    return CommonClient("tcr", version, cred, region, profile=client_profile)


def call_api(client, action, params=None):
    """调用 API 并返回解析后的 Response"""
    resp = client.call(action, params or {})
    data = json.loads(resp)
    return data.get("Response", data)


def print_json(data):
    """格式化输出 JSON"""
    print(json.dumps(data, indent=2, ensure_ascii=False))


def check_binary(name):
    """检查命令行工具是否已安装"""
    if not shutil.which(name):
        print(f"错误：未找到 {name} 命令。请先安装 {name}。", file=sys.stderr)
        sys.exit(1)


# ========== kubeconfig 缓存管理 ==========

def get_kubeconfig_cache_path(cluster_id, is_extranet=False):
    """获取 kubeconfig 缓存文件路径"""
    suffix = "-extranet" if is_extranet else "-intranet"
    return KUBECONFIG_CACHE_DIR / f"kubeconfig-{cluster_id}{suffix}"


def is_kubeconfig_cache_valid(cache_path):
    """检查 kubeconfig 缓存是否有效（存在且未过期）"""
    if not cache_path.exists():
        return False
    mtime = cache_path.stat().st_mtime
    return (time.time() - mtime) < KUBECONFIG_CACHE_TTL


def fetch_kubeconfig_content(secret_id, secret_key, region, cluster_id, is_extranet=False):
    """从 TKE API 获取 kubeconfig 内容"""
    client = create_common_client(secret_id, secret_key, region)
    params = {"ClusterId": cluster_id}
    if is_extranet:
        params["IsExtranet"] = True
    result = call_api(client, "DescribeClusterKubeconfig", params)
    kubeconfig = result.get("Kubeconfig", "")
    if not kubeconfig:
        raise RuntimeError(f"无法获取集群 {cluster_id} 的 kubeconfig，请检查集群是否已开启{'外网' if is_extranet else '内网'}访问端点")
    return kubeconfig


def save_kubeconfig_cache(cache_path, kubeconfig_content):
    """保存 kubeconfig 到缓存文件"""
    KUBECONFIG_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(kubeconfig_content)
    # 设置文件权限为 600（仅所有者可读写）
    cache_path.chmod(0o600)


def get_kubeconfig_path(args, cluster_id, is_extranet=False):
    """
    获取 kubeconfig 文件路径（核心函数）
    
    自动处理缓存逻辑：
    1. 如果缓存有效，直接返回缓存路径
    2. 如果缓存无效或不存在，从 TKE API 获取并缓存
    
    Args:
        args: 命令行参数（包含凭证和地域信息）
        cluster_id: 集群 ID
        is_extranet: 是否使用外网访问
    
    Returns:
        Path: kubeconfig 文件路径
    """
    cache_path = get_kubeconfig_cache_path(cluster_id, is_extranet)
    
    if is_kubeconfig_cache_valid(cache_path):
        return cache_path
    
    # 缓存无效，重新获取
    secret_id, secret_key = get_credentials(args)
    kubeconfig_content = fetch_kubeconfig_content(
        secret_id, secret_key, args.region, cluster_id, is_extranet
    )
    save_kubeconfig_cache(cache_path, kubeconfig_content)
    return cache_path


def run_kubectl(kubeconfig_path, kubectl_args, capture_output=True):
    """
    使用指定的 kubeconfig 执行 kubectl 命令
    
    Args:
        kubeconfig_path: kubeconfig 文件路径
        kubectl_args: kubectl 命令参数列表
        capture_output: 是否捕获输出
    
    Returns:
        subprocess.CompletedProcess: 命令执行结果
    """
    cmd = ["kubectl", f"--kubeconfig={kubeconfig_path}"] + kubectl_args
    
    result = subprocess.run(
        cmd,
        capture_output=capture_output,
        text=True
    )
    return result


def cmd_kubeconfig_cache(args):
    """管理 kubeconfig 缓存"""
    if args.clear:
        # 清除缓存
        if KUBECONFIG_CACHE_DIR.exists():
            import shutil
            shutil.rmtree(KUBECONFIG_CACHE_DIR)
            print(f"已清除 kubeconfig 缓存目录: {KUBECONFIG_CACHE_DIR}")
        else:
            print("缓存目录不存在，无需清除")
        return
    
    if args.list:
        # 列出缓存
        if not KUBECONFIG_CACHE_DIR.exists():
            print("缓存目录不存在")
            return
        
        cache_files = list(KUBECONFIG_CACHE_DIR.glob("kubeconfig-*"))
        if not cache_files:
            print("没有缓存的 kubeconfig")
            return
        
        print(f"缓存目录: {KUBECONFIG_CACHE_DIR}")
        print(f"缓存有效期: {KUBECONFIG_CACHE_TTL} 秒 ({KUBECONFIG_CACHE_TTL // 60} 分钟)")
        print("-" * 60)
        
        for cache_file in sorted(cache_files):
            mtime = cache_file.stat().st_mtime
            age = time.time() - mtime
            is_valid = age < KUBECONFIG_CACHE_TTL
            status = "✓ 有效" if is_valid else "✗ 已过期"
            age_str = f"{int(age // 60)} 分钟前"
            print(f"  {cache_file.name}: {status} ({age_str})")
        return
    
    if args.refresh and args.cluster_id:
        # 刷新指定集群的缓存
        is_extranet = getattr(args, 'is_extranet', False)
        cache_path = get_kubeconfig_cache_path(args.cluster_id, is_extranet)
        
        # 删除旧缓存（如果存在）
        if cache_path.exists():
            cache_path.unlink()
        
        # 重新获取
        kubeconfig_path = get_kubeconfig_path(args, args.cluster_id, is_extranet)
        print(f"已刷新 kubeconfig 缓存: {kubeconfig_path}")
        return
    
    # 默认行为：显示帮助
    print("用法:")
    print("  --list          列出所有缓存的 kubeconfig")
    print("  --clear         清除所有缓存")
    print("  --refresh       刷新指定集群的 kubeconfig（需要 --cluster-id）")


# ========== K8s 集群内操作命令 ==========

def cmd_kubectl_apply(args):
    """应用 K8s 资源配置（kubectl apply）"""
    # 获取 kubeconfig
    is_extranet = getattr(args, 'is_extranet', False)
    kubeconfig_path = get_kubeconfig_path(args, args.cluster_id, is_extranet)
    
    # 构建 kubectl 命令参数
    kubectl_args = ["apply"]
    
    # YAML 内容来源
    yaml_content = None
    
    if args.yaml:
        # 从命令行参数传入 YAML 内容
        yaml_content = args.yaml
        kubectl_args.extend(["-f", "-"])  # 从 stdin 读取
    elif args.file:
        # 从文件读取
        file_path = Path(args.file)
        if not file_path.exists():
            print(f"错误: 文件不存在: {args.file}", file=sys.stderr)
            sys.exit(1)
        kubectl_args.extend(["-f", args.file])
    else:
        print("错误: 必须指定 --yaml 或 --file 参数", file=sys.stderr)
        sys.exit(1)
    
    # 命名空间
    if args.namespace:
        kubectl_args.extend(["-n", args.namespace])
    
    # dry-run 模式
    if args.dry_run:
        kubectl_args.extend(["--dry-run=client"])
    
    # 执行 kubectl
    if yaml_content:
        # 通过 stdin 传入 YAML
        cmd = ["kubectl", f"--kubeconfig={kubeconfig_path}"] + kubectl_args
        result = subprocess.run(
            cmd,
            input=yaml_content,
            capture_output=True,
            text=True
        )
    else:
        result = run_kubectl(kubeconfig_path, kubectl_args, capture_output=True)
    
    if result.returncode != 0:
        print(f"错误: kubectl apply 执行失败", file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    
    # 输出结果
    if result.stdout:
        print(result.stdout, end='')


def cmd_kubectl_get(args):
    """获取 K8s 资源（kubectl get）"""
    # 获取 kubeconfig
    is_extranet = getattr(args, 'is_extranet', False)
    kubeconfig_path = get_kubeconfig_path(args, args.cluster_id, is_extranet)
    
    # 构建 kubectl 命令参数
    kubectl_args = ["get", args.resource]
    
    # 资源名称（可选）
    if args.name:
        kubectl_args.append(args.name)
    
    # 命名空间
    if args.namespace:
        kubectl_args.extend(["-n", args.namespace])
    elif args.all_namespaces:
        kubectl_args.append("-A")
    
    # 输出格式
    if args.output:
        kubectl_args.extend(["-o", args.output])
    
    # 标签选择器
    if args.selector:
        kubectl_args.extend(["-l", args.selector])
    
    # 显示更多信息
    if args.wide:
        kubectl_args.extend(["-o", "wide"])
    
    # 执行 kubectl
    result = run_kubectl(kubeconfig_path, kubectl_args, capture_output=True)
    
    if result.returncode != 0:
        print(f"错误: kubectl 执行失败", file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    
    # 输出结果
    if result.stdout:
        print(result.stdout, end='')


def cmd_kubectl_delete(args):
    """删除 K8s 资源（kubectl delete）"""
    # 获取 kubeconfig
    is_extranet = getattr(args, 'is_extranet', False)
    kubeconfig_path = get_kubeconfig_path(args, args.cluster_id, is_extranet)
    
    # 构建 kubectl 命令参数
    kubectl_args = ["delete"]
    
    # 支持两种删除方式：
    # 1. kubectl delete <resource> <name>
    # 2. kubectl delete -f <file>
    
    if args.file:
        # 从文件删除
        file_path = Path(args.file)
        if not file_path.exists():
            print(f"错误: 文件不存在: {args.file}", file=sys.stderr)
            sys.exit(1)
        kubectl_args.extend(["-f", args.file])
    elif args.resource:
        # 按资源类型删除
        kubectl_args.append(args.resource)
        if args.name:
            kubectl_args.append(args.name)
        elif args.selector:
            kubectl_args.extend(["-l", args.selector])
        elif not args.all:
            print("错误: 必须指定 --name、--selector 或 --all 之一", file=sys.stderr)
            sys.exit(1)
    else:
        print("错误: 必须指定资源类型或 --file 参数", file=sys.stderr)
        sys.exit(1)
    
    # 命名空间
    if args.namespace:
        kubectl_args.extend(["-n", args.namespace])
    elif args.all_namespaces:
        kubectl_args.append("-A")
    
    # 删除所有该类型的资源
    if args.all:
        kubectl_args.append("--all")
    
    # 强制删除（跳过确认）
    if args.force:
        kubectl_args.extend(["--grace-period=0", "--force"])
    
    # 等待删除完成
    if args.wait:
        kubectl_args.append("--wait=true")
    else:
        kubectl_args.append("--wait=false")
    
    # 执行 kubectl
    result = run_kubectl(kubeconfig_path, kubectl_args, capture_output=True)
    
    if result.returncode != 0:
        print(f"错误: kubectl delete 执行失败", file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    
    # 输出结果
    if result.stdout:
        print(result.stdout, end='')


def cmd_pods_list(args):
    """列出 Pod（kubectl get pods 的便捷封装）"""
    # 获取 kubeconfig
    is_extranet = getattr(args, 'is_extranet', False)
    kubeconfig_path = get_kubeconfig_path(args, args.cluster_id, is_extranet)
    
    # 构建 kubectl 命令参数
    kubectl_args = ["get", "pods"]
    
    # 命名空间
    if args.all_namespaces:
        kubectl_args.append("-A")
    elif args.namespace:
        kubectl_args.extend(["-n", args.namespace])
    
    # 标签选择器
    if args.selector:
        kubectl_args.extend(["-l", args.selector])
    
    # 输出格式
    if args.output:
        kubectl_args.extend(["-o", args.output])
    elif args.wide:
        kubectl_args.extend(["-o", "wide"])
    
    # 显示标签
    if args.show_labels:
        kubectl_args.append("--show-labels")
    
    # 执行 kubectl
    result = run_kubectl(kubeconfig_path, kubectl_args, capture_output=True)
    
    if result.returncode != 0:
        print(f"错误: 获取 Pod 列表失败", file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    
    # 输出结果
    if result.stdout:
        print(result.stdout, end='')


def cmd_pods_logs(args):
    """查看 Pod 日志（kubectl logs 的便捷封装）"""
    # 获取 kubeconfig
    is_extranet = getattr(args, 'is_extranet', False)
    kubeconfig_path = get_kubeconfig_path(args, args.cluster_id, is_extranet)
    
    # 构建 kubectl 命令参数
    kubectl_args = ["logs", args.pod]
    
    # 命名空间
    if args.namespace:
        kubectl_args.extend(["-n", args.namespace])
    
    # 容器名称（多容器 Pod 时需要指定）
    if args.container:
        kubectl_args.extend(["-c", args.container])
    
    # 显示所有容器的日志
    if args.all_containers:
        kubectl_args.append("--all-containers=true")
    
    # 显示前一个容器的日志（重启后）
    if args.previous:
        kubectl_args.append("--previous")
    
    # 显示时间戳
    if args.timestamps:
        kubectl_args.append("--timestamps")
    
    # 限制行数
    if args.tail is not None:
        kubectl_args.extend(["--tail", str(args.tail)])
    
    # 从指定时间开始
    if args.since:
        kubectl_args.extend(["--since", args.since])
    
    # 实时跟踪日志
    if args.follow:
        kubectl_args.append("-f")
    
    # 执行 kubectl
    result = run_kubectl(kubeconfig_path, kubectl_args, capture_output=True)
    
    if result.returncode != 0:
        print(f"错误: 获取 Pod 日志失败", file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    
    # 输出结果
    if result.stdout:
        print(result.stdout, end='')


def cmd_events(args):
    """查看 K8s 事件（kubectl get events 的便捷封装）"""
    # 获取 kubeconfig
    is_extranet = getattr(args, 'is_extranet', False)
    kubeconfig_path = get_kubeconfig_path(args, args.cluster_id, is_extranet)
    
    # 构建 kubectl 命令参数
    kubectl_args = ["get", "events"]
    
    # 命名空间
    if args.all_namespaces:
        kubectl_args.append("-A")
    elif args.namespace:
        kubectl_args.extend(["-n", args.namespace])
    
    # 按时间排序（默认最新的在最后）
    kubectl_args.extend(["--sort-by=.lastTimestamp"])
    
    # 筛选特定资源的事件
    if args.for_resource:
        kubectl_args.extend(["--field-selector", f"involvedObject.name={args.for_resource}"])
    
    # 只显示 Warning 事件
    if args.warnings_only:
        if args.for_resource:
            kubectl_args[-1] = f"involvedObject.name={args.for_resource},type=Warning"
        else:
            kubectl_args.extend(["--field-selector", "type=Warning"])
    
    # 输出格式
    if args.output:
        kubectl_args.extend(["-o", args.output])
    elif args.wide:
        kubectl_args.extend(["-o", "wide"])
    
    # 执行 kubectl
    result = run_kubectl(kubeconfig_path, kubectl_args, capture_output=True)
    
    if result.returncode != 0:
        print(f"错误: 获取事件列表失败", file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    
    # 输出结果
    if result.stdout:
        print(result.stdout, end='')


# ========== TCR 个人版镜像仓库命令 ==========

def get_tcr_domain(region):
    """获取 TCR 个人版镜像仓库域名"""
    return TCR_PERSONAL_DOMAINS.get(region, TCR_DEFAULT_DOMAIN)


def cmd_tcr_login(args):
    """获取 TCR 个人版登录命令"""
    domain = get_tcr_domain(args.region)
    
    # 获取凭证
    secret_id, secret_key = get_credentials(args)
    
    # 用户名是腾讯云账号 ID（从控制台获取），这里使用 SecretId 的前几位作为提示
    # 实际使用时用户需要用自己的 UIN
    print("=" * 60)
    print("TCR 个人版登录信息")
    print("=" * 60)
    print(f"\n镜像仓库域名: {domain}")
    print(f"地域: {args.region}")
    print("\n登录命令:")
    print(f"  docker login {domain} --username=<腾讯云账号ID>")
    print("\n说明:")
    print("  - 用户名: 腾讯云账号 ID（可在控制台右上角查看）")
    print("  - 密码: 首次使用需在 TCR 控制台设置镜像仓库密码")
    print("  - 控制台地址: https://console.cloud.tencent.com/tcr/repository")
    print("\n推送镜像示例:")
    print(f"  docker tag myapp:v1 {domain}/<命名空间>/<仓库名>:v1")
    print(f"  docker push {domain}/<命名空间>/<仓库名>:v1")
    print()


def cmd_tcr_list_namespaces(args):
    """查询 TCR 个人版命名空间列表"""
    secret_id, secret_key = get_credentials(args)
    client = create_tcr_client(secret_id, secret_key, args.region)
    
    params = {
        "Namespace": args.namespace or "",  # 支持模糊查询
        "Limit": args.limit or 100,
        "Offset": args.offset or 0
    }
    
    result = call_api(client, "DescribeNamespacePersonal", params)
    print_json(result)


def cmd_tcr_list_repos(args):
    """查询 TCR 个人版镜像仓库列表"""
    secret_id, secret_key = get_credentials(args)
    client = create_tcr_client(secret_id, secret_key, args.region)
    
    params = {
        "Limit": args.limit or 100,
        "Offset": args.offset or 0
    }
    
    if args.repo_name:
        params["RepoName"] = args.repo_name
    
    result = call_api(client, "DescribeRepositoryOwnerPersonal", params)
    print_json(result)


def cmd_tcr_list_images(args):
    """查询 TCR 个人版镜像 Tag 列表"""
    secret_id, secret_key = get_credentials(args)
    client = create_tcr_client(secret_id, secret_key, args.region)
    
    # 仓库名格式: namespace/repo
    params = {
        "RepoName": args.repo_name,
        "Limit": args.limit or 100,
        "Offset": args.offset or 0
    }
    
    if args.tag:
        params["Tag"] = args.tag
    
    result = call_api(client, "DescribeImagePersonal", params)
    print_json(result)


def cmd_tcr_create_namespace(args):
    """创建 TCR 个人版命名空间"""
    secret_id, secret_key = get_credentials(args)
    client = create_tcr_client(secret_id, secret_key, args.region)
    
    params = {
        "Namespace": args.namespace
    }
    
    result = call_api(client, "CreateNamespacePersonal", params)
    print_json(result)


def cmd_tcr_create_repo(args):
    """创建 TCR 个人版镜像仓库"""
    secret_id, secret_key = get_credentials(args)
    client = create_tcr_client(secret_id, secret_key, args.region)
    
    # 仓库名格式: namespace/repo
    params = {
        "RepoName": args.repo_name
    }
    
    if args.description:
        params["Description"] = args.description
    
    result = call_api(client, "CreateRepositoryPersonal", params)
    print_json(result)


def cmd_tcr_delete_image(args):
    """删除 TCR 个人版镜像 Tag"""
    secret_id, secret_key = get_credentials(args)
    client = create_tcr_client(secret_id, secret_key, args.region)
    
    # 仓库名格式: namespace/repo
    params = {
        "RepoName": args.repo_name,
        "Tag": args.tag
    }
    
    result = call_api(client, "DeleteImagePersonal", params)
    print_json(result)


# ========== TCR 企业版命令 ==========

def cmd_tcr_create_instance(args):
    """创建 TCR 企业版实例"""
    secret_id, secret_key = get_credentials(args)
    client = create_tcr_client(secret_id, secret_key, args.region)
    params = {
        "RegistryName": args.registry_name,
        "RegistryType": args.registry_type,
    }
    if args.charge_type is not None:
        params["RegistryChargeType"] = args.charge_type
    if args.deletion_protection:
        params["DeletionProtection"] = True
    result = call_api(client, "CreateInstance", params)
    print_json(result)


def cmd_tcr_delete_instance(args):
    """删除 TCR 企业版实例"""
    secret_id, secret_key = get_credentials(args)
    client = create_tcr_client(secret_id, secret_key, args.region)
    params = {"RegistryId": args.registry_id}
    if args.delete_bucket:
        params["DeleteBucket"] = True
    result = call_api(client, "DeleteInstance", params)
    print_json(result)


def cmd_tcr_instances(args):
    """查询 TCR 企业版实例列表"""
    secret_id, secret_key = get_credentials(args)
    client = create_tcr_client(secret_id, secret_key, args.region)
    params = {}
    if args.instance_name:
        params["Registryname"] = args.instance_name
    if args.limit is not None:
        params["Limit"] = args.limit
    if args.offset is not None:
        params["Offset"] = args.offset
    if args.all_instances:
        params["AllRegion"] = True
    result = call_api(client, "DescribeInstances", params)
    print_json(result)


def cmd_tcr_repos(args):
    """查询 TCR 企业版镜像仓库列表"""
    secret_id, secret_key = get_credentials(args)
    client = create_tcr_client(secret_id, secret_key, args.region)
    params = {"RegistryId": args.registry_id}
    if args.namespace_name:
        params["NamespaceName"] = args.namespace_name
    if args.repository_name:
        params["RepositoryName"] = args.repository_name
    if args.limit is not None:
        params["Limit"] = args.limit
    if args.offset is not None:
        params["Offset"] = args.offset
    result = call_api(client, "DescribeRepositories", params)
    print_json(result)


def cmd_tcr_create_repo_enterprise(args):
    """创建 TCR 企业版镜像仓库"""
    secret_id, secret_key = get_credentials(args)
    client = create_tcr_client(secret_id, secret_key, args.region)
    params = {
        "RegistryId": args.registry_id,
        "NamespaceName": args.namespace_name,
        "RepositoryName": args.repository_name,
    }
    if args.brief_description:
        params["BriefDescription"] = args.brief_description
    if args.description:
        params["Description"] = args.description
    result = call_api(client, "CreateRepository", params)
    print_json(result)


def cmd_tcr_delete_repo_enterprise(args):
    """删除 TCR 企业版镜像仓库"""
    secret_id, secret_key = get_credentials(args)
    client = create_tcr_client(secret_id, secret_key, args.region)
    params = {
        "RegistryId": args.registry_id,
        "NamespaceName": args.namespace_name,
        "RepositoryName": args.repository_name,
    }
    result = call_api(client, "DeleteRepository", params)
    print_json(result)


def cmd_tcr_images(args):
    """查询 TCR 企业版镜像版本列表"""
    secret_id, secret_key = get_credentials(args)
    client = create_tcr_client(secret_id, secret_key, args.region)
    params = {
        "RegistryId": args.registry_id,
        "NamespaceName": args.namespace_name,
        "RepositoryName": args.repository_name,
    }
    if args.image_version:
        params["ImageVersion"] = args.image_version
    if args.limit is not None:
        params["Limit"] = args.limit
    if args.offset is not None:
        params["Offset"] = args.offset
    result = call_api(client, "DescribeImages", params)
    print_json(result)


def cmd_tcr_namespaces(args):
    """查询 TCR 企业版命名空间列表"""
    secret_id, secret_key = get_credentials(args)
    client = create_tcr_client(secret_id, secret_key, args.region)
    params = {"RegistryId": args.registry_id}
    if args.namespace_name:
        params["NamespaceName"] = args.namespace_name
    if args.limit is not None:
        params["Limit"] = args.limit
    if args.offset is not None:
        params["Offset"] = args.offset
    result = call_api(client, "DescribeNamespaces", params)
    print_json(result)


def cmd_tcr_create_ns(args):
    """创建 TCR 企业版命名空间"""
    secret_id, secret_key = get_credentials(args)
    client = create_tcr_client(secret_id, secret_key, args.region)
    params = {
        "RegistryId": args.registry_id,
        "NamespaceName": args.namespace_name,
        "IsPublic": args.is_public,
    }
    result = call_api(client, "CreateNamespace", params)
    print_json(result)


def cmd_tcr_delete_ns(args):
    """删除 TCR 企业版命名空间"""
    secret_id, secret_key = get_credentials(args)
    client = create_tcr_client(secret_id, secret_key, args.region)
    params = {
        "RegistryId": args.registry_id,
        "NamespaceName": args.namespace_name,
    }
    result = call_api(client, "DeleteNamespace", params)
    print_json(result)


# ========== 更多 K8s 集群内操作命令 ==========

def cmd_kubectl_describe(args):
    """详细描述 K8s 资源（kubectl describe）"""
    check_binary("kubectl")
    is_extranet = getattr(args, 'is_extranet', False)
    kubeconfig_path = get_kubeconfig_path(args, args.cluster_id, is_extranet)
    
    kubectl_args = ["describe", args.resource]
    if args.name:
        kubectl_args.append(args.name)
    if args.namespace:
        kubectl_args.extend(["-n", args.namespace])
    if args.selector:
        kubectl_args.extend(["-l", args.selector])
    
    result = run_kubectl(kubeconfig_path, kubectl_args, capture_output=True)
    
    if result.returncode != 0:
        print(f"错误: kubectl describe 执行失败", file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    
    if result.stdout:
        print(result.stdout, end='')


def cmd_kubectl_create(args):
    """快速创建 K8s 资源（kubectl create）"""
    check_binary("kubectl")
    is_extranet = getattr(args, 'is_extranet', False)
    kubeconfig_path = get_kubeconfig_path(args, args.cluster_id, is_extranet)
    
    kubectl_args = ["create", args.resource, args.name]
    if args.namespace:
        kubectl_args.extend(["-n", args.namespace])
    if args.image:
        kubectl_args.extend(["--image", args.image])
    if args.replicas:
        kubectl_args.extend(["--replicas", str(args.replicas)])
    if args.port:
        kubectl_args.extend(["--port", str(args.port)])
    if args.dry_run:
        kubectl_args.extend(["--dry-run", args.dry_run])
    if args.output:
        kubectl_args.extend(["-o", args.output])
    
    result = run_kubectl(kubeconfig_path, kubectl_args, capture_output=True)
    
    if result.returncode != 0:
        print(f"错误: kubectl create 执行失败", file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    
    if result.stdout:
        print(result.stdout, end='')


def cmd_kubectl_exec(args):
    """在容器中执行命令（kubectl exec）"""
    check_binary("kubectl")
    is_extranet = getattr(args, 'is_extranet', False)
    kubeconfig_path = get_kubeconfig_path(args, args.cluster_id, is_extranet)
    
    kubectl_args = ["exec", args.pod]
    if args.namespace:
        kubectl_args.extend(["-n", args.namespace])
    if args.container:
        kubectl_args.extend(["-c", args.container])
    
    # 添加 kubeconfig 参数（必须在 -- 之前）
    kubectl_args = ["--kubeconfig=" + str(kubeconfig_path)] + kubectl_args
    
    # 添加要执行的命令
    kubectl_args.append("--")
    kubectl_args.extend(args.exec_command)
    
    cmd = ["kubectl"] + kubectl_args
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"错误: kubectl exec 执行失败", file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    
    if result.stdout:
        print(result.stdout, end='')


def cmd_kubectl_top(args):
    """查看资源使用情况（kubectl top）"""
    check_binary("kubectl")
    is_extranet = getattr(args, 'is_extranet', False)
    kubeconfig_path = get_kubeconfig_path(args, args.cluster_id, is_extranet)
    
    kubectl_args = ["top", args.resource_type]
    if args.name:
        kubectl_args.append(args.name)
    if args.all_namespaces:
        kubectl_args.append("-A")
    elif args.namespace:
        kubectl_args.extend(["-n", args.namespace])
    if args.containers and args.resource_type == "pods":
        kubectl_args.append("--containers")
    if args.sort_by:
        kubectl_args.extend(["--sort-by", args.sort_by])
    if args.selector:
        kubectl_args.extend(["-l", args.selector])
    
    result = run_kubectl(kubeconfig_path, kubectl_args, capture_output=True)
    
    if result.returncode != 0:
        print(f"错误: kubectl top 执行失败", file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    
    if result.stdout:
        print(result.stdout, end='')


# ========== Helm 操作命令 ==========

def cmd_helm_install(args):
    """安装 Helm Chart"""
    check_binary("helm")
    is_extranet = getattr(args, 'is_extranet', False)
    kubeconfig_path = get_kubeconfig_path(args, args.cluster_id, is_extranet)
    
    cmd = ["helm", "install", args.release, args.chart]
    cmd.extend(["-n", args.namespace or "default"])
    cmd.extend(["--kubeconfig", str(kubeconfig_path)])
    
    if args.create_namespace:
        cmd.append("--create-namespace")
    if args.values:
        for v in args.values:
            cmd.extend(["-f", v])
    if args.set:
        for s in args.set:
            cmd.extend(["--set", s])
    if args.version:
        cmd.extend(["--version", args.version])
    if args.repo:
        cmd.extend(["--repo", args.repo])
    if args.wait:
        cmd.append("--wait")
    if args.timeout:
        cmd.extend(["--timeout", args.timeout])
    if args.dry_run:
        cmd.append("--dry-run")
    if args.atomic:
        cmd.append("--atomic")
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"错误: helm install 执行失败", file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    
    if result.stdout:
        print(result.stdout, end='')


def cmd_helm_upgrade(args):
    """升级 Helm Release"""
    check_binary("helm")
    is_extranet = getattr(args, 'is_extranet', False)
    kubeconfig_path = get_kubeconfig_path(args, args.cluster_id, is_extranet)
    
    cmd = ["helm", "upgrade", args.release, args.chart]
    cmd.extend(["-n", args.namespace or "default"])
    cmd.extend(["--kubeconfig", str(kubeconfig_path)])
    
    if args.install:
        cmd.append("--install")
    if args.values:
        for v in args.values:
            cmd.extend(["-f", v])
    if args.set:
        for s in args.set:
            cmd.extend(["--set", s])
    if args.version:
        cmd.extend(["--version", args.version])
    if args.repo:
        cmd.extend(["--repo", args.repo])
    if args.wait:
        cmd.append("--wait")
    if args.timeout:
        cmd.extend(["--timeout", args.timeout])
    if args.dry_run:
        cmd.append("--dry-run")
    if args.atomic:
        cmd.append("--atomic")
    if args.reuse_values:
        cmd.append("--reuse-values")
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"错误: helm upgrade 执行失败", file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    
    if result.stdout:
        print(result.stdout, end='')


def cmd_helm_uninstall(args):
    """卸载 Helm Release"""
    check_binary("helm")
    is_extranet = getattr(args, 'is_extranet', False)
    kubeconfig_path = get_kubeconfig_path(args, args.cluster_id, is_extranet)
    
    cmd = ["helm", "uninstall", args.release]
    cmd.extend(["-n", args.namespace or "default"])
    cmd.extend(["--kubeconfig", str(kubeconfig_path)])
    
    if args.keep_history:
        cmd.append("--keep-history")
    if args.wait:
        cmd.append("--wait")
    if args.timeout:
        cmd.extend(["--timeout", args.timeout])
    if args.dry_run:
        cmd.append("--dry-run")
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"错误: helm uninstall 执行失败", file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    
    if result.stdout:
        print(result.stdout, end='')


def cmd_helm_list(args):
    """列出 Helm Release"""
    check_binary("helm")
    is_extranet = getattr(args, 'is_extranet', False)
    kubeconfig_path = get_kubeconfig_path(args, args.cluster_id, is_extranet)
    
    cmd = ["helm", "list"]
    cmd.extend(["--kubeconfig", str(kubeconfig_path)])
    
    if args.all_namespaces:
        cmd.append("-A")
    else:
        cmd.extend(["-n", args.namespace or "default"])
    if args.all:
        cmd.append("--all")
    if args.output:
        cmd.extend(["-o", args.output])
    if args.filter:
        cmd.extend(["--filter", args.filter])
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"错误: helm list 执行失败", file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    
    if result.stdout:
        print(result.stdout, end='')


def cmd_helm_status(args):
    """查看 Helm Release 状态"""
    check_binary("helm")
    is_extranet = getattr(args, 'is_extranet', False)
    kubeconfig_path = get_kubeconfig_path(args, args.cluster_id, is_extranet)
    
    cmd = ["helm", "status", args.release]
    cmd.extend(["-n", args.namespace or "default"])
    cmd.extend(["--kubeconfig", str(kubeconfig_path)])
    
    if args.output:
        cmd.extend(["-o", args.output])
    if args.show_resources:
        cmd.append("--show-resources")
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"错误: helm status 执行失败", file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    
    if result.stdout:
        print(result.stdout, end='')


# ========== 子命令实现 ==========

def cmd_clusters(args):
    """查询集群列表"""
    secret_id, secret_key = get_credentials(args)
    client = create_common_client(secret_id, secret_key, args.region)
    params = {}
    if args.cluster_ids:
        params["ClusterIds"] = args.cluster_ids
    if args.cluster_type:
        params["ClusterType"] = args.cluster_type
    if args.limit is not None:
        params["Limit"] = args.limit
    if args.offset is not None:
        params["Offset"] = args.offset
    result = call_api(client, "DescribeClusters", params)
    print_json(result)


def cmd_cluster_status(args):
    """查询集群状态"""
    secret_id, secret_key = get_credentials(args)
    client = create_common_client(secret_id, secret_key, args.region)
    params = {}
    if args.cluster_ids:
        params["ClusterIds"] = args.cluster_ids
    result = call_api(client, "DescribeClusterStatus", params)
    print_json(result)


def cmd_cluster_level(args):
    """查询集群规格"""
    secret_id, secret_key = get_credentials(args)
    client = create_common_client(secret_id, secret_key, args.region)
    params = {}
    if args.cluster_id:
        params["ClusterID"] = args.cluster_id
    result = call_api(client, "DescribeClusterLevelAttribute", params)
    print_json(result)


def cmd_endpoints(args):
    """查询集群访问地址"""
    secret_id, secret_key = get_credentials(args)
    client = create_common_client(secret_id, secret_key, args.region)
    params = {"ClusterId": args.cluster_id}
    result = call_api(client, "DescribeClusterEndpoints", params)
    print_json(result)


def cmd_endpoint_status(args):
    """查询集群端点状态"""
    secret_id, secret_key = get_credentials(args)
    client = create_common_client(secret_id, secret_key, args.region)
    params = {"ClusterId": args.cluster_id}
    if args.is_extranet:
        params["IsExtranet"] = True
    result = call_api(client, "DescribeClusterEndpointStatus", params)
    print_json(result)


def cmd_kubeconfig(args):
    """获取集群 kubeconfig"""
    secret_id, secret_key = get_credentials(args)
    client = create_common_client(secret_id, secret_key, args.region)
    params = {"ClusterId": args.cluster_id}
    if args.is_extranet:
        params["IsExtranet"] = True
    result = call_api(client, "DescribeClusterKubeconfig", params)
    print_json(result)


def cmd_create_endpoint(args):
    """创建集群访问端点（开启内网/外网访问）"""
    secret_id, secret_key = get_credentials(args)
    client = create_common_client(secret_id, secret_key, args.region)
    params = {"ClusterId": args.cluster_id}
    if args.is_extranet:
        params["IsExtranet"] = True
        if args.security_group:
            params["SecurityGroup"] = args.security_group
    else:
        if args.subnet_id:
            params["SubnetId"] = args.subnet_id
    if args.domain:
        params["Domain"] = args.domain
    if args.existed_lb_id:
        params["ExistedLoadBalancerId"] = args.existed_lb_id
    if args.extensive_parameters:
        params["ExtensiveParameters"] = args.extensive_parameters
    result = call_api(client, "CreateClusterEndpoint", params)
    print_json(result)


def cmd_delete_endpoint(args):
    """删除集群访问端点（关闭内网/外网访问）"""
    secret_id, secret_key = get_credentials(args)
    client = create_common_client(secret_id, secret_key, args.region)
    params = {"ClusterId": args.cluster_id}
    if args.is_extranet:
        params["IsExtranet"] = True
    result = call_api(client, "DeleteClusterEndpoint", params)
    print_json(result)


def cmd_node_pools(args):
    """查询节点池"""
    secret_id, secret_key = get_credentials(args)
    client = create_common_client(secret_id, secret_key, args.region, version="2022-05-01")
    params = {"ClusterId": args.cluster_id}
    if args.limit is not None:
        params["Limit"] = args.limit
    if args.offset is not None:
        params["Offset"] = args.offset
    result = call_api(client, "DescribeNodePools", params)
    print_json(result)



# ========== 主入口 ==========

def main():
    # 公共参数（通过 parents 共享给所有子命令）
    common_parser = argparse.ArgumentParser(add_help=False)
    common_parser.add_argument("--region", default="ap-guangzhou", help="地域（默认 ap-guangzhou）")
    common_parser.add_argument("--secret-id", dest="secret_id", help="腾讯云 SecretId（优先于环境变量）")
    common_parser.add_argument("--secret-key", dest="secret_key", help="腾讯云 SecretKey（优先于环境变量）")

    parser = argparse.ArgumentParser(
        description="腾讯云 TKE CLI - 轻量级集群管理工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python tke_cli.py clusters --region ap-guangzhou
  python tke_cli.py cluster-status --cluster-ids cls-xxx cls-yyy
  python tke_cli.py endpoints --cluster-id cls-xxx --region ap-beijing
  python tke_cli.py kubeconfig --cluster-id cls-xxx
  python tke_cli.py node-pools --cluster-id cls-xxx
"""
    )

    subparsers = parser.add_subparsers(dest="command", help="可用命令")

    # clusters
    p = subparsers.add_parser("clusters", parents=[common_parser], help="查询集群列表")
    p.add_argument("--cluster-ids", nargs="*", dest="cluster_ids", help="集群ID列表")
    p.add_argument("--cluster-type", dest="cluster_type", choices=["MANAGED_CLUSTER", "INDEPENDENT_CLUSTER"], help="集群类型")
    p.add_argument("--limit", type=int, help="最大返回数量（默认20，最大100）")
    p.add_argument("--offset", type=int, help="偏移量")
    p.set_defaults(func=cmd_clusters)

    # cluster-status
    p = subparsers.add_parser("cluster-status", parents=[common_parser], help="查询集群状态")
    p.add_argument("--cluster-ids", nargs="*", dest="cluster_ids", help="集群ID列表")
    p.set_defaults(func=cmd_cluster_status)

    # cluster-level
    p = subparsers.add_parser("cluster-level", parents=[common_parser], help="查询集群规格")
    p.add_argument("--cluster-id", dest="cluster_id", help="集群ID（查询特定集群可变配规格）")
    p.set_defaults(func=cmd_cluster_level)

    # endpoints
    p = subparsers.add_parser("endpoints", parents=[common_parser], help="查询集群访问地址")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.set_defaults(func=cmd_endpoints)

    # endpoint-status
    p = subparsers.add_parser("endpoint-status", parents=[common_parser], help="查询集群端点状态")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否查询外网端点")
    p.set_defaults(func=cmd_endpoint_status)

    # kubeconfig
    p = subparsers.add_parser("kubeconfig", parents=[common_parser], help="获取集群 kubeconfig")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否获取外网 kubeconfig")
    p.set_defaults(func=cmd_kubeconfig)

    # node-pools
    p = subparsers.add_parser("node-pools", parents=[common_parser], help="查询节点池")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--limit", type=int, help="最大返回数量")
    p.add_argument("--offset", type=int, help="偏移量")
    p.set_defaults(func=cmd_node_pools)

    # create-endpoint
    p = subparsers.add_parser("create-endpoint", parents=[common_parser], help="开启集群访问端点（内网/外网）")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否开启外网访问（默认开启内网）")
    p.add_argument("--subnet-id", dest="subnet_id", help="子网ID（开启内网时需要，必须为集群所在VPC内的子网）")
    p.add_argument("--security-group", dest="security_group", help="安全组ID（开启外网且不使用已有CLB时必传）")
    p.add_argument("--existed-lb-id", dest="existed_lb_id", help="使用已有CLB的ID")
    p.add_argument("--domain", help="设置域名")
    p.add_argument("--extensive-parameters", dest="extensive_parameters", help='创建LB参数（JSON字符串，仅外网需要），如：\'{"InternetAccessible":{"InternetChargeType":"TRAFFIC_POSTPAID_BY_HOUR","InternetMaxBandwidthOut":200}}\'')
    p.set_defaults(func=cmd_create_endpoint)

    # delete-endpoint
    p = subparsers.add_parser("delete-endpoint", parents=[common_parser], help="关闭集群访问端点（内网/外网）")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否关闭外网访问（默认关闭内网）")
    p.set_defaults(func=cmd_delete_endpoint)

    # kubeconfig-cache
    p = subparsers.add_parser("kubeconfig-cache", parents=[common_parser], help="管理 kubeconfig 缓存")
    p.add_argument("--list", action="store_true", help="列出所有缓存的 kubeconfig")
    p.add_argument("--clear", action="store_true", help="清除所有缓存")
    p.add_argument("--refresh", action="store_true", help="刷新指定集群的 kubeconfig（需要 --cluster-id）")
    p.add_argument("--cluster-id", dest="cluster_id", help="集群ID（用于 --refresh）")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否使用外网访问（用于 --refresh）")
    p.set_defaults(func=cmd_kubeconfig_cache)

    # ========== K8s 集群内操作命令 ==========
    
    # kubectl-get
    p = subparsers.add_parser("kubectl-get", parents=[common_parser], help="获取 K8s 资源（kubectl get）")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否使用外网访问")
    p.add_argument("resource", help="资源类型（如 pods, deployments, services, nodes 等）")
    p.add_argument("--name", help="资源名称（可选，不指定则列出所有）")
    p.add_argument("-n", "--namespace", help="命名空间（默认 default）")
    p.add_argument("-A", "--all-namespaces", dest="all_namespaces", action="store_true", help="所有命名空间")
    p.add_argument("-o", "--output", choices=["json", "yaml", "wide", "name", "jsonpath"], help="输出格式")
    p.add_argument("-l", "--selector", help="标签选择器（如 app=nginx）")
    p.add_argument("--wide", action="store_true", help="显示更多信息（等同于 -o wide）")
    p.set_defaults(func=cmd_kubectl_get)

    # kubectl-apply
    p = subparsers.add_parser("kubectl-apply", parents=[common_parser], help="应用 K8s 资源配置（kubectl apply）")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否使用外网访问")
    p.add_argument("--yaml", help="YAML 内容（直接传入字符串）")
    p.add_argument("-f", "--file", help="YAML 文件路径")
    p.add_argument("-n", "--namespace", help="命名空间")
    p.add_argument("--dry-run", dest="dry_run", action="store_true", help="仅验证，不实际创建资源")
    p.set_defaults(func=cmd_kubectl_apply)

    # kubectl-delete
    p = subparsers.add_parser("kubectl-delete", parents=[common_parser], help="删除 K8s 资源（kubectl delete）")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否使用外网访问")
    p.add_argument("resource", nargs="?", help="资源类型（如 pod, deployment, service 等）")
    p.add_argument("--name", help="资源名称")
    p.add_argument("-f", "--file", help="从 YAML 文件删除资源")
    p.add_argument("-n", "--namespace", help="命名空间")
    p.add_argument("-A", "--all-namespaces", dest="all_namespaces", action="store_true", help="所有命名空间")
    p.add_argument("-l", "--selector", help="标签选择器（如 app=nginx）")
    p.add_argument("--all", action="store_true", help="删除该类型的所有资源")
    p.add_argument("--force", action="store_true", help="强制删除（grace-period=0）")
    p.add_argument("--wait", action="store_true", help="等待删除完成")
    p.set_defaults(func=cmd_kubectl_delete)

    # pods-list
    p = subparsers.add_parser("pods-list", parents=[common_parser], help="列出 Pod（便捷命令）")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否使用外网访问")
    p.add_argument("-n", "--namespace", help="命名空间（默认 default）")
    p.add_argument("-A", "--all-namespaces", dest="all_namespaces", action="store_true", help="所有命名空间")
    p.add_argument("-l", "--selector", help="标签选择器（如 app=nginx）")
    p.add_argument("-o", "--output", choices=["json", "yaml", "wide", "name"], help="输出格式")
    p.add_argument("--wide", action="store_true", help="显示更多信息")
    p.add_argument("--show-labels", dest="show_labels", action="store_true", help="显示标签")
    p.set_defaults(func=cmd_pods_list)

    # pods-logs
    p = subparsers.add_parser("pods-logs", parents=[common_parser], help="查看 Pod 日志（便捷命令）")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否使用外网访问")
    p.add_argument("pod", help="Pod 名称")
    p.add_argument("-n", "--namespace", help="命名空间（默认 default）")
    p.add_argument("-c", "--container", help="容器名称（多容器 Pod 时需要指定）")
    p.add_argument("--all-containers", dest="all_containers", action="store_true", help="显示所有容器的日志")
    p.add_argument("-p", "--previous", action="store_true", help="显示前一个容器的日志（重启后）")
    p.add_argument("--timestamps", action="store_true", help="显示时间戳")
    p.add_argument("--tail", type=int, help="显示最后 N 行日志")
    p.add_argument("--since", help="显示指定时间内的日志（如 1h, 10m, 30s）")
    p.add_argument("-f", "--follow", action="store_true", help="实时跟踪日志")
    p.set_defaults(func=cmd_pods_logs)

    # events
    p = subparsers.add_parser("events", parents=[common_parser], help="查看 K8s 事件（排障必备）")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否使用外网访问")
    p.add_argument("-n", "--namespace", help="命名空间（默认 default）")
    p.add_argument("-A", "--all-namespaces", dest="all_namespaces", action="store_true", help="所有命名空间")
    p.add_argument("--for", dest="for_resource", help="筛选特定资源的事件（如 pod/my-pod）")
    p.add_argument("--warnings-only", dest="warnings_only", action="store_true", help="只显示 Warning 事件")
    p.add_argument("-o", "--output", choices=["json", "yaml", "wide"], help="输出格式")
    p.add_argument("--wide", action="store_true", help="显示更多信息")
    p.set_defaults(func=cmd_events)

    # ========== TCR 个人版镜像仓库命令 ==========
    
    # tcr-login
    p = subparsers.add_parser("tcr-login", parents=[common_parser], help="获取 TCR 个人版登录信息")
    p.set_defaults(func=cmd_tcr_login)

    # tcr-list-namespaces
    p = subparsers.add_parser("tcr-list-namespaces", parents=[common_parser], help="查询 TCR 个人版命名空间列表")
    p.add_argument("--namespace", help="命名空间名称（支持模糊查询）")
    p.add_argument("--limit", type=int, default=100, help="返回数量（默认 100）")
    p.add_argument("--offset", type=int, default=0, help="偏移量")
    p.set_defaults(func=cmd_tcr_list_namespaces)

    # tcr-list-repos
    p = subparsers.add_parser("tcr-list-repos", parents=[common_parser], help="查询 TCR 个人版镜像仓库列表")
    p.add_argument("--repo-name", dest="repo_name", help="仓库名称（如 namespace/repo）")
    p.add_argument("--limit", type=int, default=100, help="返回数量（默认 100）")
    p.add_argument("--offset", type=int, default=0, help="偏移量")
    p.set_defaults(func=cmd_tcr_list_repos)

    # tcr-list-images
    p = subparsers.add_parser("tcr-list-images", parents=[common_parser], help="查询 TCR 个人版镜像 Tag 列表")
    p.add_argument("--repo-name", dest="repo_name", required=True, help="仓库名称（格式: namespace/repo）")
    p.add_argument("--tag", help="Tag 名称（支持模糊查询）")
    p.add_argument("--limit", type=int, default=100, help="返回数量（默认 100）")
    p.add_argument("--offset", type=int, default=0, help="偏移量")
    p.set_defaults(func=cmd_tcr_list_images)

    # tcr-create-namespace
    p = subparsers.add_parser("tcr-create-namespace", parents=[common_parser], help="创建 TCR 个人版命名空间")
    p.add_argument("--namespace", required=True, help="命名空间名称")
    p.set_defaults(func=cmd_tcr_create_namespace)

    # tcr-create-repo
    p = subparsers.add_parser("tcr-create-repo", parents=[common_parser], help="创建 TCR 个人版镜像仓库")
    p.add_argument("--repo-name", dest="repo_name", required=True, help="仓库名称（格式: namespace/repo）")
    p.add_argument("--description", help="仓库描述")
    p.set_defaults(func=cmd_tcr_create_repo)

    # tcr-delete-image
    p = subparsers.add_parser("tcr-delete-image", parents=[common_parser], help="删除 TCR 个人版镜像 Tag")
    p.add_argument("--repo-name", dest="repo_name", required=True, help="仓库名称（格式: namespace/repo）")
    p.add_argument("--tag", required=True, help="Tag 名称")
    p.set_defaults(func=cmd_tcr_delete_image)

    # ========== TCR 企业版命令 ==========

    # tcr-create-instance
    p = subparsers.add_parser("tcr-create-instance", parents=[common_parser], help="创建 TCR 企业版实例")
    p.add_argument("--registry-name", dest="registry_name", required=True, help="实例名称（如 my-tcr）")
    p.add_argument("--registry-type", dest="registry_type", required=True, choices=["basic", "standard", "premium"], help="实例类型：basic(基础版), standard(标准版), premium(高级版)")
    p.add_argument("--charge-type", dest="charge_type", type=int, choices=[0, 1], help="计费类型：0=按量计费（默认），1=预付费")
    p.add_argument("--deletion-protection", dest="deletion_protection", action="store_true", help="开启删除保护")
    p.set_defaults(func=cmd_tcr_create_instance)

    # tcr-delete-instance
    p = subparsers.add_parser("tcr-delete-instance", parents=[common_parser], help="删除 TCR 企业版实例")
    p.add_argument("--registry-id", dest="registry_id", required=True, help="TCR 实例 ID")
    p.add_argument("--delete-bucket", dest="delete_bucket", action="store_true", help="同时删除关联的 COS 存储桶")
    p.set_defaults(func=cmd_tcr_delete_instance)

    # tcr-instances
    p = subparsers.add_parser("tcr-instances", parents=[common_parser], help="查询 TCR 企业版实例列表")
    p.add_argument("--instance-name", dest="instance_name", help="按实例名称筛选")
    p.add_argument("--limit", type=int, help="最大返回数量")
    p.add_argument("--offset", type=int, help="偏移量")
    p.add_argument("--all-instances", dest="all_instances", action="store_true", help="查看所有地域的实例")
    p.set_defaults(func=cmd_tcr_instances)

    # tcr-repos (企业版)
    p = subparsers.add_parser("tcr-repos", parents=[common_parser], help="查询 TCR 企业版镜像仓库列表")
    p.add_argument("--registry-id", dest="registry_id", required=True, help="TCR 实例 ID")
    p.add_argument("--namespace-name", dest="namespace_name", help="命名空间名称")
    p.add_argument("--repository-name", dest="repository_name", help="仓库名称（模糊匹配）")
    p.add_argument("--limit", type=int, help="最大返回数量")
    p.add_argument("--offset", type=int, help="偏移量")
    p.set_defaults(func=cmd_tcr_repos)

    # tcr-create-repo-enterprise
    p = subparsers.add_parser("tcr-create-repo-enterprise", parents=[common_parser], help="创建 TCR 企业版镜像仓库")
    p.add_argument("--registry-id", dest="registry_id", required=True, help="TCR 实例 ID")
    p.add_argument("--namespace-name", dest="namespace_name", required=True, help="命名空间名称")
    p.add_argument("--repository-name", dest="repository_name", required=True, help="仓库名称")
    p.add_argument("--brief-description", dest="brief_description", help="简短描述")
    p.add_argument("--description", help="详细描述")
    p.set_defaults(func=cmd_tcr_create_repo_enterprise)

    # tcr-delete-repo-enterprise
    p = subparsers.add_parser("tcr-delete-repo-enterprise", parents=[common_parser], help="删除 TCR 企业版镜像仓库")
    p.add_argument("--registry-id", dest="registry_id", required=True, help="TCR 实例 ID")
    p.add_argument("--namespace-name", dest="namespace_name", required=True, help="命名空间名称")
    p.add_argument("--repository-name", dest="repository_name", required=True, help="仓库名称")
    p.set_defaults(func=cmd_tcr_delete_repo_enterprise)

    # tcr-images (企业版)
    p = subparsers.add_parser("tcr-images", parents=[common_parser], help="查询 TCR 企业版镜像版本列表")
    p.add_argument("--registry-id", dest="registry_id", required=True, help="TCR 实例 ID")
    p.add_argument("--namespace-name", dest="namespace_name", required=True, help="命名空间名称")
    p.add_argument("--repository-name", dest="repository_name", required=True, help="仓库名称")
    p.add_argument("--image-version", dest="image_version", help="镜像版本/Tag（模糊匹配）")
    p.add_argument("--limit", type=int, help="最大返回数量")
    p.add_argument("--offset", type=int, help="偏移量")
    p.set_defaults(func=cmd_tcr_images)

    # tcr-namespaces (企业版)
    p = subparsers.add_parser("tcr-namespaces", parents=[common_parser], help="查询 TCR 企业版命名空间列表")
    p.add_argument("--registry-id", dest="registry_id", required=True, help="TCR 实例 ID")
    p.add_argument("--namespace-name", dest="namespace_name", help="命名空间名称（模糊匹配）")
    p.add_argument("--limit", type=int, help="最大返回数量")
    p.add_argument("--offset", type=int, help="偏移量")
    p.set_defaults(func=cmd_tcr_namespaces)

    # tcr-create-ns (企业版)
    p = subparsers.add_parser("tcr-create-ns", parents=[common_parser], help="创建 TCR 企业版命名空间")
    p.add_argument("--registry-id", dest="registry_id", required=True, help="TCR 实例 ID")
    p.add_argument("--namespace-name", dest="namespace_name", required=True, help="命名空间名称")
    p.add_argument("--is-public", dest="is_public", action="store_true", default=False, help="是否为公开命名空间（默认私有）")
    p.set_defaults(func=cmd_tcr_create_ns)

    # tcr-delete-ns (企业版)
    p = subparsers.add_parser("tcr-delete-ns", parents=[common_parser], help="删除 TCR 企业版命名空间")
    p.add_argument("--registry-id", dest="registry_id", required=True, help="TCR 实例 ID")
    p.add_argument("--namespace-name", dest="namespace_name", required=True, help="命名空间名称")
    p.set_defaults(func=cmd_tcr_delete_ns)

    # ========== 更多 K8s 操作命令 ==========

    # kubectl-describe
    p = subparsers.add_parser("kubectl-describe", parents=[common_parser], help="详细描述 K8s 资源（kubectl describe）")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否使用外网访问")
    p.add_argument("resource", help="资源类型（如 pod, deployment, service 等）")
    p.add_argument("--name", help="资源名称")
    p.add_argument("-n", "--namespace", help="命名空间")
    p.add_argument("-l", "--selector", help="标签选择器")
    p.set_defaults(func=cmd_kubectl_describe)

    # kubectl-create
    p = subparsers.add_parser("kubectl-create", parents=[common_parser], help="快速创建 K8s 资源（kubectl create）")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否使用外网访问")
    p.add_argument("resource", help="资源类型（如 deployment, service, configmap 等）")
    p.add_argument("name", help="资源名称")
    p.add_argument("-n", "--namespace", help="命名空间")
    p.add_argument("--image", help="容器镜像（创建 deployment 时使用）")
    p.add_argument("--replicas", type=int, help="副本数")
    p.add_argument("--port", type=int, help="端口")
    p.add_argument("--dry-run", dest="dry_run", choices=["client", "server"], help="试运行模式")
    p.add_argument("-o", "--output", help="输出格式")
    p.set_defaults(func=cmd_kubectl_create)

    # kubectl-exec
    p = subparsers.add_parser("kubectl-exec", parents=[common_parser], help="在容器中执行命令（kubectl exec）")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否使用外网访问")
    p.add_argument("pod", help="Pod 名称")
    p.add_argument("-n", "--namespace", help="命名空间")
    p.add_argument("-c", "--container", help="容器名称")
    p.add_argument("exec_command", nargs="+", help="要执行的命令（放在 -- 之后）")
    p.set_defaults(func=cmd_kubectl_exec)

    # kubectl-top
    p = subparsers.add_parser("kubectl-top", parents=[common_parser], help="查看资源使用情况（kubectl top）")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否使用外网访问")
    p.add_argument("resource_type", choices=["pods", "nodes"], help="资源类型（pods 或 nodes）")
    p.add_argument("--name", help="资源名称（可选）")
    p.add_argument("-n", "--namespace", help="命名空间")
    p.add_argument("-A", "--all-namespaces", dest="all_namespaces", action="store_true", help="所有命名空间")
    p.add_argument("--containers", action="store_true", help="显示容器级别的资源用量（仅 pods）")
    p.add_argument("--sort-by", dest="sort_by", choices=["cpu", "memory"], help="排序方式")
    p.add_argument("-l", "--selector", help="标签选择器")
    p.set_defaults(func=cmd_kubectl_top)

    # ========== Helm 操作命令 ==========

    # helm-install
    p = subparsers.add_parser("helm-install", parents=[common_parser], help="安装 Helm Chart")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否使用外网访问")
    p.add_argument("release", help="Release 名称")
    p.add_argument("chart", help="Chart 名称或路径（如 bitnami/nginx 或 ./mychart）")
    p.add_argument("-n", "--namespace", help="命名空间（默认 default）")
    p.add_argument("-f", "--values", nargs="*", help="values 文件路径（可多个）")
    p.add_argument("--set", nargs="*", help="覆盖 values（如 image.tag=v1.0）")
    p.add_argument("--version", help="Chart 版本")
    p.add_argument("--repo", help="Chart 仓库 URL")
    p.add_argument("--create-namespace", dest="create_namespace", action="store_true", help="自动创建命名空间")
    p.add_argument("--wait", action="store_true", help="等待所有资源就绪")
    p.add_argument("--timeout", help="超时时间（如 5m0s）")
    p.add_argument("--dry-run", dest="dry_run", action="store_true", help="试运行")
    p.add_argument("--atomic", action="store_true", help="失败时自动回滚")
    p.set_defaults(func=cmd_helm_install)

    # helm-upgrade
    p = subparsers.add_parser("helm-upgrade", parents=[common_parser], help="升级 Helm Release")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否使用外网访问")
    p.add_argument("release", help="Release 名称")
    p.add_argument("chart", help="Chart 名称或路径")
    p.add_argument("-n", "--namespace", help="命名空间")
    p.add_argument("-f", "--values", nargs="*", help="values 文件路径")
    p.add_argument("--set", nargs="*", help="覆盖 values")
    p.add_argument("--version", help="Chart 版本")
    p.add_argument("--repo", help="Chart 仓库 URL")
    p.add_argument("--install", action="store_true", help="如果 Release 不存在则安装")
    p.add_argument("--wait", action="store_true", help="等待所有资源就绪")
    p.add_argument("--timeout", help="超时时间")
    p.add_argument("--dry-run", dest="dry_run", action="store_true", help="试运行")
    p.add_argument("--atomic", action="store_true", help="失败时自动回滚")
    p.add_argument("--reuse-values", dest="reuse_values", action="store_true", help="复用上次的 values")
    p.set_defaults(func=cmd_helm_upgrade)

    # helm-uninstall
    p = subparsers.add_parser("helm-uninstall", parents=[common_parser], help="卸载 Helm Release")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否使用外网访问")
    p.add_argument("release", help="Release 名称")
    p.add_argument("-n", "--namespace", help="命名空间")
    p.add_argument("--keep-history", dest="keep_history", action="store_true", help="保留发布历史")
    p.add_argument("--wait", action="store_true", help="等待删除完成")
    p.add_argument("--timeout", help="超时时间")
    p.add_argument("--dry-run", dest="dry_run", action="store_true", help="试运行")
    p.set_defaults(func=cmd_helm_uninstall)

    # helm-list
    p = subparsers.add_parser("helm-list", parents=[common_parser], help="列出 Helm Release")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否使用外网访问")
    p.add_argument("-n", "--namespace", help="命名空间")
    p.add_argument("-A", "--all-namespaces", dest="all_namespaces", action="store_true", help="查看所有命名空间")
    p.add_argument("--all", action="store_true", help="显示所有状态的 Release")
    p.add_argument("-o", "--output", choices=["table", "json", "yaml"], help="输出格式")
    p.add_argument("--filter", help="按名称过滤（支持正则）")
    p.set_defaults(func=cmd_helm_list)

    # helm-status
    p = subparsers.add_parser("helm-status", parents=[common_parser], help="查看 Helm Release 状态")
    p.add_argument("--cluster-id", dest="cluster_id", required=True, help="集群ID")
    p.add_argument("--is-extranet", dest="is_extranet", action="store_true", help="是否使用外网访问")
    p.add_argument("release", help="Release 名称")
    p.add_argument("-n", "--namespace", help="命名空间")
    p.add_argument("-o", "--output", choices=["table", "json", "yaml"], help="输出格式")
    p.add_argument("--show-resources", dest="show_resources", action="store_true", help="显示关联的 K8s 资源")
    p.set_defaults(func=cmd_helm_status)

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    try:
        args.func(args)
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
