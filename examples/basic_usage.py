"""
PNG Resizer 基本使用示例
"""

from pathlib import Path
from png_resizer import PNGCompressor, CompressionLevel
from png_resizer.batch import BatchProcessor, ConsoleProgress, Logger


def single_file_example():
    """单文件压缩示例"""
    print("=== 单文件压缩示例 ===\n")

    compressor = PNGCompressor(
        compression_level=CompressionLevel.MEDIUM,
        preserve_metadata=False
    )

    # 压缩文件
    stats = compressor.compress_file(
        input_path='input.png',
        output_path='output.png'
    )

    print(f"原始大小: {stats.original_size / 1024:.1f} KB")
    print(f"压缩后: {stats.compressed_size / 1024:.1f} KB")
    print(f"压缩率: {stats.compression_ratio * 100:.1f}%")
    print(f"节省: {stats.saved_bytes / 1024:.1f} KB\n")


def batch_processing_example():
    """批量处理示例"""
    print("=== 批量处理示例 ===\n")

    compressor = PNGCompressor(compression_level=CompressionLevel.HIGH)

    processor = BatchProcessor(
        compressor=compressor,
        max_workers=4,
        progress_callback=ConsoleProgress()
    )

    # 处理目录
    summary = processor.process_directory(
        input_dir='./images',
        output_dir='./compressed',
        recursive=True,
        overwrite=False
    )

    print(f"\n总计: {summary.successful} 成功, {summary.failed} 失败")
    print(f"总节省: {summary.total_saved / 1024 / 1024:.1f} MB\n")


def custom_logger_example():
    """自定义日志示例"""
    print("=== 自定义日志示例 ===\n")

    logger = Logger(log_file='compression.log')

    compressor = PNGCompressor(compression_level=CompressionLevel.MEDIUM)

    # 单个文件
    stats = compressor.compress_file('input.png', 'output.png')

    logger.log(f"压缩完成: {stats.compression_ratio * 100:.1f}%")
    logger.log(f"节省: {stats.saved_bytes} 字节")


def compression_comparison():
    """压缩级别对比示例"""
    print("=== 压缩级别对比 ===\n")

    levels = [
        (CompressionLevel.LOW, "低压缩 (快速)"),
        (CompressionLevel.MEDIUM, "中压缩 (平衡)"),
        (CompressionLevel.HIGH, "高压缩 (最大)")
    ]

    results = {}

    for level, name in levels:
        compressor = PNGCompressor(compression_level=level)
        stats = compressor.compress_file('input.png', f'output_{level.value}.png')
        results[name] = stats

        print(f"{name}:")
        print(f"  大小: {stats.compressed_size / 1024:.1f} KB")
        print(f"  压缩率: {stats.compression_ratio * 100:.1f}%")
        print(f"  时间: {stats.processing_time:.2f} 秒\n")


if __name__ == '__main__':
    # 运行示例
    try:
        single_file_example()
        batch_processing_example()
        custom_logger_example()
        compression_comparison()
    except Exception as e:
        print(f"错误: {e}")
        print("\n提示: 确保 input.png 文件存在")
