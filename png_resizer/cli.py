"""
PNG Resizer CLI 命令行界面
"""

import sys
from pathlib import Path
from typing import Optional

import click

from .compressor import PNGCompressor, CompressionLevel
from .batch import BatchProcessor, ConsoleProgress, Logger


@click.group()
@click.version_option(version="1.0.0", prog_name="pngresizer")
def main():
    """
    PNG Resizer - 高效的PNG图像压缩工具

    该工具可以：
    - 压缩PNG文件同时保持视觉质量
    - 保留完整的透明度通道
    - 支持批量处理多个文件
    - 提供多种压缩级别
    - 生成详细的压缩报告

    示例:
        pngresizer single image.png -o output.png
        pngresizer batch ./images -o ./compressed
        pngresizer batch *.png --level high
    """
    pass


@main.command()
@click.argument('input', type=click.Path(exists=True))
@click.option('-o', '--output', type=click.Path(), help='输出文件路径（默认覆盖原文件）')
@click.option('-l', '--level', type=click.Choice(['low', 'medium', 'high'], case_sensitive=False),
              default='medium', help='压缩级别: low(快速), medium(平衡), high(最大压缩)')
@click.option('--preserve-metadata', is_flag=True, help='保留PNG元数据chunk')
@click.option('--resize', type=str, help='调整到指定尺寸，格式: WIDTHxHEIGHT (如: 800x600)')
@click.option('--scale', type=float, help='按比例缩放 (如: 0.5 表示缩小到50%)')
@click.option('--log', type=click.Path(), help='日志文件路径')
def single(input: str, output: Optional[str], level: str, preserve_metadata: bool,
           resize: Optional[str], scale: Optional[float], log: Optional[str]):
    """
    压缩单个PNG文件

    示例:
        pngresizer single image.png -o compressed.png
        pngresizer single image.png --level high
        pngresizer single image.png --resize 800x600
        pngresizer single image.png --scale 0.5
    """
    # 初始化日志
    logger = Logger(log) if log else None

    # 解析压缩级别
    level_map = {
        'low': CompressionLevel.LOW,
        'medium': CompressionLevel.MEDIUM,
        'high': CompressionLevel.HIGH,
    }
    compression_level = level_map[level]

    # 解析尺寸参数
    resize_to = None
    if resize:
        try:
            parts = resize.lower().split('x')
            if len(parts) != 2:
                raise ValueError()
            resize_to = (int(parts[0]), int(parts[1]))
        except ValueError:
            click.echo(f"错误: --resize 格式应为 WIDTHxHEIGHT (如: 800x600)", err=True)
            sys.exit(1)

    if resize and scale:
        click.echo("错误: --resize 和 --scale 不能同时使用", err=True)
        sys.exit(1)

    # 创建压缩器
    compressor = PNGCompressor(
        compression_level=compression_level,
        preserve_metadata=preserve_metadata,
        resize_to=resize_to,
        scale=scale
    )

    try:
        click.echo(f"正在处理: {input}")

        if logger:
            logger.log(f"开始处理文件: {input}")
            logger.log(f"压缩级别: {level}")
            logger.log(f"保留元数据: {preserve_metadata}")
            if resize_to:
                logger.log(f"调整尺寸: {resize_to[0]}x{resize_to[1]}")
            if scale:
                logger.log(f"缩放比例: {scale}")

        # 执行压缩
        stats = compressor.compress_file(input, output)

        # 显示结果
        click.echo("\n完成!")
        click.echo(str(stats))

        # 显示输出路径
        output_path = output or input
        click.echo(f"\n输出文件: {output_path}")

        if logger:
            logger.log(f"处理成功: {input}")
            logger.log(f"原始大小: {stats.original_size}")
            logger.log(f"压缩后大小: {stats.compressed_size}")
            logger.log(f"压缩率: {stats.compression_ratio*100:.1f}%")
            logger.log(f"节省: {stats.saved_bytes} 字节")
            logger.log(f"处理时间: {stats.processing_time:.2f} 秒")
            if stats.original_dimensions and stats.new_dimensions:
                logger.log(f"尺寸: {stats.original_dimensions} -> {stats.new_dimensions}")

    except FileNotFoundError as e:
        click.echo(f"错误: {e}", err=True)
        sys.exit(1)
    except ValueError as e:
        click.echo(f"错误: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"未知错误: {e}", err=True)
        sys.exit(1)


@main.command()
@click.argument('inputs', nargs=-1, type=click.Path(exists=True))
@click.option('-o', '--output', type=click.Path(), help='输出目录（默认覆盖原文件）')
@click.option('-l', '--level', type=click.Choice(['low', 'medium', 'high'], case_sensitive=False),
              default='medium', help='压缩级别')
@click.option('--preserve-metadata', is_flag=True, help='保留PNG元数据chunk')
@click.option('--recursive', '-r', is_flag=True, help='递归处理子目录')
@click.option('--overwrite', is_flag=True, help='覆盖已存在的输出文件')
@click.option('--workers', '-w', type=int, default=4, help='并发工作线程数（默认4）')
@click.option('--log', type=click.Path(), help='日志文件路径')
@click.option('--summary', type=click.Path(), help='保存汇总报告到文件')
def batch(inputs, output: Optional[str], level: str, preserve_metadata: bool,
          recursive: bool, overwrite: bool, workers: int, log: Optional[str], summary: Optional[str]):
    """
    批量压缩PNG文件

    可以接受多个文件或目录作为输入。

    示例:
        # 压缩当前目录的所有PNG
        pngresizer batch *.png

        # 压缩整个目录
        pngresizer batch ./images -o ./compressed

        # 递归压缩
        pngresizer batch ./images -r -o ./compressed

        # 高压缩级别
        pngresizer batch *.png --level high
    """
    if not inputs:
        click.echo("错误: 需要指定至少一个输入文件或目录", err=True)
        sys.exit(1)

    # 初始化
    logger = Logger(log) if log else None

    level_map = {
        'low': CompressionLevel.LOW,
        'medium': CompressionLevel.MEDIUM,
        'high': CompressionLevel.HIGH,
    }
    compression_level = level_map[level]

    compressor = PNGCompressor(
        compression_level=compression_level,
        preserve_metadata=preserve_metadata
    )

    # 收集所有文件
    file_paths = []
    for input_path in inputs:
        path = Path(input_path)
        if path.is_file():
            if path.suffix.lower() == '.png':
                file_paths.append(path)
            else:
                click.echo(f"警告: 跳过非PNG文件: {path}")
        elif path.is_dir():
            if recursive:
                file_paths.extend(path.rglob('*.png'))
            else:
                file_paths.extend(path.glob('*.png'))

    if not file_paths:
        click.echo("错误: 没有找到PNG文件", err=True)
        sys.exit(1)

    click.echo(f"找到 {len(file_paths)} 个PNG文件\n")

    if logger:
        logger.log(f"批量处理开始: {len(file_paths)} 个文件")
        logger.log(f"压缩级别: {level}")
        logger.log(f"输出目录: {output or '原位覆盖'}")

    # 创建批量处理器
    progress = ConsoleProgress()
    processor = BatchProcessor(
        compressor=compressor,
        max_workers=workers,
        progress_callback=progress
    )

    try:
        # 执行批量处理
        batch_summary = processor.process_files(
            file_paths=file_paths,
            output_dir=output,
            overwrite=overwrite
        )

        # 保存汇总报告
        if summary:
            summary_path = Path(summary)
            summary_path.parent.mkdir(parents=True, exist_ok=True)
            with open(summary_path, 'w', encoding='utf-8') as f:
                f.write(str(batch_summary))
                f.write("\n\n详细结果:\n")
                for result in batch_summary.results:
                    if result.success:
                        f.write(f"\n{result.file_path}:\n")
                        f.write(str(result.stats))
                    else:
                        f.write(f"\n{result.file_path}: 失败 - {result.error}\n")
            click.echo(f"\n汇总报告已保存到: {summary}")

        if logger:
            logger.log_batch_summary(batch_summary)

        # 返回适当的退出码
        if batch_summary.failed > 0:
            sys.exit(1)

    except Exception as e:
        click.echo(f"错误: {e}", err=True)
        if logger:
            logger.log(f"处理失败: {e}")
        sys.exit(1)


@main.command()
@click.argument('directory', type=click.Path(exists=True))
@click.option('-o', '--output', type=click.Path(), help='输出目录')
@click.option('-l', '--level', type=click.Choice(['low', 'medium', 'high'], case_sensitive=False),
              default='medium', help='压缩级别')
@click.option('--recursive', '-r', is_flag=True, help='递归处理子目录')
@click.option('--overwrite', is_flag=True, help='覆盖已存在的输出文件')
@click.option('--workers', '-w', type=int, default=4, help='并发工作线程数')
def dir(directory: str, output: Optional[str], level: str, recursive: bool,
         overwrite: bool, workers: int):
    """
    压缩指定目录中的所有PNG文件

    这是 batch 命令的快捷方式。

    示例:
        pngresizer dir ./images -o ./compressed
        pngresizer dir ./images -r --level high
    """
    ctx = click.get_current_context()
    ctx.invoke(
        batch,
        inputs=[directory],
        output=output,
        level=level,
        recursive=recursive,
        overwrite=overwrite,
        workers=workers
    )


@main.command()
@click.argument('file', type=click.Path(exists=True))
def info(file: str):
    """
    显示PNG文件的详细信息

    示例:
        pngresizer info image.png
    """
    try:
        from PIL import Image

        file_path = Path(file)
        if not file_path.is_file():
            click.echo(f"错误: 不是有效的文件: {file}", err=True)
            sys.exit(1)

        with Image.open(file_path) as img:
            click.echo(f"\n文件信息: {file}\n")
            click.echo(f"{'='*40}")
            click.echo(f"格式: {img.format}")
            click.echo(f"模式: {img.mode}")
            click.echo(f"尺寸: {img.size[0]} x {img.size[1]}")
            click.echo(f"文件大小: {file_path.stat().st_size:,} 字节")

            if img.mode in ('RGBA', 'LA', 'P'):
                if 'transparency' in img.info:
                    click.echo(f"透明度: 是")

            if img.info.get('dpi'):
                click.echo(f"DPI: {img.info['dpi']}")

            click.echo(f"{'='*40}\n")

            # 显示chunk信息
            with open(file_path, 'rb') as f:
                data = f.read()
                if data.startswith(b'\x89PNG\r\n\x1a\n'):
                    chunks = _parse_chunks(data)
                    click.echo(f"PNG Chunks ({len(chunks)}):")
                    for chunk in chunks:
                        chunk_type = chunk['type'].decode('ascii', errors='ignore')
                        click.echo(f"  - {chunk_type} ({chunk['length']} 字节)")

    except Exception as e:
        click.echo(f"错误: {e}", err=True)
        sys.exit(1)


def _parse_chunks(data: bytes) -> list:
    """解析PNG chunks"""
    import struct
    chunks = []
    offset = 8

    while offset < len(data):
        if offset + 8 > len(data):
            break

        length = struct.unpack('>I', data[offset:offset+4])[0]
        chunk_type = data[offset+4:offset+8]

        chunks.append({
            'type': chunk_type,
            'length': length
        })

        offset += 12 + length

    return chunks


if __name__ == '__main__':
    main()
