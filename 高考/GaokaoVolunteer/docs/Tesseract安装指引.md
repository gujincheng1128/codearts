# Tesseract OCR 安装指引

## Windows 安装步骤

### 1. 下载安装包

访问 UB Mannheim 的 Tesseract 发布页面：
https://github.com/UB-Mannheim/tesseract/wiki

下载最新版本的 Windows 安装包：
- `tesseract-ocr-w64-setup-5.3.3.20231005.exe`（或更新版本）

### 2. 安装

运行下载的安装包，**重要设置**：

1. **语言数据**：在 "Additional language data" 选项中，勾选：
   - `Chinese - Simplified` (简体中文)
   - `Chinese - Traditional` (繁体中文，可选)
   - `English` (默认已选)

2. **安装路径**：建议使用默认路径：
   ```
   C:\Program Files\Tesseract-OCR\
   ```

3. **PATH 配置**：勾选 "Add to PATH" 选项

### 3. 验证安装

打开命令行，执行：

```powershell
tesseract --version
```

应显示类似输出：
```
tesseract 5.3.3
 leptonica-1.83.1
...
```

### 4. 测试中文识别

```powershell
tesseract --list-langs
```

应包含：
```
chi_sim  # 简体中文
chi_tra  # 繁体中文
eng      # 英文
```

## Python 集成

### 安装 Python 包

```bash
pip install pytesseract pdf2image pillow
```

### 指定 Tesseract 路径

如果未添加到 PATH，在代码中指定：

```python
import pytesseract
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
```

### 使用示例

```python
from pdf2image import convert_from_path
import pytesseract

# 转换 PDF 为图像
images = convert_from_path('招生计划.pdf', dpi=300)

# OCR 识别
text = pytesseract.image_to_string(images[0], lang='chi_sim+eng')
print(text)
```

## Poppler 依赖（pdf2image 需要）

pdf2image 需要 Poppler 工具：

### 下载 Poppler

1. 访问：https://github.com/oschwartz10612/poppler-windows/releases
2. 下载最新的 `Release-x.x.x_x.zip`
3. 解压到 `C:\Program Files\poppler`
4. 将 `C:\Program Files\poppler\Library\bin` 添加到系统 PATH

### 验证 Poppler

```powershell
pdftoppm -h
```

## 故障排除

### 问题 1: Tesseract not installed

**解决方案**：
- 检查 PATH 环境变量
- 或在代码中显式指定路径

### 问题 2: 中文识别乱码

**解决方案**：
- 确保安装了 `chi_sim` 语言包
- 使用 `lang='chi_sim+eng'` 参数

### 问题 3: pdf2image 报错

**解决方案**：
- 确保安装了 Poppler
- 检查 PATH 是否包含 Poppler bin 目录

## 替代方案

如果 Tesseract 安装困难，可使用：

1. **在线 OCR 服务**
   - 百度 OCR API
   - 腾讯云 OCR
   - 阿里云 OCR

2. **手动导入**
   - 使用 Excel 导入功能
   - 用户手动整理数据到 Excel

---
_创建时间：2026-04-20_
