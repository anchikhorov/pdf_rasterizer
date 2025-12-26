"""Base class for PDF rendering backends."""

import abc
import logging
import subprocess
import time
from typing import List

logger = logging.getLogger(__name__)


class BaseBackend(abc.ABC):
    """Abstract base class for PDF rendering backends."""

    def __init__(self, input_path: str, resolution: int = 300, profile: bool = False, **kwargs):
        self.input_path = input_path
        self.resolution = resolution
        self.profile = profile

    @property
    @abc.abstractmethod
    def name(self) -> str:
        """Backend name."""
        pass

    @property
    @abc.abstractmethod
    def required_tools(self) -> List[str]:
        """List of required CLI tools."""
        pass

    @abc.abstractmethod
    def render_page(self, page_num: int, output_file: str) -> bool:
        """Render a single page to the specified output file (TIFF)."""
        pass

    def render_batch(self, output_dir: str, output_prefix: str) -> bool:
        """Render all pages in batch (optional, default uses render_page)."""
        return False

    def _timelog(self, page_num: int, duration: float, batch: bool = False):
        if self.profile:
            prefix = f"{self.name} batch" if batch else f"{self.name} page {page_num}"
            logger.info(f"[PROFILE] {prefix}: {duration:.2f}s")

    def _run_cmd(self, cmd: List[str], timeout: int = 60) -> bool:
        try:
            subprocess.run(
                cmd,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=timeout,
            )
            return True
        except subprocess.CalledProcessError as e:
            logger.error(f"{self.name} failed: {e}\nStderr: {e.stderr}")
            return False
        except subprocess.TimeoutExpired:
            logger.error(f"{self.name} timed out")
            return False
