# PNG Resizer

一个高效的PNG图像压缩工具，通过优化压缩算法和减少元数据来减小文件体积，同时保持视觉质量。

## 特性

- **智能压缩**: 使用优化的zlib压缩级别和PNG编码策略
- **透明度保护**: 完整保留alpha透明通道，无视觉损失
- **尺寸调整**: 支持指定尺寸缩放或按比例缩放
- **批量处理**: 支持多文件并发处理，自动进度跟踪
- **三种压缩级别**: 低、中、高，平衡速度与压缩率
- **详细统计**: 显示压缩前后的文件大小对比和尺寸变化
- **元数据处理**: 可选择保留或移除PNG元数据chunk
- **日志报告**: 可选的日志文件和汇总报告输出

## 安装

```bash
# 使用pip安装
pip install -e .

# 或从源码安装
git clone https://github.com/yourusername/png-resizer.git
cd png-resizer
pip install -e .
```

### 依赖

- Python 3.8+
- Pillow >= 10.0.0
- click >= 8.0.0
- tqdm >= 4.65.0

## 使用方法

### 压缩单个文件

```bash
# 基本用法（覆盖原文件）
pngresizer single image.png

# 指定输出文件
pngresizer single image.png -o compressed.png

# 使用高压缩级别
pngresizer single image.png -o compressed.png --level high

# 保留元数据
pngresizer single image.png --preserve-metadata

# 调整尺寸
pngresizer single image.png -o output.png --resize 800x600

# 按比例缩放（缩小到50%）
pngresizer single image.png -o output.png --scale 0.5

# 按比例放大（200%）
pngresizer single image.png -o output.png --scale 2.0
```

### 批量处理文件

```bash
# 压缩多个文件
pngresizer batch *.png -o ./compressed

# 压缩整个目录
pngresizer dir ./images -o ./compressed

# 递归处理子目录
pngresizer dir ./images -r -o ./compressed

# 高压缩级别，8线程并发
pngresizer batch *.png --level high --workers 8
```

### 查看文件信息

```bash
pngresizer info image.png
```

### 压缩级别说明

| 级别 | 描述 | 压缩率 | 速度 |
|------|------|--------|------|
| low | 快速压缩 | 较低 | 最快 |
| medium | 平衡模式 | 中等 | 中等 |
| high | 最大压缩 | 最高 | 较慢 |

### 命令行选项

#### single 命令

| 选项 | 说明 |
|------|------|
| `-o, --output` | 输出文件路径 |
| `-l, --level` | 压缩级别 (low/medium/high) |
| `--resize WxH` | 调整到指定尺寸 (如: 800x600) |
| `--scale N` | 按比例缩放 (如: 0.5 = 50%) |
| `--preserve-metadata` | 保留PNG元数据 |
| `--log` | 日志文件路径 |

#### batch/dir 命令

| 选项 | 说明 |
|------|------|
| `-o, --output` | 输出目录 |
| `-l, --level` | 压缩级别 |
| `-r, --recursive` | 递归处理子目录 |
| `--overwrite` | 覆盖已存在文件 |
| `-w, --workers` | 并发线程数 |
| `--log` | 日志文件路径 |
| `--summary` | 汇总报告文件 |

## Python API使用

```python
from pathlib import Path
from png_resizer import PNGCompressor, CompressionLevel
from png_resizer.batch import BatchProcessor, ConsoleProgress

# 创建压缩器
compressor = PNGCompressor(
    compression_level=CompressionLevel.HIGH,
    preserve_metadata=False
)

# 压缩单个文件
stats = compressor.compress_file('input.png', 'output.png')
print(f"压缩率: {stats.compression_ratio*100:.1f}%")
print(f"节省: {stats.saved_bytes} 字节")

# 批量处理
processor = BatchProcessor(
    compressor=compressor,
    max_workers=4,
    progress_callback=ConsoleProgress()
)

summary = processor.process_directory(
    input_dir='./images',
    output_dir='./compressed',
    recursive=True
)

print(f"总节省: {summary.total_saved} 字节")
```

## 输出示例

```
[1/5] 处理: image1.png
  ✓ 完成: 65.2% - 节省 245.3 KB
[2/5] 处理: image2.png
  ✓ 完成: 72.1% - 节省 512.8 KB
...

==================================================
批量处理汇总
==================================================
总文件数: 5
成功: 5
失败: 0
总原始大小: 5.2 MB
总压缩后大小: 3.4 MB
总节省: 1.8 MB (34.6%)
平均压缩率: 65.4%
总处理时间: 2.34秒
==================================================
```

## 技术细节

### 压缩策略

1. **Zlib优化**: 使用不同压缩级别平衡速度与效果
2. **颜色优化**: 检测并优化图像模式（RGB/RGBA/调色板）
3. **Alpha处理**: 智能检测透明通道使用情况
4. **Chunk清理**: 移除非必要的元数据chunk

### 保留的Chunk

- IHDR: 文件头信息
- IDAT: 图像数据
- IEND: 文件结束
- gAMA/cHRM/sRGB: 颜色管理信息
- iCCP: ICC配置文件

### 移除的Chunk

- tEXt/zTXt/iTXt: 文本注释
- tIME: 时间戳
- bKGD: 背景色
- pHYs: 物理像素尺寸

## 开发

```bash
# 安装开发依赖
pip install -e ".[dev]"

# 运行测试
pytest

# 代码格式化
black png_resizer/

# 类型检查
mypy png_resizer/
```

## 许可证

MIT License
