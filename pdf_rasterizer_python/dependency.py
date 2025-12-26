"""Dependency management for pdf-rasterizer."""

import logging
import platform
import shutil
import subprocess
import os
from typing import List, Optional

logger = logging.getLogger(__name__)


class DependencyManager:
    """Manages OS detection and automatic installation of system dependencies."""

    REQUIRED_TOOLS = {
        "pdftoppm": "poppler-utils",
        "pdfinfo": "poppler-utils",
        "tiffdither": "libtiff-tools",
        "tiff2pdf": "libtiff-tools",
    }

    # Backend-specific tools with distro-specific package names
    BACKEND_TOOLS = {
        "pdftoppm": {"pdftoppm": "poppler-utils"},
        "gs": {"gs": "ghostscript"},
        "mutool": {
            "mutool": {
                "apt": "mupdf-tools",
                "dnf": "mupdf",
                "yum": "mupdf",
                "pacman": "mupdf", 
                "brew": "mupdf"
            },
            "pnmtotiff": "netpbm-progs",
        },
    }

    PACKAGE_MANAGERS = {
        "Linux": {
            "ubuntu": "apt",
            "debian": "apt",
            "centos": "yum",
            "fedora": "dnf",
            "arch": "pacman",
        },
        "Darwin": "brew",
        "Windows": "choco",
    }

    def __init__(self):
        self.os_name = platform.system()
        self.package_manager = self._detect_package_manager()

    def _detect_package_manager(self) -> Optional[str]:
        """Detect the appropriate package manager for the OS."""
        if self.os_name == "Linux":
            try:
                with open("/etc/os-release", "r") as f:
                    content = f.read().lower()
                    for distro, pm in self.PACKAGE_MANAGERS["Linux"].items():
                        if distro in content:
                            return pm
            except FileNotFoundError:
                pass
            for pm in ["apt", "yum", "dnf", "pacman"]:
                if shutil.which(pm):
                    return pm
        elif self.os_name in self.PACKAGE_MANAGERS:
            pm = self.PACKAGE_MANAGERS[self.os_name]
            if shutil.which(pm):
                return pm
        return None

    def check_tools(self, backend: str = "pdftoppm") -> List[str]:
        """Check which required tools are missing."""
        missing = []
        for tool in self.REQUIRED_TOOLS:
            if not shutil.which(tool):
                missing.append(tool)
        if backend in self.BACKEND_TOOLS:
            for tool in self.BACKEND_TOOLS[backend]:
                if not shutil.which(tool):
                    missing.append(tool)
        return missing

    def get_tool_package(self, tool: str, backend: str = "pdftoppm") -> Optional[str]:
        """Get package name for a tool."""
        if tool in self.REQUIRED_TOOLS:
            return self.REQUIRED_TOOLS[tool]
        if backend in self.BACKEND_TOOLS and tool in self.BACKEND_TOOLS[backend]:
            pkg = self.BACKEND_TOOLS[backend][tool]
            if isinstance(pkg, dict):
                return pkg.get(self.package_manager, pkg.get("apt", None))
            return pkg
        return None

    def install_tools(self, tools: List[str], backend: str = "pdftoppm") -> bool:
        """Attempt to install missing tools."""
        if not self.package_manager:
            logger.error("No supported package manager found for auto-installation.")
            return False

        packages = set()
        for tool in tools:
            pkg = self.get_tool_package(tool, backend)
            if pkg:
                packages.add(pkg)
        packages = list(packages)
        if not packages:
            return True

        logger.info(f"Attempting to install packages: {', '.join(packages)}")
        try:
            cmd = self._get_install_command(packages)
            if not cmd:
                logger.error(f"Unsupported package manager: {self.package_manager}")
                return False

            subprocess.run(cmd, check=True, capture_output=True, text=True)
            logger.info("Installation successful.")
            return True
        except subprocess.CalledProcessError as e:
            logger.error(f"Installation failed: {e.stderr}")
            return False

    def _get_install_command(self, packages: List[str]) -> Optional[List[str]]:
        if self.package_manager == "apt":
            # apt needs update first ideally, but keeping it simple
            return ["sudo", "apt", "install", "-y"] + packages
        elif self.package_manager == "yum":
            return ["sudo", "yum", "install", "-y"] + packages
        elif self.package_manager == "dnf":
            return ["sudo", "dnf", "install", "-y"] + packages
        elif self.package_manager == "pacman":
            return ["sudo", "pacman", "-S", "--noconfirm"] + packages
        elif self.package_manager == "brew":
            return ["brew", "install"] + packages
        elif self.package_manager == "choco":
            return ["choco", "install", "-y"] + packages
        return None

    def check_tmpfs_suitability(self) -> bool:
        """Check if /dev/shm exists and has >1GB free space."""
        if not os.path.exists("/dev/shm") or not os.path.isdir("/dev/shm"):
            return False
            
        try:
            stat = os.statvfs("/dev/shm")
            free_size = stat.f_bavail * stat.f_frsize
            # Require at least 1GB free to be safe
            if free_size > 1024 * 1024 * 1024:
                return True
        except OSError:
            pass
        return False

    def detect_best_backend(self) -> str:
        """Auto-detect the best available backend."""
        # 1. Prefer pdftoppm (standard)
        if not self.check_tools("pdftoppm"):
            return "pdftoppm"
            
        # 2. Mutool (fast)
        if not self.check_tools("mutool"):
            return "mutool"
            
        # 3. Ghostscript (fallback)
        if not self.check_tools("gs"):
            return "gs"
            
        # Default to pdftoppm anyway for error message if nothing found
        return "pdftoppm"
