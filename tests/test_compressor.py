"""
PNG压缩器测试
"""

import io
import pytest
from pathlib import Path
from PIL import Image

from png_resizer.compressor import (
    PNGCompressor,
    CompressionLevel,
    CompressionStats
)


class TestCompressionLevel:
    """压缩级别测试"""

    def test_enum_values(self):
        """测试压缩级别枚举值"""
        assert CompressionLevel.LOW.value == 1
        assert CompressionLevel.MEDIUM.value == 2
        assert CompressionLevel.HIGH.value == 3


class TestCompressionStats:
    """压缩统计测试"""

    def test_stats_creation(self):
        """测试统计数据创建"""
        stats = CompressionStats(
            original_size=1000,
            compressed_size=700,
            compression_ratio=0.7,
            saved_bytes=300,
            processing_time=1.5
        )
        assert stats.original_size == 1000
        assert stats.compressed_size == 700
        assert stats.saved_bytes == 300

    def test_stats_string_format(self):
        """测试统计字符串格式化"""
        stats = CompressionStats(
            original_size=1024,
            compressed_size=512,
            compression_ratio=0.5,
            saved_bytes=512,
            processing_time=1.0
        )
        result = str(stats)
        assert "1024.0 B" in result or "1.0 KB" in result


class TestPNGCompressor:
    """PNG压缩器测试"""

    @pytest.fixture
    def compressor(self):
        """创建压缩器实例"""
        return PNGCompressor(
            compression_level=CompressionLevel.MEDIUM,
            preserve_metadata=False
        )

    @pytest.fixture
    def sample_png(self, tmp_path):
        """创建测试用的PNG文件"""
        # 创建一个简单的RGBA图像
        img = Image.new('RGBA', (100, 100), (255, 0, 0, 128))

        # 添加一些渐变
        pixels = img.load()
        for y in range(100):
            for x in range(100):
                alpha = int(255 * (x + y) / 200)
                pixels[x, y] = (255, 0, 0, alpha)

        file_path = tmp_path / "test.png"
        img.save(file_path, 'PNG')
        return file_path

    def test_compressor_initialization(self):
        """测试压缩器初始化"""
        compressor = PNGCompressor(
            compression_level=CompressionLevel.HIGH,
            preserve_metadata=True,
            optimize_alpha=True
        )
        assert compressor.compression_level == CompressionLevel.HIGH
        assert compressor.preserve_metadata is True
        assert compressor.optimize_alpha is True

    def test_compress_file(self, compressor, sample_png, tmp_path):
        """测试文件压缩"""
        output_path = tmp_path / "output.png"

        stats = compressor.compress_file(sample_png, output_path)

        assert isinstance(stats, CompressionStats)
        assert stats.original_size > 0
        assert stats.compressed_size > 0
        assert output_path.exists()

        # 验证压缩后的图像有效
        with Image.open(output_path) as img:
            assert img.mode in ('RGB', 'RGBA', 'RGBX')
            assert img.size == (100, 100)

    def test_compress_file_overwrite(self, compressor, sample_png):
        """测试覆盖原文件"""
        original_size = sample_png.stat().st_size

        stats = compressor.compress_file(sample_png)  # 无输出路径，覆盖原文件

        assert stats.compressed_size <= original_size

    def test_compress_nonexistent_file(self, compressor):
        """测试压缩不存在的文件"""
        with pytest.raises(FileNotFoundError):
            compressor.compress_file("/nonexistent/file.png")

    def test_compress_invalid_file(self, compressor, tmp_path):
        """测试压缩无效的PNG文件"""
        invalid_file = tmp_path / "invalid.png"
        invalid_file.write_text("not a png file")

        with pytest.raises(ValueError):
            compressor.compress_file(invalid_file)

    def test_compress_bytes(self, compressor):
        """测试压缩字节数据"""
        # 创建PNG字节数据
        img = Image.new('RGBA', (50, 50), (0, 255, 0, 255))
        buffer = io.BytesIO()
        img.save(buffer, 'PNG')
        png_data = buffer.getvalue()

        compressed = compressor.compress_bytes(png_data)

        assert isinstance(compressed, bytes)
        assert len(compressed) > 0
        assert len(compressed) < len(png_data) * 1.1  # 允许轻微增加

    def test_compress_invalid_bytes(self, compressor):
        """测试压缩无效字节数据"""
        with pytest.raises(ValueError):
            compressor.compress_bytes(b"not png data")

    def test_transparency_preservation(self, compressor, tmp_path):
        """测试透明度保留"""
        # 创建带透明通道的图像
        img = Image.new('RGBA', (50, 50), (255, 0, 0, 128))
        input_path = tmp_path / "input.png"
        img.save(input_path, 'PNG')

        output_path = tmp_path / "output.png"
        compressor.compress_file(input_path, output_path)

        # 验证透明度保留
        with Image.open(output_path) as result:
            # 检查图像是否支持透明度
            if result.mode == 'RGBA':
                # 采样一些像素验证透明通道存在
                pixel = result.getpixel((25, 25))
                assert len(pixel) == 4
                # alpha值应该接近原始值
                assert 100 < pixel[3] <= 255

    def test_compression_levels(self, sample_png, tmp_path):
        """测试不同压缩级别的效果"""
        results = {}

        for level in [CompressionLevel.LOW, CompressionLevel.MEDIUM, CompressionLevel.HIGH]:
            compressor = PNGCompressor(compression_level=level)
            output = tmp_path / f"output_{level.value}.png"
            stats = compressor.compress_file(sample_png, output)
            results[level] = stats

        # 高压缩级别通常产生更小的文件
        assert results[CompressionLevel.HIGH].compressed_size <= results[CompressionLevel.LOW].compressed_size + 100


class TestPNGOptimizer:
    """PNG优化器测试"""

    def test_optimizer_creation(self):
        """测试优化器创建"""
        from png_resizer.compressor import PNGOptimizer

        compressor = PNGCompressor()
        optimizer = PNGOptimizer(compressor)
        assert optimizer.compressor == compressor


class TestChunkParsing:
    """Chunk解析测试"""

    def test_chunk_parsing(self):
        """测试PNG chunk解析"""
        # 创建一个简单的PNG
        img = Image.new('RGB', (10, 10), (255, 0, 0))
        buffer = io.BytesIO()
        img.save(buffer, 'PNG')
        png_data = buffer.getvalue()

        compressor = PNGCompressor()
        chunks = compressor._parse_chunks(png_data)

        # 验证基本chunk存在
        chunk_types = [c['type'] for c in chunks]
        assert b'IHDR' in chunk_types
        assert b'IDAT' in chunk_types
        assert b'IEND' in chunk_types

    def test_invalid_png_detection(self):
        """测试无效PNG检测"""
        compressor = PNGCompressor()

        assert not compressor._is_valid_png(b"not a png")
        assert not compressor._is_valid_png(b"")
        assert compressor._is_valid_png(b'\x89PNG\r\n\x1a\n' + b'\x00' * 100)
