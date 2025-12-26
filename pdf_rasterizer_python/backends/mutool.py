"""Mutool backend."""

import os
import time
import subprocess
from typing import List
from .base import BaseBackend


class MutoolBackend(BaseBackend):
    """Backend using MuPDF mutool."""

    @property
    def name(self) -> str:
        return "mutool"

    @property
    def required_tools(self) -> List[str]:
        return ["mutool", "pnmtotiff"]

    def render_page(self, page_num: int, output_file: str) -> bool:
        # mutool gets us PNM, we convert to TIFF
        pnm_file = output_file.replace(".tif", ".pnm")
        cmd = [
            "mutool",
            "draw",
            "-o",
            pnm_file,
            "-r",
            str(self.resolution),
            "-c",
            "gray",
            "-A",
            "8",  # antialiasing
            self.input_path,
            str(page_num),
        ]
        
        t0 = time.time()
        if not self._run_cmd(cmd):
            return False

        # Convert PNM to TIFF
        cmd_convert = ["pnmtotiff", "-lzw", pnm_file]
        try:
            with open(output_file, "wb") as tiff_out:
                subprocess.run(
                    cmd_convert,
                    check=True,
                    stdout=tiff_out,
                    stderr=subprocess.DEVNULL,
                    timeout=60,
                )
            os.remove(pnm_file)
            self._timelog(page_num, time.time() - t0)
            return True
        except (subprocess.CalledProcessError, OSError) as e:
            # Clean up if conversion failed
            if os.path.exists(pnm_file):
                try:
                    os.remove(pnm_file)
                except OSError:
                    pass
            return False
