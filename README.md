# PDF to PDF Processor (Linux Version)

This script converts each page of a PDF into a grayscale TIFF image, applies bilevel (black-and-white) processing, and recombines them into a new PDF. It's optimized for Linux with automatic dependency installation and efficient process pool usage.

## Features

- **Parallel Processing**: Uses ProcessPoolExecutor for CPU-bound tasks, with configurable worker count.
- **Automatic Installation**: Detects OS and installs missing system tools (Poppler, LibTIFF) if needed.
- **Best Practices**: Modular code, secure subprocess calls, comprehensive logging, type hints, and error handling.
- **Cross-Platform Detection**: Primarily Linux-focused but detects other OSes.

## Requirements

### Python Dependencies
- Python 3.7+
- pypdf
- concurrent.futures (built-in)

Install Python deps:
```bash
pip install pypdf
```

### System Dependencies
- poppler-utils (provides `pdftoppm`, `pdfinfo`)
- libtiff-tools (provides `tiffdither`, `tiff2pdf`)

The script will attempt to install these automatically on supported Linux distributions (Ubuntu/Debian, CentOS/RHEL, Fedora, Arch) using `apt`, `yum`, `dnf`, or `pacman`.

## Usage

```bash
python pdf2pdf_linux.py -i input.pdf -o /path/to/output/dir [-p pages] [-n name] [-r resolution]
```

### Arguments
- `-i, --input`: Path to input PDF file (required)
- `-o, --output`: Output directory (required, must exist)
- `-p, --pages`: Number of pages (optional, auto-detected from PDF)
- `-n, --name`: Base name for intermediate files (optional, defaults to input filename)
- `-r, --resolution`: DPI resolution (optional, default 300)

### Example
```bash
python pdf2pdf_linux.py -i document.pdf -o ./output -r 600
```

## How It Works

1. **Dependency Check**: Verifies required tools; installs if missing (with user confirmation).
2. **Page Extraction**: Uses `pdfinfo` to get page count.
3. **Parallel Conversion**: For each page:
   - Converts to grayscale TIFF with `pdftoppm`.
   - Applies bilevel dithering with `tiffdither`.
   - Converts back to PDF with `tiff2pdf`.
4. **Recombination**: Merges individual page PDFs into one output PDF.
5. **Cleanup**: Removes temporary files and directories.

## Logging

Logs are written to `pdf2pdf.log` and console. Includes timestamps, levels (INFO, ERROR, etc.), and details on processing.

## Best Practices Implemented

- **Security**: No shell injection; uses `subprocess.run` with lists.
- **Performance**: Process pool with `max_workers = max(1, cpu_count - 1)` to reserve a core.
- **Error Handling**: Catches subprocess errors, timeouts; validates inputs.
- **Modularity**: Classes for dependency management and PDF processing.
- **Code Quality**: Linted with flake8, formatted with black, type-checked with mypy.

## Troubleshooting

- **Missing Tools**: Script prompts to install; manual install: `sudo apt install poppler-utils libtiff-tools` (Ubuntu/Debian).
- **Permission Errors**: Ensure write access to output directory; script may need sudo for tool installation.
- **Large PDFs**: Increase resolution cautiously; monitor CPU/memory usage.
- **OS Not Supported**: For non-Linux OSes, manual tool installation required.

## License

This script is provided as-is for educational and practical use.