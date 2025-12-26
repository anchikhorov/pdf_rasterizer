#!/usr/bin/env python3
"""
Benchmark script for pdf-rasterizer backends.

Compares performance of pdftoppm, Ghostscript, and MuPDF backends.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Dict, List, Optional


def create_test_pdf(path: str, pages: int = 20) -> None:
    """Create a test PDF with blank pages."""
    try:
        from pypdf import PdfWriter
    except ImportError:
        print("pypdf not installed, trying to use existing test PDF")
        return

    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)  # Letter size
    with open(path, "wb") as f:
        writer.write(f)
    print(f"Created test PDF: {path} ({pages} pages)")


def check_backend_available(backend: str) -> bool:
    """Check if a backend tool is available."""
    tool_map = {
        "pdftoppm": "pdftoppm",
        "gs": "gs",
        "mutool": "mutool",
    }
    tool = tool_map.get(backend)
    return tool is not None and shutil.which(tool) is not None


def run_benchmark(
    input_pdf: str,
    output_dir: str,
    backend: str,
    resolution: int = 300,
    runtime: str = "python",
    batch: bool = False,
    color: bool = False,
) -> Optional[float]:
    """Run pdf-rasterizer with specified backend and return elapsed time."""
    if runtime == "python":
        if not check_backend_available(backend):
            print(f"  {backend} (python): SKIPPED (not installed)")
            return None
            
        cmd = [
            sys.executable,
            "-m", "pdf_rasterizer_python.main",
            "-i", input_pdf,
            "-o", output_dir,
            "-r", str(resolution),
            "-B", backend,
            "-P",  # Enable profiling
            "-T",  # Always use tmpfs if available
        ]
    else:
        # Bun
        bun_bin = shutil.which("bun")
        if not bun_bin:
             # Try default install location
             home = os.path.expanduser("~")
             possible = os.path.join(home, ".bun", "bin", "bun")
             if os.path.exists(possible):
                 bun_bin = possible
        
        if not bun_bin:
             print(f"  {backend} (bun): SKIPPED (bun not found)")
             return None
        
        # Check if backend tools are there? 
        # Actually bun script checks dependencies.
        
        cmd = [
            bun_bin, "run", "pdf_rasterizer_bun/src/main.js",
            "-i", input_pdf,
            "-o", output_dir,
            "-r", str(resolution),
            "-b", backend,
            "--profile",
            "--tmpfs"
        ]

    if batch:
        cmd.append("--batch" if runtime == "python" else "--batch") # Same flag
    if color:
        cmd.append("--color")

    try:

        start = time.time()
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300,
        )
        elapsed = time.time() - start

        if result.returncode != 0:
            print(f"  {backend}: FAILED")
            print(f"    stderr: {result.stderr[:200]}")
            return None

        # Parse timing from output
        output = result.stdout + result.stderr
        match = re.search(r"Processing completed in (\d+):(\d+):(\d+)", output)
        if match:
            h, m, s = map(int, match.groups())
            elapsed = h * 3600 + m * 60 + s
            if elapsed == 0:
                # Use wall time if reported time is 0
                elapsed = time.time() - start

        return elapsed

    except subprocess.TimeoutExpired:
        print(f"  {backend}: TIMEOUT")
        return None
    except Exception as e:
        print(f"  {backend}: ERROR - {e}")
        return None


def main():
    parser = argparse.ArgumentParser(description="Benchmark pdf-rasterizer backends")
    parser.add_argument(
        "-i", "--input",
        help="Input PDF file (creates test PDF if not provided)",
    )
    parser.add_argument(
        "-p", "--pages",
        type=int,
        default=20,
        help="Number of pages for test PDF (default: 20)",
    )
    parser.add_argument(
        "-r", "--resolution",
        type=int,
        default=300,
        help="Resolution in DPI (default: 300)",
    )
    parser.add_argument(
        "-n", "--runs",
        type=int,
        default=1,
        help="Number of runs per backend (default: 1)",
    )
    parser.add_argument(
        "--batch",
        action="store_true",
        help="Enable batch mode",
    )
    parser.add_argument(
        "--color",
        action="store_true",
        help="Enable color mode",
    )
    args = parser.parse_args()

    backends = ["pdftoppm", "gs", "mutool"]
    results: Dict[str, List[float]] = {b: [] for b in backends}

    # Create or use input PDF
    if args.input:
        input_pdf = args.input
        if not os.path.isfile(input_pdf):
            print(f"Error: Input file not found: {input_pdf}")
            sys.exit(1)
    else:
        input_pdf = "benchmark_test.pdf"
        create_test_pdf(input_pdf, args.pages)

    print(f"\nBenchmarking with: {input_pdf}")
    print(f"Resolution: {args.resolution} DPI")
    print(f"Runs per backend: {args.runs}\n")

    # Create temp output directory
    with tempfile.TemporaryDirectory() as temp_dir:
        for run in range(args.runs):
            print(f"Run {run + 1}/{args.runs}:")
            
            # Python run
            for backend in backends:
                output_dir = os.path.join(temp_dir, f"py_{backend}_{run}")
                os.makedirs(output_dir, exist_ok=True)
                
                print(f"  [Python] {backend}...", end="", flush=True)
                elapsed = run_benchmark(input_pdf, output_dir, backend, args.resolution, "python", args.batch, args.color)
                if elapsed is not None:
                    results[backend].append(elapsed)
                    print(f" {elapsed:.2f}s")
                else:
                    print("")

            # Bun run
            for backend in backends:
                output_dir = os.path.join(temp_dir, f"bun_{backend}_{run}")
                os.makedirs(output_dir, exist_ok=True)
                
                key = f"bun_{backend}"
                if key not in results: results[key] = []
                
                print(f"  [Bun] {backend}...", end="", flush=True)
                elapsed = run_benchmark(input_pdf, output_dir, backend, args.resolution, "bun", args.batch, args.color)
                if elapsed is not None:
                    results[key].append(elapsed)
                    print(f" {elapsed:.2f}s")
                else:
                    print("")


    # Print summary
    print("\n" + "=" * 50)
    print("BENCHMARK RESULTS")
    print("=" * 50)
    print(f"{'Backend':<12} {'Avg Time':<12} {'Min':<10} {'Max':<10} {'Runs'}")
    print("-" * 50)

    all_keys = list(results.keys())
    all_keys.sort()
    
    for key in all_keys:
        times = results[key]
        if times:
            avg = sum(times) / len(times)
            print(f"{key:<12} {avg:>8.2f}s    {min(times):>6.2f}s    {max(times):>6.2f}s    {len(times)}")
        else:
            print(f"{key:<12} {'N/A':<12} {'N/A':<10} {'N/A':<10} 0")

    # Cleanup test PDF if we created it
    if not args.input and os.path.exists("benchmark_test.pdf"):
        os.remove("benchmark_test.pdf")


if __name__ == "__main__":
    main()
