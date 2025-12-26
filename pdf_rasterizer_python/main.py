"""CLI entry point for pdf-rasterizer."""

import argparse
import logging
import os
import sys
import time

from .dependency import DependencyManager
from .core import PdfProcessor

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(description="Convert PDF pages to images and back")
    parser.add_argument("-i", "--input", required=True, help="Path to input PDF file")
    parser.add_argument("-o", "--output", required=True, help="Output directory")
    parser.add_argument(
        "-p",
        "--pages",
        type=int,
        help="Number of pages (auto-detected if not provided)",
    )
    parser.add_argument("-n", "--name", help="Base name for output files")
    parser.add_argument(
        "-r",
        "--resolution",
        type=int,
        default=300,
        help="Resolution in DPI (default: 300)",
    )
    parser.add_argument(
        "-w",
        "--workers",
        type=int,
        help="Number of worker processes (default: auto)",
    )
    parser.add_argument(
        "-P",
        "--profile",
        action="store_true",
        help="Enable performance profiling (logs execution time for each step)",
    )
    parser.add_argument(
        "-b",
        "--batch",
        action="store_true",
        help="Use batch mode for rendering (faster, but higher peak memory usage)",
    )
    parser.add_argument(
        "-B",
        "--backend",
        choices=["pdftoppm", "gs", "mutool"],
        default=None,
        help="PDF rendering backend (default: auto-detected)",
    )
    parser.add_argument(
        "-T",
        "--tmpfs",
        action="store_true",
        help="Use RAM (via /dev/shm) for temporary files to speed up processing",
    )
    parser.add_argument(
        "--color",
        action="store_true",
        help="Enable color output (CMYK/RGB depending on backend) instead of B&W",
    )
    parser.add_argument(
        "--icc-profile",
        type=str,
        help="Path to ICC profile for color management (optional)",
    )
    # If no arguments provided, print full help (with descriptions) instead of just usage
    if len(sys.argv) == 1:
        parser.print_help(sys.stderr)
        sys.exit(1)

    args = parser.parse_args()

    # Check and install dependencies
    dep_mgr = DependencyManager()
    logger.info(
        f"Detected OS: {dep_mgr.os_name}, Package manager: {dep_mgr.package_manager}"
    )

    # Auto-detect settings
    if args.backend is None:
        args.backend = dep_mgr.detect_best_backend()
        logger.info(f"Auto-selected backend: {args.backend}")
    else:
        logger.info(f"Using backend: {args.backend}")

    if not args.tmpfs:
        if dep_mgr.check_tmpfs_suitability():
            args.tmpfs = True
            logger.info("Auto-enabled tmpfs optimization (detected sufficient RAM)")
    missing_tools = dep_mgr.check_tools(args.backend)
    if missing_tools:
        logger.warning(f"Missing tools: {', '.join(missing_tools)}")
        response = input("Install missing dependencies? [y/N]: ").strip().lower()
        if response == "y":
            if not dep_mgr.install_tools(missing_tools, args.backend):
                logger.error("Failed to install dependencies. Please install manually.")
                sys.exit(1)
            # Re-check
            if dep_mgr.check_tools(args.backend):
                logger.error("Some tools still missing after installation.")
                sys.exit(1)
        else:
            logger.info(
                "Skipping installation. Please install required tools manually."
            )
            sys.exit(1)

    # Validate inputs
    if not os.path.isfile(args.input):
        logger.error(f"Input file does not exist: {args.input}")
        sys.exit(1)
    if not os.path.isdir(args.output):
        logger.error(f"Output directory does not exist: {args.output}")
        sys.exit(1)

    # Process
    start_time = time.time()
    logger.info("Starting PDF processing")
    processor = PdfProcessor(
        args.input,
        args.output,
        args.pages,
        args.name,
        args.resolution,
        args.workers,
        args.profile,
        args.batch,
        args.backend,
        args.tmpfs,
        args.color,
        args.icc_profile,
    )
    processor.process_pdf()
    elapsed = time.strftime("%H:%M:%S", time.gmtime(time.time() - start_time))
    logger.info(f"Processing completed in {elapsed}")


if __name__ == "__main__":
    main()
