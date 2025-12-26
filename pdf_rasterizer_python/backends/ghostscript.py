"""Ghostscript backend."""

import time
from typing import List
from .base import BaseBackend


class GhostscriptBackend(BaseBackend):
    """Backend using Ghostscript."""

    def __init__(self, input_path: str, resolution: int = 300, profile: bool = False, **kwargs):
        super().__init__(input_path, resolution, profile, **kwargs)
        self.color_mode = kwargs.get("color_mode", False)
        self.icc_profile = kwargs.get("icc_profile", None)

    @property
    def name(self) -> str:
        return "gs"

    @property
    def required_tools(self) -> List[str]:
        return ["gs"]

    def render_page(self, page_num: int, output_file: str) -> bool:
        device = "tiff32nc" if self.color_mode else "tiffgray"
        
        cmd = [
            "gs",
            "-dSAFER",
            "-dBATCH",
            "-dNOPAUSE",
            "-dQUIET",
            "-dUseCropBox", 
            f"-sDEVICE={device}",
            f"-r{self.resolution}",
            f"-dFirstPage={page_num}",
            f"-dLastPage={page_num}",
            f"-sOutputFile={output_file}",
        ]

        if self.color_mode and self.icc_profile:
            cmd.append(f"-sOutputICCProfile={self.icc_profile}")

        # Input file must be last or near end
        cmd.extend(["-f", self.input_path])
        
        t0 = time.time()
        success = self._run_cmd(cmd)
        if success:
            self._timelog(page_num, time.time() - t0)
        return success
