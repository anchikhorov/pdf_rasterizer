"""Core processor logic."""

import concurrent.futures
import logging
import os
import shutil
import subprocess
import time
from typing import Optional, List


from .dependency import DependencyManager
from .backends import PdfToPpmBackend, GhostscriptBackend, MutoolBackend, BaseBackend

logger = logging.getLogger(__name__)


class PdfProcessor:
    """Main processor for PDF conversion."""

    def __init__(
        self,
        input_path: str,
        output_path: str,
        pages: Optional[int] = None,
        name: Optional[str] = None,
        resolution: int = 300,
        workers: Optional[int] = None,
        profile: bool = False,
        batch: bool = False,
        backend: str = "pdftoppm",
        tmpfs: bool = False,
        color_mode: bool = False,
        icc_profile: Optional[str] = None,
    ):
        self.input_path = input_path
        self.output_path = output_path
        self.pages = pages
        self.name = name or os.path.basename(input_path)
        self.resolution = resolution
        self.workers = workers
        self.profile = profile
        self.batch = batch
        self.backend_name = backend
        self.tmpfs = tmpfs
        self.color_mode = color_mode
        self.icc_profile = icc_profile

        self.bin_path = "/usr/bin"
        self._init_directories()

        # Initialize backend
        self.backend_impl = self._get_backend()

    def _init_directories(self):
        """Create output directories."""
        if self.tmpfs and os.path.isdir("/dev/shm"):
            logger.info("Using tmpfs (/dev/shm) for intermediate files")
            self.base_path = self._create_folder("/dev/shm", None)
        else:
            self.base_path = self._create_folder(self.output_path, None)
            
        self.gray_path = self._create_folder(self.base_path, "gray")
        self.bilevel_path = self._create_folder(self.base_path, "bilevel")
        self.pdf_path = self._create_folder(self.base_path, "pdf")

    def _create_folder(self, path: str, subfolder: Optional[str]) -> str:
        if subfolder:
            path = os.path.join(path, subfolder)
        try:
            os.makedirs(path, exist_ok=True)
            logger.info(f"Created directory: {path}")
        except OSError as e:
            logger.error(f"Failed to create directory {path}: {e}")
            raise
        return path

    def _get_backend(self) -> BaseBackend:
        args = {
            "input_path": self.input_path,
            "resolution": self.resolution,
            "profile": self.profile,
            "color_mode": self.color_mode,
            "icc_profile": self.icc_profile,
        }
        if self.backend_name == "gs":
            return GhostscriptBackend(**args)
        elif self.backend_name == "mutool":
            return MutoolBackend(**args)
        return PdfToPpmBackend(**args)  # Default

    def get_page_count(self) -> int:
        if self.pages:
            return self.pages

        cmd = ["pdfinfo", self.input_path]
        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, check=True, timeout=30
            )
            for line in result.stdout.split("\n"):
                if line.startswith("Pages:"):
                    return int(line.split(":")[1].strip())
        except (subprocess.CalledProcessError, ValueError) as e:
            logger.error(f"Failed to get page count: {e}")
            raise
        raise ValueError("Could not determine page count")

    def convert_page(self, page_num: int) -> None:
        """Process a single page."""
        gray_file = os.path.join(self.gray_path, f"{self.name}-{page_num}.tif")
        bilevel_file = os.path.join(self.bilevel_path, f"{self.name}-{page_num}.tif")

        # 1. Render to grayscale
        if not self.backend_impl.render_page(page_num, gray_file):
            return


        # 2. Dither to bilevel (skipped if Color Mode is active)
        # If backend is Ghostscript, it now outputs tiffgray (for B&W quality) or tiff32nc (Color).
        # We need dithering for B&W to get G4, but skip for Color.
        
        should_skip_dither = self.color_mode
        
        if should_skip_dither:
            # For Color, render_page output (gray_file) is final TIFF.
            # We just verify it exists.
            if not os.path.exists(gray_file):
                logger.error(f"Render output missing: {gray_file}")
                return
            # Rename/Move to bilevel_file for the next step
            os.rename(gray_file, bilevel_file)
        else:
            # Check if using GS backend, we want to ensure we use tiffdither as requested.
            # GS outputs tiffgray now, so we proceed to dithering.
            # Standard flow for grayscale output (pdftoppm, mutool)
            cmd_dither = ["tiffdither", "-c", "g4", gray_file, bilevel_file]
            try:
                t0 = time.time()
                subprocess.run(
                    cmd_dither,
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=60,
                )
                if self.profile:
                    logger.info(f"[PROFILE] tiffdither page {page_num}: {time.time() - t0:.2f}s")
            except subprocess.CalledProcessError as e:
                logger.error(f"tiffdither failed for page {page_num}: {e}")
                return


        # 3. Convert to PDF
        pdf_file = os.path.join(self.pdf_path, f"{self.name}-{page_num}.pdf")
        cmd_pdf = ["tiff2pdf", "-o", pdf_file, bilevel_file]
        try:
            t0 = time.time()
            subprocess.run(
                cmd_pdf,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=60,
            )
            if self.profile:
                logger.info(f"[PROFILE] tiff2pdf page {page_num}: {time.time() - t0:.2f}s")
        except subprocess.CalledProcessError as e:
            logger.error(f"tiff2pdf failed for page {page_num}: {e}")

        # Cleanup
        try:
            os.remove(gray_file)
            os.remove(bilevel_file)
        except OSError:
            pass

    def convert_page_post_batch(self, page_num: int) -> None:
        """Process a page after batch rendering."""
        # Logic is similar but skips rendering step
        if self.pages:
            total_pages = self.pages
        else:
            # Fallback for determining padding: try to guess or use simple retry
            total_pages = 999 

        # pdftoppm pads numbers if page count >= 10 (e.g. 01, 02)
        # We need to replicate that logic to find the file
        padding = len(str(self.get_page_count()))
        padded_page = str(page_num).zfill(padding)
        
        # Check both padded and unpadded to be safe
        possible_files = [
            os.path.join(self.gray_path, f"{self.name}-{padded_page}.tif"),
            os.path.join(self.gray_path, f"{self.name}-{page_num}.tif"),
        ]
        
        gray_file = None
        for f in possible_files:
            if os.path.exists(f):
                gray_file = f
                break
        
        if not gray_file:
            logger.error(f"Gray file not found for page {page_num}: {possible_files[0]}")
            return
            

        # If backend is GS, we expect keys to be potentially different or logic to differ,
        # but GS doesn't support batch rendering in this codebase yet (render_batch returns False/NotImplemented).
        # So this path is mainly for pdftoppm. 
        # However, if we ever support batch GS, we'd need to handle it.
        # For now, pdftoppm is the only one doing batch, and it produces gray, so dither is required.
        
        bilevel_file = os.path.join(self.bilevel_path, f"{self.name}-{page_num}.tif")

        cmd_dither = ["tiffdither", "-c", "g4", gray_file, bilevel_file]
        try:
            t0 = time.time()
            subprocess.run(
                cmd_dither, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60
            )
            if self.profile:
                logger.info(f"[PROFILE] tiffdither page {page_num}: {time.time() - t0:.2f}s")
        except subprocess.CalledProcessError:
            return

        pdf_file = os.path.join(self.pdf_path, f"{self.name}-{page_num}.pdf")
        cmd_pdf = ["tiff2pdf", "-o", pdf_file, bilevel_file]
        try:
            t0 = time.time()
            subprocess.run(
                cmd_pdf, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60
            )
            if self.profile:
                logger.info(f"[PROFILE] tiff2pdf page {page_num}: {time.time() - t0:.2f}s")
        except subprocess.CalledProcessError:
            pass

        try:
            # gray_file is cleaned up below
            # Check if we moved it (GS case) - but this is post_batch, only pdftoppm uses it.
            if os.path.exists(gray_file):
                os.remove(gray_file)
            if os.path.exists(bilevel_file):
                 os.remove(bilevel_file)
        except OSError:
            pass

    def process_pdf(self) -> None:
        """Orchestrate the PDF processing."""
        page_count = self.get_page_count()
        logger.info(f"Processing {page_count} pages")

        effective_workers = self.workers or min(32, os.cpu_count() + 4)
        logger.info(f"Using {effective_workers} worker processes")

        pool_func = self.convert_page
        
        # Handle batch mode
        if self.batch and self.backend_name == "pdftoppm":
            if self.backend_impl.render_batch(self.gray_path, self.name):
                # Switch to post-batch processing
                pool_func = self.convert_page_post_batch
            else:
                logger.warning("Batch rendering failed, falling back to per-page")

        # Process pages
        with concurrent.futures.ProcessPoolExecutor(max_workers=effective_workers) as executor:
            futures = [executor.submit(pool_func, i + 1) for i in range(page_count)]
            for future in concurrent.futures.as_completed(futures):
                try:
                    future.result()
                except Exception as e:
                    logger.error(f"Page processing failed: {e}")

        # Combine
        self._combine_pdfs(page_count)
        
        # Cleanup temp dir if using tmpfs
        if self.tmpfs and self.base_path.startswith("/dev/shm"):
            shutil.rmtree(self.base_path, ignore_errors=True)

    def _combine_pdfs(self, page_count: int):
        pdfs = []
        for i in range(1, page_count + 1):
            pdf = os.path.join(self.pdf_path, f"{self.name}-{i}.pdf")
            if os.path.exists(pdf):
                pdfs.append(pdf)
            else:
                logger.warning(f"Missing page {i}")

        if not pdfs:
            logger.error("No pages processed successfully.")
            return

        output = os.path.join(self.output_path, f"{self.name}_processed.pdf")

        # Try pdfunite
        try:
            cmd = ["pdfunite"] + pdfs + [output]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            logger.info(f"Final PDF saved to: {output} (via pdfunite)")
            return
        except (subprocess.CalledProcessError, FileNotFoundError):
            pass

        # Try mutool
        try:
            cmd = ["mutool", "merge", "-o", output] + pdfs
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            logger.info(f"Final PDF saved to: {output} (via mutool)")
            return
        except (subprocess.CalledProcessError, FileNotFoundError):
            pass

        # Try gs
        try:
            cmd = ["gs", "-dBATCH", "-dNOPAUSE", "-q", "-sDEVICE=pdfwrite", f"-sOutputFile={output}"] + pdfs
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            logger.info(f"Final PDF saved to: {output} (via gs)")
            return
        except (subprocess.CalledProcessError, FileNotFoundError):
            pass

        logger.error("Failed to combine PDFs. Ensure pdfunite, mutool, or gs is installed.")
