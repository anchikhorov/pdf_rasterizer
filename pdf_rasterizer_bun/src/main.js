
import { parseArgs } from "util";
import { PdfProcessor } from "./core.js";
import { DependencyManager } from "./dependency.js";


const { values, positionals } = parseArgs({
  args: Bun.argv,
  options: {
    input: {
      type: 'string',
      short: 'i',
    },
    output: {
      type: 'string',
      short: 'o',
    },
    backend: {
      type: 'string',
      short: 'B',
      default: 'pdftoppm',
    },
    resolution: {
      type: 'string',
      short: 'r',
      default: '300',
    },
    workers: {
      type: 'string',
      short: 'w',
    },
    tmpfs: {
      type: 'boolean',
      short: 'T',
    },
    help: {
      type: 'boolean',
      short: 'h',
    },
    profile: {
      type: 'boolean',
      short: 'P',
    },
    batch: {
      type: 'boolean',
      short: 'b',
    },
    color: {
      type: 'boolean',
    },
    iccProfile: {
      type: 'string',
    },
  },
  strict: true,
  allowPositionals: true,
});

if (values.help || !values.input || !values.output) {
  console.log(`
Usage: bun src/main.js -i <input.pdf> -o <output_dir> [options]

Options:
  -i, --input       Input PDF file
  -o, --output      Output directory
  -B, --backend     Backend (pdftoppm, gs, mutool) [default: pdftoppm]
  -r, --resolution  Resolution DPI [default: 300]
  -w, --workers     Number of workers
  -T, --tmpfs       Use /dev/shm for intermediate files
  -b, --batch       Use batch mode for rendering
  --color           Enable color output
  --iccProfile      Path to ICC profile (optional)
  -h, --help        Show help
  `);
  process.exit(1);
}

// Check dependencies
if (!(await DependencyManager.checkDependencies(values.backend))) {
    process.exit(1);
}

const processor = new PdfProcessor({
  input: values.input,
  output: values.output,
  backend: values.backend,
  resolution: parseInt(values.resolution),
  workers: values.workers ? parseInt(values.workers) : undefined,
  tmpfs: values.tmpfs,
  profile: values.profile,
  batch: values.batch,
  color: values.color,
  iccProfile: values.iccProfile,
});

const startTime = Date.now();
console.log("Starting PDF processing");
try {
  await processor.process();
  const elapsed = Date.now() - startTime;
  const seconds = Math.floor(elapsed / 1000);
  const h = Math.floor(seconds / 3600).toString().padStart(2, '0');
  const m = Math.floor((seconds % 3600) / 60).toString().padStart(2, '0');
  const s = (seconds % 60).toString().padStart(2, '0');
  
  console.log(`Processing completed in ${h}:${m}:${s}`);
} catch (error) {
  console.error("Processing failed:", error);
  process.exit(1);
}
