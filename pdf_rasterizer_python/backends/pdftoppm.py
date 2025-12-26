"""Pdftoppm backend."""

import time
import subprocess
from typing import List
from .base import BaseBackend


class PdfToPpmBackend(BaseBackend):
    """Backend using poppler's pdftoppm."""

    @property
    def name(self) -> str:
        return "pdftoppm"

    @property
    def required_tools(self) -> List[str]:
        return ["pdftoppm"]

    def render_page(self, page_num: int, output_file: str) -> bool:
        # output_file ends with .tif, we need prefix without extension for pdftoppm
        output_prefix = output_file.rsplit(".", 1)[0]
        cmd = [
            "pdftoppm",
            "-r",
            str(self.resolution),
            "-f",
            str(page_num),
            "-l",
            str(page_num),
            "-aa",
            "yes",
            "-aaVector",
            "yes",
            "-gray",
            "-tiff",
            "-tiffcompression",
            "lzw",
            "-singlefile",
            self.input_path,
            output_prefix,
        ]
        
        t0 = time.time()
        success = self._run_cmd(cmd)
        if success:
            self._timelog(page_num, time.time() - t0)
        return success

    def render_batch(self, output_dir: str, output_prefix: str) -> bool:
        """Render all pages in batch."""
        cmd = [
            "pdftoppm",
            "-r",
            str(self.resolution),
            "-aa",
            "yes",
            "-aaVector",
            "yes",
            "-gray",
            "-tiff",
            "-tiffcompression",
            "lzw",
            self.input_path,
            f"{output_dir}/{output_prefix}",
        ]
        t0 = time.time()
        # Batch processing needs more time than single page
        success = self._run_cmd(cmd, timeout=300)
        if success:
            self._timelog(0, time.time() - t0, batch=True)
        return success
