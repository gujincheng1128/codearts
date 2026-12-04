# 部署指南

## 一、环境准备

### 1. 服务器要求
- 操作系统：Linux (Ubuntu 20.04+ / CentOS 7+)
- Node.js：18.x 或更高版本
- 内存：至少 1GB
- 磁盘：至少 5GB

### 2. 安装Node.js

```bash
# Ubuntu
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt-get install -y nodejs

# CentOS
curl -fsSL https://rpm.nodesource.com/setup_18.x | sudo bash -
sudo yum install -y nodejs

# 验证安装
node -v
npm -v
```

## 二、后端部署

### 1. 上传代码

```bash
# 创建目录
sudo mkdir -p /opt/gaokao
sudo chown $USER:$USER /opt/gaokao

# 上传代码（方式1：scp）
scp -r gaokao-miniprogram/server user@server:/opt/gaokao/

# 上传代码（方式2：git clone）
cd /opt/gaokao
git clone <your-repo-url>
```

### 2. 安装依赖

```bash
cd /opt/gaokao/server
npm install --production
```

### 3. 配置环境变量

```bash
# 创建配置文件
cat > .env << EOF
PORT=3000
NODE_ENV=production
DB_PATH=/opt/gaokao/database/gaokao.db
CORS_ORIGINS=https://your-miniprogram-domain.com
LOG_LEVEL=info
EOF
```

### 4. 初始化数据库

```bash
# 确保database目录存在
mkdir -p database

# 执行数据库初始化脚本
node scripts/initDatabase.js

# 或从原应用复制数据库
# cp /path/to/original/database/* database/
```

### 5. 使用PM2管理进程

```bash
# 安装PM2
sudo npm install -g pm2

# 启动服务
pm2 start src/index.js --name gaokao-api

# 查看状态
pm2 status

# 查看日志
pm2 logs gaokao-api

# 设置开机自启
pm2 startup
pm2 save
```

### 6. 配置Nginx反向代理

```bash
# 安装Nginx
sudo apt install nginx

# 创建配置文件
sudo nano /etc/nginx/sites-available/gaokao-api
```

配置内容：

```nginx
server {
    listen 80;
    server_name api.example.com;  # 替换为你的域名

    location / {
        proxy_pass http://localhost:3000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_cache_bypass $http_upgrade;
    }
}
```

启用配置：

```bash
# 创建软链接
sudo ln -s /etc/nginx/sites-available/gaokao-api /etc/nginx/sites-enabled/

# 测试配置
sudo nginx -t

# 重载Nginx
sudo systemctl reload nginx
```

### 7. 配置HTTPS（推荐）

```bash
# 安装Certbot
sudo apt install certbot python3-certbot-nginx

# 获取SSL证书
sudo certbot --nginx -d api.example.com

# 自动续期
sudo certbot renew --dry-run
```

## 三、小程序部署

### 1. 修改API地址

编辑 `miniprogram/app.js`：

```javascript
globalData: {
  apiBaseUrl: 'https://api.example.com/api'  // 替换为你的API地址
}
```

### 2. 安装npm依赖

```bash
cd miniprogram
npm install
```

### 3. 微信开发者工具构建

1. 打开微信开发者工具
2. 导入项目：选择 `miniprogram` 目录
3. AppID：`wxff1959dbec7125ca`
4. 点击 "工具" -> "构建 npm"

### 4. 上传代码

1. 微信开发者工具右上角 -> "上传"
2. 填写版本号和项目备注
3. 点击 "上传"

### 5. 提交审核

1. 登录微信公众平台：https://mp.weixin.qq.com
2. 进入 "管理" -> "版本管理"
3. 点击 "提交审核"
4. 填写审核信息
5. 等待审核结果（通常1-3天）

### 6. 发布上线

审核通过后：
1. 微信公众平台 -> "版本管理"
2. 点击 "全量发布"
3. 用户即可使用小程序

## 四、数据迁移

### 从原WPF应用迁移

原数据库位置：`D:\opencode\gz\高考\publish-20260611-0523\Database\`

```bash
# 1. 下载数据库文件到服务器
scp -r /d/opencode/gz/高考/publish-20260611-0523/Database/* user@server:/opt/gaokao/database/

# 2. 验证数据
sqlite3 /opt/gaokao/database/gaokao.db
> .tables
> SELECT COUNT(*) FROM universities;
> .quit

# 3. 重启服务
pm2 restart gaokao-api
```

### 数据格式转换（如需要）

如果数据库结构不同，使用迁移脚本：

```bash
node scripts/migrateData.js
```

## 五、监控与维护

### 1. 日志查看

```bash
# PM2日志
pm2 logs gaokao-api

# Nginx日志
sudo tail -f /var/log/nginx/access.log
sudo tail -f /var/log/nginx/error.log
```

### 2. 性能监控

```bash
# PM2监控面板
pm2 monit

# 服务器资源
htop
```

### 3. 数据库维护

```bash
# 备份数据库
sqlite3 /opt/gaokao/database/gaokao.db ".backup /opt/gaokao/backup/gaokao_$(date +%Y%m%d).db"

# 定期清理日志
find /opt/gaokao/server/logs -mtime +30 -delete
```

### 4. 自动备份脚本

```bash
# 创建备份脚本
cat > /opt/gaokao/backup.sh << 'EOF'
#!/bin/bash
BACKUP_DIR="/opt/gaokao/backup"
DATE=$(date +%Y%m%d_%H%M%S)

# 备份数据库
sqlite3 /opt/gaokao/database/gaokao.db ".backup $BACKUP_DIR/gaokao_$DATE.db"

# 保留最近7天的备份
find $BACKUP_DIR -name "gaokao_*.db" -mtime +7 -delete

echo "Backup completed: $DATE"
EOF

# 设置权限
chmod +x /opt/gaokao/backup.sh

# 添加到crontab（每天凌晨2点执行）
(crontab -l 2>/dev/null; echo "0 2 * * * /opt/gaokao/backup.sh >> /opt/gaokao/backup.log 2>&1") | crontab -
```

## 六、故障排查

### 服务无法启动

```bash
# 检查端口占用
sudo lsof -i:3000

# 检查PM2状态
pm2 status

# 查看错误日志
pm2 logs gaokao-api --err
```

### 数据库连接失败

```bash
# 检查数据库文件
ls -la /opt/gaokao/database/

# 检查文件权限
chmod 644 /opt/gaokao/database/gaokao.db
```

### 小程序无法访问API

1. 检查API地址是否正确（HTTPS）
2. 检查服务器防火墙
3. 检查微信小程序后台域名配置

```bash
# 测试API
curl https://api.example.com/health
```

### 微信小程序域名配置

登录微信公众平台 -> "开发" -> "开发管理" -> "开发设置" -> "服务器域名"

添加：
- request合法域名：`https://api.example.com`

## 七、安全建议

1. **启用HTTPS**：必须使用HTTPS
2. **限流保护**：已内置限流中间件
3. **输入验证**：所有API已做参数验证
4. **日志脱敏**：不记录敏感信息
5. **定期备份**：每日自动备份数据库
6. **更新依赖**：定期更新npm包

## 八、更新部署

```bash
# 1. 拉取最新代码
cd /opt/gaokao/server
git pull

# 2. 安装新依赖
npm install --production

# 3. 重启服务
pm2 restart gaokao-api

# 4. 验证
curl https://api.example.com/health
```

---

**部署完成后，访问以下地址验证：**

- 健康检查：`https://api.example.com/health`
- API文档：`https://api.example.com/`

**小程序访问：**
微信搜索"高考志愿助手"或扫描小程序码
