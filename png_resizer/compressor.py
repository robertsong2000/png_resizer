"""
PNG压缩核心模块
提供高效的PNG图像压缩功能，支持透明度通道保留
"""

import os
import io
import struct
import zlib
from enum import Enum
from dataclasses import dataclass
from typing import Optional, Tuple, List, Dict, Any
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    Image = None


class CompressionLevel(Enum):
    """压缩级别枚举"""
    LOW = 1      # 快速压缩，较低压缩率
    MEDIUM = 2   # 平衡速度和压缩率
    HIGH = 3     # 最大压缩率，较慢速度


@dataclass
class CompressionStats:
    """压缩统计数据"""
    original_size: int
    compressed_size: int
    compression_ratio: float
    saved_bytes: int
    processing_time: float
    original_dimensions: Optional[Tuple[int, int]] = None
    new_dimensions: Optional[Tuple[int, int]] = None

    def __str__(self) -> str:
        ratio_pct = self.compression_ratio * 100
        result = (
            f"原始大小: {self._format_size(self.original_size)}\n"
            f"压缩后大小: {self._format_size(self.compressed_size)}\n"
            f"压缩率: {ratio_pct:.1f}%\n"
            f"节省: {self._format_size(self.saved_bytes)}\n"
            f"处理时间: {self.processing_time:.2f}秒"
        )
        if self.original_dimensions and self.new_dimensions:
            orig_w, orig_h = self.original_dimensions
            new_w, new_h = self.new_dimensions
            result += f"\n尺寸: {orig_w}x{orig_h} -> {new_w}x{new_h}"
        return result

    @staticmethod
    def _format_size(size: int) -> str:
        """格式化文件大小显示"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"


class PNGCompressor:
    """
    PNG压缩器

    支持多种压缩策略：
    - 优化zlib压缩级别
    - 移除不必要的元数据（chunk）
    - 优化颜色深度和调色板
    - 保留完整的透明度通道
    """

    # PNG chunk类型定义
    CRITICAL_CHUNKS = {b'IHDR', b'IDAT', b'IEND'}
    ANCILLARY_CHUNKS = {
        b'PLTE', b'IHDR', b'IEND', b'tRNS', b'gAMA', b'cHRM',
        b'sRGB', b'iCCP', b'tEXt', b'zTXt', b' iTXt', b'bKGD',
        b'hIST', b'pHYs', b'sPLT', b'tIME'
    }

    # 保留的辅助chunk（对显示有影响）
    PRESERVE_CHUNKS = {b'gAMA', b'cHRM', b'sRGB', b'iCCP', b'sBIT'}

    def __init__(
        self,
        compression_level: CompressionLevel = CompressionLevel.MEDIUM,
        preserve_metadata: bool = False,
        optimize_alpha: bool = True,
        resize_to: Optional[Tuple[int, int]] = None,
        scale: Optional[float] = None
    ):
        """
        初始化压缩器

        Args:
            compression_level: 压缩级别（LOW/MEDIUM/HIGH）
            preserve_metadata: 是否保留元数据chunk
            optimize_alpha: 是否优化alpha通道
            resize_to: 调整到指定尺寸 (width, height)
            scale: 按比例缩放 (0.5 表示缩小到50%)
        """
        if Image is None:
            raise ImportError("需要安装 Pillow 库: pip install Pillow")

        self.compression_level = compression_level
        self.preserve_metadata = preserve_metadata
        self.optimize_alpha = optimize_alpha
        self.resize_to = resize_to
        self.scale = scale
        self._level_to_zlib = {
            CompressionLevel.LOW: 6,
            CompressionLevel.MEDIUM: 8,
            CompressionLevel.HIGH: 9,
        }

    def compress_file(
        self,
        input_path: str | Path,
        output_path: Optional[str | Path] = None
    ) -> CompressionStats:
        """
        压缩单个PNG文件

        Args:
            input_path: 输入文件路径
            output_path: 输出文件路径，如果为None则覆盖原文件

        Returns:
            CompressionStats: 压缩统计数据

        Raises:
            FileNotFoundError: 输入文件不存在
            ValueError: 文件不是有效的PNG格式
        """
        import time
        start_time = time.time()

        input_path = Path(input_path)
        if not input_path.exists():
            raise FileNotFoundError(f"文件不存在: {input_path}")

        original_size = input_path.stat().st_size

        # 读取并验证PNG文件
        with open(input_path, 'rb') as f:
            png_data = f.read()

        if not self._is_valid_png(png_data):
            raise ValueError(f"不是有效的PNG文件: {input_path}")

        # 获取原始尺寸
        with Image.open(input_path) as img:
            original_dimensions = img.size

        # 使用PIL优化压缩
        compressed_data, new_dimensions = self._compress_with_pil(input_path)

        # 如果保留元数据，尝试应用原始元数据
        if self.preserve_metadata:
            compressed_data = self._merge_metadata(png_data, compressed_data)

        # 确定输出路径
        if output_path is None:
            output_path = input_path
        else:
            output_path = Path(output_path)

        # 写入压缩后的数据
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'wb') as f:
            f.write(compressed_data)

        compressed_size = len(compressed_data)
        processing_time = time.time() - start_time

        # 确保压缩确实有效
        if compressed_size >= original_size:
            # 如果压缩后更大，使用原始数据
            with open(output_path, 'wb') as f:
                f.write(png_data)
            compressed_size = original_size
            new_dimensions = original_dimensions

        return CompressionStats(
            original_size=original_size,
            compressed_size=compressed_size,
            compression_ratio=compressed_size / original_size if original_size > 0 else 1.0,
            saved_bytes=original_size - compressed_size,
            processing_time=processing_time,
            original_dimensions=original_dimensions,
            new_dimensions=new_dimensions
        )

    def compress_bytes(self, png_data: bytes) -> bytes:
        """
        压缩PNG字节数据

        Args:
            png_data: PNG格式的字节数据

        Returns:
            压缩后的PNG数据
        """
        if not self._is_valid_png(png_data):
            raise ValueError("不是有效的PNG数据")

        # 加载到PIL
        with Image.open(io.BytesIO(png_data)) as img:
            output = io.BytesIO()
            save_params = self._get_save_params(img)
            img.save(output, format='PNG', **save_params)
            return output.getvalue()

    def _compress_with_pil(self, input_path: Path) -> Tuple[bytes, Tuple[int, int]]:
        """
        使用PIL进行压缩

        Args:
            input_path: 输入文件路径

        Returns:
            (压缩后的PNG数据, 新尺寸)
        """
        with Image.open(input_path) as img:
            original_size = img.size

            # 确保图像模式正确处理透明度
            img = self._ensure_transparency(img)

            # 应用尺寸调整
            if self.resize_to:
                img = img.resize(self.resize_to, Image.Resampling.LANCZOS)
            elif self.scale:
                new_width = int(original_size[0] * self.scale)
                new_height = int(original_size[1] * self.scale)
                img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)

            output = io.BytesIO()
            save_params = self._get_save_params(img)

            img.save(output, format='PNG', **save_params)
            return output.getvalue(), img.size

    def _ensure_transparency(self, img: 'Image.Image') -> 'Image.Image':
        """
        确保图像正确处理透明度

        Args:
            img: PIL图像对象

        Returns:
            处理后的图像对象
        """
        if self.optimize_alpha and img.mode == 'RGBA':
            # 检查是否真正使用了alpha通道
            alpha = img.split()[-1] if len(img.split()) == 4 else None
            if alpha is not None:
                alpha_extrema = alpha.getextrema()
                # 如果alpha通道全是完全不透明，可以转为RGB
                if alpha_extrema == (255, 255):
                    img = img.convert('RGB')

        # 对于有透明通道的图像，保持RGBA模式
        elif img.mode in ('P', 'LA') and 'transparency' in img.info:
            img = img.convert('RGBA')

        return img

    def _get_save_params(self, img: 'Image.Image') -> Dict[str, Any]:
        """
        获取保存参数

        Args:
            img: PIL图像对象

        Returns:
            保存参数字典
        """
        zlib_level = self._level_to_zlib[self.compression_level]

        params = {
            'compress_level': zlib_level,
            'optimize': True,
        }

        # 对于调色板图像，优化颜色数量
        if img.mode == 'P':
            params['bits'] = 8

        return params

    def _is_valid_png(self, data: bytes) -> bool:
        """
        验证PNG签名

        Args:
            data: 文件数据

        Returns:
            是否为有效的PNG文件
        """
        return data.startswith(b'\x89PNG\r\n\x1a\n')

    def _merge_metadata(self, original_data: bytes, compressed_data: bytes) -> bytes:
        """
        将原始文件的元数据合并到压缩数据中

        Args:
            original_data: 原始PNG数据
            compressed_data: 压缩后的PNG数据

        Returns:
            合并了元数据的PNG数据
        """
        try:
            original_chunks = self._parse_chunks(original_data)
            compressed_chunks = self._parse_chunks(compressed_data)

            # 提取要保留的元数据chunk
            metadata_chunks = []
            for chunk in original_chunks:
                chunk_type = chunk['type']
                if chunk_type in self.PRESERVE_CHUNKS:
                    # 检查压缩数据中是否已有
                    compressed_has_it = any(
                        c['type'] == chunk_type for c in compressed_chunks
                    )
                    if not compressed_has_it:
                        metadata_chunks.append(chunk)

            if not metadata_chunks:
                return compressed_data

            # 重新构建PNG：签名 + IHDR + 元数据 + IDAT + IEND
            result = io.BytesIO()

            # PNG签名
            result.write(b'\x89PNG\r\n\x1a\n')

            # 从压缩数据中获取IHDR
            for chunk in compressed_chunks:
                if chunk['type'] == b'IHDR':
                    self._write_chunk(result, chunk)
                    break

            # 添加元数据chunk
            for chunk in metadata_chunks:
                self._write_chunk(result, chunk)

            # 添加其他chunk（除了IHDR）
            for chunk in compressed_chunks:
                if chunk['type'] != b'IHDR':
                    self._write_chunk(result, chunk)

            return result.getvalue()
        except Exception:
            # 如果合并失败，返回压缩数据
            return compressed_data

    def _parse_chunks(self, data: bytes) -> List[Dict[str, Any]]:
        """
        解析PNG chunk结构

        Args:
            data: PNG数据

        Returns:
            chunk列表
        """
        chunks = []
        offset = 8  # 跳过PNG签名

        while offset < len(data):
            if offset + 8 > len(data):
                break

            length = struct.unpack('>I', data[offset:offset+4])[0]
            chunk_type = data[offset+4:offset+8]
            chunk_data = data[offset+8:offset+8+length]
            crc = struct.unpack('>I', data[offset+8+length:offset+12+length])[0]

            chunks.append({
                'type': chunk_type,
                'data': chunk_data,
                'crc': crc,
                'length': length
            })

            offset += 12 + length

        return chunks

    def _write_chunk(self, output: io.BytesIO, chunk: Dict[str, Any]) -> None:
        """
        写入PNG chunk

        Args:
            output: 输出缓冲区
            chunk: chunk数据
        """
        output.write(struct.pack('>I', chunk['length']))
        output.write(chunk['type'])
        output.write(chunk['data'])

        # 计算CRC
        crc_data = chunk['type'] + chunk['data']
        crc = zlib.crc32(crc_data) & 0xffffffff
        output.write(struct.pack('>I', crc))


class PNGOptimizer:
    """
    PNG优化器 - 提供额外的优化策略
    """

    def __init__(self, compressor: PNGCompressor):
        """
        初始化优化器

        Args:
            compressor: 底层压缩器实例
        """
        self.compressor = compressor

    def optimize_color_depth(self, img: 'Image.Image') -> 'Image.Image':
        """
        优化颜色深度

        Args:
            img: PIL图像对象

        Returns:
            优化后的图像
        """
        # 对于灰度图像，检查是否可以使用更少的位数
        if img.mode == 'L':
            colors = img.getcolors(maxcolors=256)
            if colors:
                max_val = max(color[1][0] for color in colors)
                if max_val <= 15:
                    # 可以使用4位深度
                    pass
                elif max_val <= 255:
                    # 8位深度已经足够
                    pass

        return img

    def try_palette_conversion(self, img: 'Image.Image') -> 'Image.Image':
        """
        尝试转换为调色板模式以减小文件大小

        Args:
            img: PIL图像对象

        Returns:
            转换后的图像
        """
        # 只对颜色数量少的图像尝试转换
        if img.mode in ('RGB', 'RGBA'):
            try:
                # 计算唯一颜色数量
                colors = img.getcolors(maxcolors=257)
                if colors and len(colors) <= 256:
                    # 可以转换为调色板模式
                    if img.mode == 'RGBA':
                        # 对于RGBA，需要保持透明度
                        return img.quantize(method=Image.Palette.ADAPTIVE)
                    else:
                        return img.quantize()
            except Exception:
                pass

        return img
