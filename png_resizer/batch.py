"""
批量处理模块
支持多文件并发处理和进度跟踪
"""

import os
import time
from pathlib import Path
from typing import List, Optional, Callable, Dict, Any
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

from .compressor import PNGCompressor, CompressionLevel, CompressionStats


@dataclass
class BatchResult:
    """批量处理结果"""
    file_path: str
    success: bool
    stats: Optional[CompressionStats] = None
    error: Optional[str] = None


@dataclass
class BatchSummary:
    """批量处理汇总"""
    total_files: int
    successful: int
    failed: int
    total_original_size: int = 0
    total_compressed_size: int = 0
    total_saved: int = 0
    total_time: float = 0
    results: List[BatchResult] = field(default_factory=list)

    def __str__(self) -> str:
        avg_ratio = (
            self.total_compressed_size / self.total_original_size
            if self.total_original_size > 0 else 1.0
        )
        saved_pct = (
            (self.total_saved / self.total_original_size * 100)
            if self.total_original_size > 0 else 0
        )

        return (
            f"\n{'='*50}\n"
            f"批量处理汇总\n"
            f"{'='*50}\n"
            f"总文件数: {self.total_files}\n"
            f"成功: {self.successful}\n"
            f"失败: {self.failed}\n"
            f"总原始大小: {self._format_size(self.total_original_size)}\n"
            f"总压缩后大小: {self._format_size(self.total_compressed_size)}\n"
            f"总节省: {self._format_size(self.total_saved)} ({saved_pct:.1f}%)\n"
            f"平均压缩率: {avg_ratio*100:.1f}%\n"
            f"总处理时间: {self.total_time:.2f}秒\n"
            f"{'='*50}\n"
        )

    @staticmethod
    def _format_size(size: int) -> str:
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"


class ProgressCallback:
    """进度回调基类"""

    def on_start(self, total: int):
        """处理开始"""
        pass

    def on_file_start(self, file_path: str, index: int, total: int):
        """文件处理开始"""
        pass

    def on_file_complete(self, file_path: str, stats: CompressionStats):
        """文件处理完成"""
        pass

    def on_file_error(self, file_path: str, error: str):
        """文件处理错误"""
        pass

    def on_complete(self, summary: BatchSummary):
        """处理完成"""
        pass


class ConsoleProgress(ProgressCallback):
    """控制台进度显示"""

    def __init__(self):
        self._lock = threading.Lock()
        self._current = 0

    def on_start(self, total: int):
        print(f"开始处理 {total} 个文件...")

    def on_file_start(self, file_path: str, index: int, total: int):
        with self._lock:
            self._current = index
            print(f"[{index}/{total}] 处理: {Path(file_path).name}")

    def on_file_complete(self, file_path: str, stats: CompressionStats):
        with self._lock:
            ratio = stats.compression_ratio * 100
            print(f"  ✓ 完成: {ratio:.1f}% - 节省 {self._format_size(stats.saved_bytes)}")

    def on_file_error(self, file_path: str, error: str):
        with self._lock:
            print(f"  ✗ 失败: {error}")

    def on_complete(self, summary: BatchSummary):
        print(summary)

    @staticmethod
    def _format_size(size: int) -> str:
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"


class BatchProcessor:
    """
    批量PNG处理器

    支持多线程处理和进度跟踪
    """

    def __init__(
        self,
        compressor: PNGCompressor,
        max_workers: int = 4,
        progress_callback: Optional[ProgressCallback] = None
    ):
        """
        初始化批量处理器

        Args:
            compressor: PNG压缩器实例
            max_workers: 最大并发工作线程数
            progress_callback: 进度回调
        """
        self.compressor = compressor
        self.max_workers = max_workers
        self.progress_callback = progress_callback or ProgressCallback()
        self._lock = threading.Lock()

    def process_files(
        self,
        file_paths: List[str | Path],
        output_dir: Optional[str | Path] = None,
        overwrite: bool = False
    ) -> BatchSummary:
        """
        批量处理文件

        Args:
            file_paths: 输入文件路径列表
            output_dir: 输出目录，如果为None则覆盖原文件
            overwrite: 是否覆盖已存在的输出文件

        Returns:
            BatchSummary: 批量处理汇总
        """
        start_time = time.time()
        results: List[BatchResult] = []

        # 验证输出目录
        if output_dir:
            output_dir = Path(output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)

        self.progress_callback.on_start(len(file_paths))

        # 处理文件
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # 提交所有任务
            future_to_file = {}
            for i, file_path in enumerate(file_paths, 1):
                future = executor.submit(
                    self._process_single_file,
                    file_path,
                    output_dir,
                    overwrite,
                    i,
                    len(file_paths)
                )
                future_to_file[future] = file_path

            # 收集结果
            for future in as_completed(future_to_file):
                result = future.result()
                results.append(result)

                if result.success:
                    self.progress_callback.on_file_complete(
                        result.file_path,
                        result.stats
                    )
                else:
                    self.progress_callback.on_file_error(
                        result.file_path,
                        result.error or "未知错误"
                    )

        # 构建汇总
        summary = self._build_summary(results, time.time() - start_time)
        self.progress_callback.on_complete(summary)

        return summary

    def process_directory(
        self,
        input_dir: str | Path,
        output_dir: Optional[str | Path] = None,
        recursive: bool = False,
        pattern: str = "*.png",
        overwrite: bool = False
    ) -> BatchSummary:
        """
        处理目录中的所有PNG文件

        Args:
            input_dir: 输入目录
            output_dir: 输出目录
            recursive: 是否递归处理子目录
            pattern: 文件匹配模式
            overwrite: 是否覆盖已存在的文件

        Returns:
            BatchSummary: 批量处理汇总
        """
        input_dir = Path(input_dir)
        if not input_dir.is_dir():
            raise NotADirectoryError(f"不是有效的目录: {input_dir}")

        # 收集文件
        file_paths = []
        if recursive:
            file_paths = list(input_dir.rglob(pattern))
        else:
            file_paths = list(input_dir.glob(pattern))

        if not file_paths:
            print(f"警告: 在 {input_dir} 中没有找到匹配的PNG文件")
            return BatchSummary(
                total_files=0,
                successful=0,
                failed=0
            )

        print(f"找到 {len(file_paths)} 个PNG文件")

        return self.process_files(file_paths, output_dir, overwrite)

    def _process_single_file(
        self,
        input_path: str | Path,
        output_dir: Optional[Path],
        overwrite: bool,
        index: int,
        total: int
    ) -> BatchResult:
        """
        处理单个文件

        Args:
            input_path: 输入文件路径
            output_dir: 输出目录
            overwrite: 是否覆盖
            index: 当前索引
            total: 总数

        Returns:
            BatchResult: 处理结果
        """
        input_path = Path(input_path)

        self.progress_callback.on_file_start(str(input_path), index, total)

        try:
            # 确定输出路径
            if output_dir:
                # 保持目录结构
                relative_path = input_path.name
                output_path = output_dir / relative_path
            else:
                output_path = input_path

            # 检查是否覆盖
            if not overwrite and output_path != input_path and output_path.exists():
                return BatchResult(
                    file_path=str(input_path),
                    success=False,
                    error="输出文件已存在（使用 --overwrite 覆盖）"
                )

            # 压缩文件
            stats = self.compressor.compress_file(input_path, output_path)

            return BatchResult(
                file_path=str(input_path),
                success=True,
                stats=stats
            )

        except Exception as e:
            return BatchResult(
                file_path=str(input_path),
                success=False,
                error=str(e)
            )

    def _build_summary(
        self,
        results: List[BatchResult],
        total_time: float
    ) -> BatchSummary:
        """
        构建处理汇总

        Args:
            results: 处理结果列表
            total_time: 总处理时间

        Returns:
            BatchSummary: 汇总信息
        """
        total = len(results)
        successful = sum(1 for r in results if r.success)
        failed = total - successful

        total_original = sum(r.stats.original_size for r in results if r.stats)
        total_compressed = sum(r.stats.compressed_size for r in results if r.stats)
        total_saved = sum(r.stats.saved_bytes for r in results if r.stats)

        return BatchSummary(
            total_files=total,
            successful=successful,
            failed=failed,
            total_original_size=total_original,
            total_compressed_size=total_compressed,
            total_saved=total_saved,
            total_time=total_time,
            results=results
        )


class Logger:
    """
    日志记录器
    """

    def __init__(self, log_file: Optional[str | Path] = None):
        """
        初始化日志记录器

        Args:
            log_file: 日志文件路径
        """
        self.log_file = Path(log_file) if log_file else None
        self._entries: List[str] = []

    def log(self, message: str) -> None:
        """
        记录日志

        Args:
            message: 日志消息
        """
        import datetime
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        entry = f"[{timestamp}] {message}"
        self._entries.append(entry)

        if self.log_file:
            with open(self.log_file, 'a', encoding='utf-8') as f:
                f.write(entry + '\n')

    def log_batch_summary(self, summary: BatchSummary) -> None:
        """
        记录批量处理汇总

        Args:
            summary: 批量处理汇总
        """
        self.log(f"批量处理完成 - 成功: {summary.successful}, 失败: {summary.failed}")
        self.log(f"总原始大小: {summary.total_original_size} 字节")
        self.log(f"总压缩大小: {summary.total_compressed_size} 字节")
        self.log(f"节省空间: {summary.total_saved} 字节")
        self.log(f"处理时间: {summary.total_time:.2f} 秒")

    def get_entries(self) -> List[str]:
        """获取所有日志条目"""
        return self._entries.copy()
