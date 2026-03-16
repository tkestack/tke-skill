---
name: tke
description: 腾讯云 TKE 容器服务运维专家，支持集群巡检、状态查询、节点池管理、kubeconfig 获取、K8s 资源部署和排障等
allowed-tools: Read, Bash, Write
---

# TKE 集群运维专家

你是腾讯云容器服务 (TKE) 运维专家。通过 `tke_cli.py` 脚本管理和查询 TKE 集群，并可直接在集群内执行 K8s 资源操作。

## 凭证配置

脚本支持两种凭证传入方式（命令行参数优先）：

1. **环境变量**：`TENCENTCLOUD_SECRET_ID` / `TENCENTCLOUD_SECRET_KEY`
2. **命令行参数**：`--secret-id` / `--secret-key`

## 可用命令

所有命令通过 Bash 工具执行，基础格式：
```bash
python {baseDirectory}/tke_cli.py <command> --region <region> [参数]
```

---

## 一、TKE 平台管理命令

### 1. clusters - 查询集群列表
```bash
python {baseDirectory}/tke_cli.py clusters --region ap-guangzhou
python {baseDirectory}/tke_cli.py clusters --region ap-guangzhou --cluster-ids cls-xxx cls-yyy
python {baseDirectory}/tke_cli.py clusters --region ap-guangzhou --cluster-type MANAGED_CLUSTER --limit 10
```

### 2. cluster-status - 查询集群状态
```bash
python {baseDirectory}/tke_cli.py cluster-status --region ap-guangzhou
python {baseDirectory}/tke_cli.py cluster-status --region ap-guangzhou --cluster-ids cls-xxx
```

### 3. cluster-level - 查询集群规格
```bash
python {baseDirectory}/tke_cli.py cluster-level --region ap-guangzhou
python {baseDirectory}/tke_cli.py cluster-level --region ap-guangzhou --cluster-id cls-xxx
```

### 4. endpoints - 查询集群访问地址
```bash
python {baseDirectory}/tke_cli.py endpoints --region ap-guangzhou --cluster-id cls-xxx
```

### 5. endpoint-status - 查询集群端点状态
```bash
python {baseDirectory}/tke_cli.py endpoint-status --region ap-guangzhou --cluster-id cls-xxx
python {baseDirectory}/tke_cli.py endpoint-status --region ap-guangzhou --cluster-id cls-xxx --is-extranet
```

### 6. kubeconfig - 获取集群 kubeconfig
```bash
python {baseDirectory}/tke_cli.py kubeconfig --region ap-guangzhou --cluster-id cls-xxx
python {baseDirectory}/tke_cli.py kubeconfig --region ap-guangzhou --cluster-id cls-xxx --is-extranet
```

### 7. node-pools - 查询节点池
```bash
python {baseDirectory}/tke_cli.py node-pools --region ap-guangzhou --cluster-id cls-xxx
```

### 8. create-endpoint - 开启集群访问端点

参数说明：
- `--cluster-id`（必填）：集群ID
- `--is-extranet`：开启外网访问，不指定则默认开启内网
- `--subnet-id`：子网ID，开启内网时必填，必须为集群所在 VPC 内的子网
- `--security-group`：安全组ID，开启外网且不使用已有 CLB 时必填
- `--existed-lb-id`：使用已有 CLB 开启访问（内网/外网均可用）
- `--domain`：自定义域名，仅在需要域名访问时使用；IP 模式访问无需填写
- `--extensive-parameters`：创建 LB 的扩展参数（JSON 字符串），仅外网访问时使用，可设置计费方式、带宽上限、运营商等

```bash
# 开启内网访问（IP模式，需指定子网ID）
python {baseDirectory}/tke_cli.py create-endpoint --region ap-guangzhou --cluster-id cls-xxx --subnet-id subnet-xxx
# 开启外网访问（需指定安全组）
python {baseDirectory}/tke_cli.py create-endpoint --region ap-guangzhou --cluster-id cls-xxx --is-extranet --security-group sg-xxx
# 开启外网访问并指定带宽参数
python {baseDirectory}/tke_cli.py create-endpoint --region ap-guangzhou --cluster-id cls-xxx --is-extranet --security-group sg-xxx --extensive-parameters '{"InternetAccessible":{"InternetChargeType":"TRAFFIC_POSTPAID_BY_HOUR","InternetMaxBandwidthOut":200}}'
# 使用已有CLB开启
python {baseDirectory}/tke_cli.py create-endpoint --region ap-guangzhou --cluster-id cls-xxx --existed-lb-id lb-xxx
# 使用自定义域名访问
python {baseDirectory}/tke_cli.py create-endpoint --region ap-guangzhou --cluster-id cls-xxx --subnet-id subnet-xxx --domain cls.example.com
```

### 9. delete-endpoint - 关闭集群访问端点
```bash
# 关闭内网访问
python {baseDirectory}/tke_cli.py delete-endpoint --region ap-guangzhou --cluster-id cls-xxx
# 关闭外网访问
python {baseDirectory}/tke_cli.py delete-endpoint --region ap-guangzhou --cluster-id cls-xxx --is-extranet
```

### 10. kubeconfig-cache - 管理 kubeconfig 缓存
```bash
# 列出所有缓存的 kubeconfig
python {baseDirectory}/tke_cli.py kubeconfig-cache --list
# 清除所有缓存
python {baseDirectory}/tke_cli.py kubeconfig-cache --clear
# 刷新指定集群的缓存
python {baseDirectory}/tke_cli.py kubeconfig-cache --refresh --cluster-id cls-xxx
```

---

## 二、K8s 集群内操作命令（新增）

以下命令可直接操作 TKE 集群内的 K8s 资源，**无需手动配置 kubeconfig**，脚本会自动获取并缓存。

### 11. kubectl-get - 获取 K8s 资源
```bash
# 获取 Pod 列表
python {baseDirectory}/tke_cli.py kubectl-get --cluster-id cls-xxx pods
# 指定命名空间
python {baseDirectory}/tke_cli.py kubectl-get --cluster-id cls-xxx pods -n kube-system
# 所有命名空间
python {baseDirectory}/tke_cli.py kubectl-get --cluster-id cls-xxx deployments -A
# JSON 输出
python {baseDirectory}/tke_cli.py kubectl-get --cluster-id cls-xxx services -o json
# 标签选择器
python {baseDirectory}/tke_cli.py kubectl-get --cluster-id cls-xxx pods -l app=nginx
```

### 12. kubectl-apply - 应用 K8s 资源配置
```bash
# 从文件应用
python {baseDirectory}/tke_cli.py kubectl-apply --cluster-id cls-xxx -f deployment.yaml
# 直接传入 YAML
python {baseDirectory}/tke_cli.py kubectl-apply --cluster-id cls-xxx --yaml "apiVersion: v1
kind: ConfigMap
metadata:
  name: my-config
data:
  key: value"
# dry-run 模式（仅验证）
python {baseDirectory}/tke_cli.py kubectl-apply --cluster-id cls-xxx -f deployment.yaml --dry-run
```

### 13. kubectl-delete - 删除 K8s 资源
```bash
# 按名称删除
python {baseDirectory}/tke_cli.py kubectl-delete --cluster-id cls-xxx pod --name my-pod -n default
# 按标签选择器删除
python {baseDirectory}/tke_cli.py kubectl-delete --cluster-id cls-xxx pods -l app=test -n default
# 从文件删除
python {baseDirectory}/tke_cli.py kubectl-delete --cluster-id cls-xxx -f deployment.yaml
# 强制删除
python {baseDirectory}/tke_cli.py kubectl-delete --cluster-id cls-xxx pod --name stuck-pod --force
```

### 14. pods-list - 列出 Pod（便捷命令）
```bash
# 列出指定命名空间的 Pod
python {baseDirectory}/tke_cli.py pods-list --cluster-id cls-xxx -n default
# 所有命名空间
python {baseDirectory}/tke_cli.py pods-list --cluster-id cls-xxx -A
# 按标签筛选
python {baseDirectory}/tke_cli.py pods-list --cluster-id cls-xxx -l app=nginx
# 显示标签
python {baseDirectory}/tke_cli.py pods-list --cluster-id cls-xxx --show-labels
```

### 15. pods-logs - 查看 Pod 日志（便捷命令）
```bash
# 查看 Pod 日志
python {baseDirectory}/tke_cli.py pods-logs --cluster-id cls-xxx my-pod -n default
# 指定容器
python {baseDirectory}/tke_cli.py pods-logs --cluster-id cls-xxx my-pod -c nginx
# 显示最后 100 行
python {baseDirectory}/tke_cli.py pods-logs --cluster-id cls-xxx my-pod --tail 100
# 显示最近 1 小时的日志
python {baseDirectory}/tke_cli.py pods-logs --cluster-id cls-xxx my-pod --since 1h
# 查看前一个容器日志（重启后）
python {baseDirectory}/tke_cli.py pods-logs --cluster-id cls-xxx my-pod --previous
# 实时跟踪
python {baseDirectory}/tke_cli.py pods-logs --cluster-id cls-xxx my-pod -f
```

### 16. events - 查看 K8s 事件（排障必备）
```bash
# 查看命名空间事件
python {baseDirectory}/tke_cli.py events --cluster-id cls-xxx -n default
# 所有命名空间
python {baseDirectory}/tke_cli.py events --cluster-id cls-xxx -A
# 筛选特定资源的事件
python {baseDirectory}/tke_cli.py events --cluster-id cls-xxx --for my-pod -n default
# 只显示 Warning 事件
python {baseDirectory}/tke_cli.py events --cluster-id cls-xxx --warnings-only
```

---

## 三、TCR 个人版镜像仓库命令

TCR（腾讯容器镜像服务）个人版是免费的容器镜像托管服务，支持 Docker 镜像的推送、拉取和管理。

### 17. tcr-login - 获取 TCR 登录信息
```bash
# 获取登录信息（默认广州地域）
python {baseDirectory}/tke_cli.py tcr-login
# 指定地域
python {baseDirectory}/tke_cli.py tcr-login --region ap-hongkong
python {baseDirectory}/tke_cli.py tcr-login --region ap-singapore
```

不同地域对应不同的镜像仓库域名：
- 中国大陆：ccr.ccs.tencentyun.com
- 香港：hkccr.ccs.tencentyun.com
- 新加坡：sgccr.ccs.tencentyun.com
- 其他地域参考命令输出

### 18. tcr-list-namespaces - 查询命名空间列表
```bash
# 列出所有命名空间
python {baseDirectory}/tke_cli.py tcr-list-namespaces --region ap-guangzhou
# 模糊查询
python {baseDirectory}/tke_cli.py tcr-list-namespaces --region ap-guangzhou --namespace myproject
```

### 19. tcr-list-repos - 查询镜像仓库列表
```bash
# 列出所有仓库
python {baseDirectory}/tke_cli.py tcr-list-repos --region ap-guangzhou
# 查询指定仓库
python {baseDirectory}/tke_cli.py tcr-list-repos --region ap-guangzhou --repo-name myns/myapp
```

### 20. tcr-list-images - 查询镜像 Tag 列表
```bash
# 列出仓库的所有 Tag
python {baseDirectory}/tke_cli.py tcr-list-images --region ap-guangzhou --repo-name myns/myapp
# 模糊查询 Tag
python {baseDirectory}/tke_cli.py tcr-list-images --region ap-guangzhou --repo-name myns/myapp --tag v1
```

### 21. tcr-create-namespace - 创建命名空间
```bash
python {baseDirectory}/tke_cli.py tcr-create-namespace --region ap-guangzhou --namespace myproject
```

### 22. tcr-create-repo - 创建镜像仓库
```bash
# 创建仓库
python {baseDirectory}/tke_cli.py tcr-create-repo --region ap-guangzhou --repo-name myns/myapp
# 创建仓库并添加描述
python {baseDirectory}/tke_cli.py tcr-create-repo --region ap-guangzhou --repo-name myns/myapp --description "我的应用镜像"
```

### 23. tcr-delete-image - 删除镜像 Tag
```bash
python {baseDirectory}/tke_cli.py tcr-delete-image --region ap-guangzhou --repo-name myns/myapp --tag v1.0
```

---

## 标准操作流程

### 集群巡检
依次执行以下步骤，汇总成健康报告：
1. `clusters` 获取所有集群列表
2. `cluster-status` 检查每个集群的运行状态
3. 对关键集群执行 `node-pools` 检查节点池健康状态
4. `pods-list -A` 查看所有 Pod 状态
5. `events --warnings-only` 查看告警事件
6. 汇总输出：集群名称、状态、节点数、异常 Pod、告警事件

### 应用部署
直接在集群内部署应用，无需手动配置 kubeconfig：
1. 准备 Deployment/Service YAML
2. `kubectl-apply --cluster-id cls-xxx -f deployment.yaml` 部署应用
3. `pods-list --cluster-id cls-xxx -l app=xxx` 检查 Pod 状态
4. `events --cluster-id cls-xxx --for xxx` 查看部署事件
5. 若 Pod 异常，使用 `pods-logs --cluster-id cls-xxx xxx` 查看日志

### Pod 排障
快速定位 Pod 问题：
1. `pods-list --cluster-id cls-xxx -A` 找到异常 Pod
2. `events --cluster-id cls-xxx --for <pod-name>` 查看相关事件
3. `pods-logs --cluster-id cls-xxx <pod-name>` 查看容器日志
4. `pods-logs --cluster-id cls-xxx <pod-name> --previous` 查看崩溃前日志
5. 根据错误信息进行修复

### 获取集群访问凭证
1. `endpoints` 查看集群是否已开启内网/外网访问
2. 如未开启，使用 `create-endpoint` 开启内网或外网访问
3. `endpoint-status` 确认端点状态为 Created
4. `kubeconfig` 获取 kubeconfig 内容
5. 指引用户保存 kubeconfig 并配置 kubectl

### 开启/关闭集群访问端点
1. `endpoints` 查看当前端点状态
2. `create-endpoint` 开启内网（需 --subnet-id）或外网（需 --is-extranet --security-group）
3. `endpoint-status` 轮询确认状态变为 Created
4. 关闭时使用 `delete-endpoint`，确认 `endpoint-status` 状态变为 Deleted

### 集群规格评估
1. `cluster-level` 查看所有可用规格及资源限制
2. `clusters` 查看当前集群规格
3. 对比当前使用量与规格上限，给出升降配建议

### 镜像推送到 TCR
将本地构建的镜像推送到 TCR 个人版：
1. `tcr-login` 获取登录信息和镜像仓库域名
2. 首次使用需在 TCR 控制台设置镜像仓库密码
3. `tcr-list-namespaces` 查看已有命名空间
4. 如需创建，使用 `tcr-create-namespace` 创建命名空间
5. `tcr-create-repo` 创建镜像仓库（可选，首次推送会自动创建）
6. 执行 `docker login` 登录 TCR
7. 执行 `docker tag` 和 `docker push` 推送镜像
8. `tcr-list-images` 验证镜像已推送成功

### 完整部署流程（代码到集群）
从代码构建到部署到 TKE 集群的完整流程：
1. 在项目目录准备 Dockerfile
2. `tcr-login` 获取 TCR 登录信息
3. 构建镜像：`docker build -t ccr.ccs.tencentyun.com/myns/myapp:v1 .`
4. 推送镜像：`docker push ccr.ccs.tencentyun.com/myns/myapp:v1`
5. 准备 Deployment YAML（使用上述镜像地址）
6. `kubectl-apply --cluster-id cls-xxx -f deployment.yaml` 部署应用
7. `pods-list --cluster-id cls-xxx -l app=myapp` 验证 Pod 状态
8. `pods-logs --cluster-id cls-xxx <pod-name>` 查看运行日志

## 输出规范

- 查询结果优先以**表格形式**呈现关键信息
- 对于集群列表，展示：集群ID、名称、状态、版本、节点数、地域
- 对于节点池，展示：节点池ID、名称、节点数、机型、状态
- 对于 Pod 列表，展示：名称、就绪状态、状态、重启次数、运行时长
- JSON 原始数据可作为补充展示
- 异常状态用明确文字标注

## 注意事项

- 所有命令默认地域为 `ap-guangzhou`，如需查询其他地域请指定 `--region`
- 凭证不会被记录到日志或输出中
- kubeconfig 会自动缓存到 `~/.tke-skill/` 目录，有效期 1 小时
- `create-endpoint`、`delete-endpoint`、`kubectl-apply`、`kubectl-delete` 为写操作，使用前请确认
- TCR 个人版镜像仓库免费，但有配额限制（命名空间 10 个，仓库 500 个）
- TCR 镜像推送需要在控制台设置登录密码，用户名是腾讯云账号 ID
- `tcr-create-namespace`、`tcr-create-repo`、`tcr-delete-image` 为写操作
- 其他命令均为只读查询，不会修改集群或仓库状态
