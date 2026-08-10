# Cortex 私有 Web 部署

此部署方式只支持单用户私有访问。必须放在内网、Tailscale、Cloudflare Access 或已有身份网关之后；当前应用本身没有登录、多租户隔离或公网防护能力。

## 启动

```powershell
Copy-Item .env.example .env
docker compose up --build -d
Invoke-WebRequest http://127.0.0.1:8080/api/health
```

浏览器访问 `http://127.0.0.1:8080`。

## 数据与备份

SQLite、上传文件、知识库和导出文件都保存在 `cortex_data` Docker volume。停止服务时使用：

```powershell
docker compose down
```

不要使用 `docker compose down -v`，它会永久删除数据卷。升级前先备份：

```powershell
docker run --rm -v cortex_data:/data -v ${PWD}:/backup alpine tar czf /backup/cortex-data-backup.tgz -C /data .
```

## 停止

```powershell
docker compose down
```
