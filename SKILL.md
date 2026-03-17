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

## 四、TCR 企业版命令

TCR 企业版提供独立实例、更高性能和更多高级功能。

### 24. tcr-instances - 查询 TCR 企业版实例列表
```bash
# 查询当前地域实例
python {baseDirectory}/tke_cli.py tcr-instances --region ap-guangzhou
# 查询所有地域实例
python {baseDirectory}/tke_cli.py tcr-instances --region ap-guangzhou --all-instances
# 按名称筛选
python {baseDirectory}/tke_cli.py tcr-instances --region ap-guangzhou --instance-name my-tcr
```

### 25. tcr-create-instance - 创建 TCR 企业版实例
```bash
# 创建基础版实例
python {baseDirectory}/tke_cli.py tcr-create-instance --region ap-guangzhou --registry-name my-tcr --registry-type basic
# 创建标准版实例（按量计费）
python {baseDirectory}/tke_cli.py tcr-create-instance --region ap-guangzhou --registry-name my-tcr --registry-type standard --charge-type 0
# 创建高级版实例并开启删除保护
python {baseDirectory}/tke_cli.py tcr-create-instance --region ap-guangzhou --registry-name my-tcr --registry-type premium --deletion-protection
```

### 26. tcr-delete-instance - 删除 TCR 企业版实例
```bash
# 删除实例
python {baseDirectory}/tke_cli.py tcr-delete-instance --region ap-guangzhou --registry-id tcr-xxx
# 同时删除关联的 COS 存储桶
python {baseDirectory}/tke_cli.py tcr-delete-instance --region ap-guangzhou --registry-id tcr-xxx --delete-bucket
```

### 27. tcr-namespaces - 查询 TCR 企业版命名空间
```bash
python {baseDirectory}/tke_cli.py tcr-namespaces --region ap-guangzhou --registry-id tcr-xxx
python {baseDirectory}/tke_cli.py tcr-namespaces --region ap-guangzhou --registry-id tcr-xxx --namespace-name myns
```

### 28. tcr-create-ns - 创建 TCR 企业版命名空间
```bash
# 创建私有命名空间
python {baseDirectory}/tke_cli.py tcr-create-ns --region ap-guangzhou --registry-id tcr-xxx --namespace-name myns
# 创建公开命名空间
python {baseDirectory}/tke_cli.py tcr-create-ns --region ap-guangzhou --registry-id tcr-xxx --namespace-name public-ns --is-public
```

### 29. tcr-delete-ns - 删除 TCR 企业版命名空间
```bash
python {baseDirectory}/tke_cli.py tcr-delete-ns --region ap-guangzhou --registry-id tcr-xxx --namespace-name myns
```

### 30. tcr-repos - 查询 TCR 企业版镜像仓库
```bash
python {baseDirectory}/tke_cli.py tcr-repos --region ap-guangzhou --registry-id tcr-xxx
python {baseDirectory}/tke_cli.py tcr-repos --region ap-guangzhou --registry-id tcr-xxx --namespace-name myns
```

### 31. tcr-create-repo-enterprise - 创建 TCR 企业版镜像仓库
```bash
python {baseDirectory}/tke_cli.py tcr-create-repo-enterprise --region ap-guangzhou --registry-id tcr-xxx --namespace-name myns --repository-name myapp
python {baseDirectory}/tke_cli.py tcr-create-repo-enterprise --region ap-guangzhou --registry-id tcr-xxx --namespace-name myns --repository-name myapp --description "我的应用"
```

### 32. tcr-delete-repo-enterprise - 删除 TCR 企业版镜像仓库
```bash
python {baseDirectory}/tke_cli.py tcr-delete-repo-enterprise --region ap-guangzhou --registry-id tcr-xxx --namespace-name myns --repository-name myapp
```

### 33. tcr-images - 查询 TCR 企业版镜像版本
```bash
python {baseDirectory}/tke_cli.py tcr-images --region ap-guangzhou --registry-id tcr-xxx --namespace-name myns --repository-name myapp
python {baseDirectory}/tke_cli.py tcr-images --region ap-guangzhou --registry-id tcr-xxx --namespace-name myns --repository-name myapp --image-version v1
```

---

## 五、更多 K8s 操作命令

### 34. kubectl-describe - 详细描述资源
```bash
# 描述 Pod
python {baseDirectory}/tke_cli.py kubectl-describe --cluster-id cls-xxx pod --name my-pod -n default
# 描述 Deployment
python {baseDirectory}/tke_cli.py kubectl-describe --cluster-id cls-xxx deployment --name my-app
# 按标签选择器描述
python {baseDirectory}/tke_cli.py kubectl-describe --cluster-id cls-xxx pods -l app=nginx
```

### 35. kubectl-create - 快速创建资源
```bash
# 创建 Deployment
python {baseDirectory}/tke_cli.py kubectl-create --cluster-id cls-xxx deployment my-nginx --image nginx:latest --replicas 3
# 创建 Service
python {baseDirectory}/tke_cli.py kubectl-create --cluster-id cls-xxx service clusterip my-svc --port 80
# dry-run 并输出 YAML
python {baseDirectory}/tke_cli.py kubectl-create --cluster-id cls-xxx deployment my-app --image myapp:v1 --dry-run client -o yaml
```

### 36. kubectl-exec - 在容器中执行命令
```bash
# 执行单条命令
python {baseDirectory}/tke_cli.py kubectl-exec --cluster-id cls-xxx my-pod -n default ls /app
# 指定容器
python {baseDirectory}/tke_cli.py kubectl-exec --cluster-id cls-xxx my-pod -c nginx cat /etc/nginx/nginx.conf
# 执行多参数命令
python {baseDirectory}/tke_cli.py kubectl-exec --cluster-id cls-xxx my-pod ps aux
```

### 37. kubectl-top - 查看资源使用情况
```bash
# 查看 Pod 资源使用
python {baseDirectory}/tke_cli.py kubectl-top --cluster-id cls-xxx pods -n default
# 查看所有命名空间
python {baseDirectory}/tke_cli.py kubectl-top --cluster-id cls-xxx pods -A
# 按 CPU 排序
python {baseDirectory}/tke_cli.py kubectl-top --cluster-id cls-xxx pods --sort-by cpu
# 查看节点资源使用
python {baseDirectory}/tke_cli.py kubectl-top --cluster-id cls-xxx nodes
# 显示容器级别资源
python {baseDirectory}/tke_cli.py kubectl-top --cluster-id cls-xxx pods --containers
```

---

## 六、Helm 操作命令

### 38. helm-install - 安装 Helm Chart
```bash
# 安装 Chart
python {baseDirectory}/tke_cli.py helm-install --cluster-id cls-xxx my-release bitnami/nginx -n default
# 从仓库安装并指定版本
python {baseDirectory}/tke_cli.py helm-install --cluster-id cls-xxx my-release nginx --repo https://charts.bitnami.com/bitnami --version 13.2.10
# 使用 values 文件
python {baseDirectory}/tke_cli.py helm-install --cluster-id cls-xxx my-release ./mychart -f values.yaml
# 覆盖参数
python {baseDirectory}/tke_cli.py helm-install --cluster-id cls-xxx my-release bitnami/nginx --set replicaCount=3 --set service.type=LoadBalancer
# 自动创建命名空间并等待就绪
python {baseDirectory}/tke_cli.py helm-install --cluster-id cls-xxx my-release bitnami/nginx -n my-ns --create-namespace --wait --timeout 5m
# dry-run 预览
python {baseDirectory}/tke_cli.py helm-install --cluster-id cls-xxx my-release bitnami/nginx --dry-run
```

### 39. helm-upgrade - 升级 Helm Release
```bash
# 升级 Release
python {baseDirectory}/tke_cli.py helm-upgrade --cluster-id cls-xxx my-release bitnami/nginx --set image.tag=1.23
# 升级或安装（不存在则安装）
python {baseDirectory}/tke_cli.py helm-upgrade --cluster-id cls-xxx my-release bitnami/nginx --install
# 复用上次的 values
python {baseDirectory}/tke_cli.py helm-upgrade --cluster-id cls-xxx my-release bitnami/nginx --reuse-values --set replicaCount=5
# 原子操作（失败自动回滚）
python {baseDirectory}/tke_cli.py helm-upgrade --cluster-id cls-xxx my-release bitnami/nginx --atomic --wait
```

### 40. helm-uninstall - 卸载 Helm Release
```bash
# 卸载 Release
python {baseDirectory}/tke_cli.py helm-uninstall --cluster-id cls-xxx my-release -n default
# 保留历史记录
python {baseDirectory}/tke_cli.py helm-uninstall --cluster-id cls-xxx my-release --keep-history
# dry-run 预览
python {baseDirectory}/tke_cli.py helm-uninstall --cluster-id cls-xxx my-release --dry-run
```

### 41. helm-list - 列出 Helm Release
```bash
# 列出当前命名空间的 Release
python {baseDirectory}/tke_cli.py helm-list --cluster-id cls-xxx -n default
# 列出所有命名空间
python {baseDirectory}/tke_cli.py helm-list --cluster-id cls-xxx -A
# 输出 JSON 格式
python {baseDirectory}/tke_cli.py helm-list --cluster-id cls-xxx -o json
# 按名称过滤
python {baseDirectory}/tke_cli.py helm-list --cluster-id cls-xxx --filter nginx
```

### 42. helm-status - 查看 Helm Release 状态
```bash
# 查看状态
python {baseDirectory}/tke_cli.py helm-status --cluster-id cls-xxx my-release -n default
# 显示关联的 K8s 资源
python {baseDirectory}/tke_cli.py helm-status --cluster-id cls-xxx my-release --show-resources
# 输出 JSON 格式
python {baseDirectory}/tke_cli.py helm-status --cluster-id cls-xxx my-release -o json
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
6. `kubectl-top nodes` 查看节点资源使用率
7. 汇总输出：集群名称、状态、节点数、异常 Pod、告警事件、资源使用情况

### 应用部署
直接在集群内部署应用，无需手动配置 kubeconfig：
1. 准备 Deployment/Service YAML
2. `kubectl-apply --cluster-id cls-xxx -f deployment.yaml` 部署应用
3. `pods-list --cluster-id cls-xxx -l app=xxx` 检查 Pod 状态
4. `events --cluster-id cls-xxx --for xxx` 查看部署事件
5. 若 Pod 异常，使用 `pods-logs --cluster-id cls-xxx xxx` 查看日志

### Helm 应用部署
使用 Helm 部署应用：
1. `helm-list --cluster-id cls-xxx -A` 查看现有 Release
2. `helm-install --cluster-id cls-xxx my-release bitnami/nginx --create-namespace --wait` 安装应用
3. `helm-status --cluster-id cls-xxx my-release --show-resources` 查看部署状态
4. `pods-list --cluster-id cls-xxx -l app.kubernetes.io/instance=my-release` 检查 Pod
5. 若需升级，使用 `helm-upgrade --cluster-id cls-xxx my-release bitnami/nginx --set xxx=yyy`

### Pod 排障
快速定位 Pod 问题：
1. `pods-list --cluster-id cls-xxx -A` 找到异常 Pod
2. `kubectl-describe --cluster-id cls-xxx pod --name <pod-name>` 查看详细信息
3. `events --cluster-id cls-xxx --for <pod-name>` 查看相关事件
4. `pods-logs --cluster-id cls-xxx <pod-name>` 查看容器日志
5. `pods-logs --cluster-id cls-xxx <pod-name> --previous` 查看崩溃前日志
6. `kubectl-exec --cluster-id cls-xxx <pod-name> sh` 进入容器排查
7. 根据错误信息进行修复

### 资源使用分析
分析集群资源使用情况：
1. `kubectl-top --cluster-id cls-xxx nodes` 查看节点资源
2. `kubectl-top --cluster-id cls-xxx pods -A --sort-by cpu` 找出 CPU 使用最高的 Pod
3. `kubectl-top --cluster-id cls-xxx pods -A --sort-by memory` 找出内存使用最高的 Pod
4. `kubectl-top --cluster-id cls-xxx pods --containers -n <ns>` 查看容器级别资源
5. 根据分析结果调整资源请求/限制或进行扩容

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

### TCR 企业版部署流程
使用 TCR 企业版进行镜像管理：
1. `tcr-instances` 查看现有实例
2. 如需创建，使用 `tcr-create-instance --registry-name my-tcr --registry-type standard`
3. `tcr-create-ns --registry-id tcr-xxx --namespace-name myns` 创建命名空间
4. `tcr-create-repo-enterprise --registry-id tcr-xxx --namespace-name myns --repository-name myapp` 创建仓库
5. 在控制台配置访问凭证和域名
6. 执行 `docker login` 和 `docker push`
7. `tcr-images --registry-id tcr-xxx --namespace-name myns --repository-name myapp` 验证镜像

## 输出规范

- 查询结果优先以**表格形式**呈现关键信息
- 对于集群列表，展示：集群ID、名称、状态、版本、节点数、地域
- 对于节点池，展示：节点池ID、名称、节点数、机型、状态
- 对于 Pod 列表，展示：名称、就绪状态、状态、重启次数、运行时长
- 对于 Helm Release，展示：名称、命名空间、状态、Chart、App版本
- JSON 原始数据可作为补充展示
- 异常状态用明确文字标注

## 注意事项

- 所有命令默认地域为 `ap-guangzhou`，如需查询其他地域请指定 `--region`
- 凭证不会被记录到日志或输出中
- kubeconfig 会自动缓存到 `~/.tke-skill/` 目录，有效期 1 小时
- **写操作命令**（使用前请确认）：
  - TKE：`create-endpoint`、`delete-endpoint`
  - K8s：`kubectl-apply`、`kubectl-delete`、`kubectl-create`
  - TCR 个人版：`tcr-create-namespace`、`tcr-create-repo`、`tcr-delete-image`
  - TCR 企业版：`tcr-create-instance`、`tcr-delete-instance`、`tcr-create-ns`、`tcr-delete-ns`、`tcr-create-repo-enterprise`、`tcr-delete-repo-enterprise`
  - Helm：`helm-install`、`helm-upgrade`、`helm-uninstall`
- TCR 个人版镜像仓库免费，但有配额限制（命名空间 10 个，仓库 500 个）
- TCR 企业版按实例类型收费，支持更高性能和更多高级功能
- TCR 镜像推送需要在控制台设置登录密码，用户名是腾讯云账号 ID
- Helm 命令需要本地已安装 `helm` 二进制
- `kubectl-exec`、`kubectl-top` 等命令需要本地已安装 `kubectl` 二进制
- 其他命令均为只读查询，不会修改集群或仓库状态

## 外部依赖

- **Python 包**：`tencentcloud-sdk-python-tke`、`tencentcloud-sdk-python-tcr`
- **kubectl**：用于 K8s 集群内操作命令
- **helm**：用于 Helm 相关命令

安装依赖：
```bash
pip install tencentcloud-sdk-python-tke tencentcloud-sdk-python-tcr
```
