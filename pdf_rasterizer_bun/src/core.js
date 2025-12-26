import { mkdir, rm } from "node:fs/promises";
import path from "node:path";
import { PdfToPpmBackend, GhostscriptBackend, MutoolBackend } from "./backends/index.js";
import { spawn, file, write } from "bun";

class WorkerQueue {
    constructor(concurrency) {
        this.concurrency = concurrency;
        this.running = 0;
        this.queue = [];
    }

    async add(task) {
        if (this.running >= this.concurrency) {
            await new Promise(resolve => this.queue.push(resolve));
        }
        this.running++;
        try {
            return await task();
        } finally {
            this.running--;
            if (this.queue.length > 0) {
                const next = this.queue.shift();
                next();
            }
        }
    }
    
    async addAll(tasks) {
        return Promise.all(tasks.map(task => this.add(task)));
    }
}

export class PdfProcessor {
  constructor(options) {
    this.inputPath = options.input;
    this.outputPath = options.output;
    this.resolution = options.resolution || 300;
    this.backendName = options.backend || "pdftoppm";
    this.workers = options.workers || Math.min(navigator.hardwareConcurrency || 4, 32);
    this.name = options.name || path.basename(this.inputPath);
    this.tmpfs = options.tmpfs || false;
    this.batch = options.batch || false;
    this.color = options.color || false;
    this.iccProfile = options.iccProfile || null;
    
    // Directory setup
    // Check if /dev/shm exists if tmpfs requested (Bun check via fs access? or just assume linux)
    // We are in linux environment per user context.
    // Ideally we check if /dev/shm is a directory.
    if (this.tmpfs) {
       // Simple check: we just try to use it. If user requested it, we expect it to work or fail.
       // Python version checked size. Here we just blindly use it if requested.
       this.basePath = path.join("/dev/shm", "bun_pdf_rasterizer_" + Date.now());
       console.log("Using tmpfs (/dev/shm) for intermediate files");
    } else {
       this.basePath = path.join(this.outputPath, "temp_" + Date.now());
    }

    this.grayPath = path.join(this.basePath, "gray");
    this.bilevelPath = path.join(this.basePath, "bilevel");
    this.pdfPath = path.join(this.basePath, "pdf");
    
    this.backend = this._getBackend();
  }

  _getBackend() {
    const options = { color: this.color, iccProfile: this.iccProfile };
    switch (this.backendName) {
      case "gs": return new GhostscriptBackend(this.inputPath, this.resolution, options);
      case "mutool": return new MutoolBackend(this.inputPath, this.resolution, options);
      default: return new PdfToPpmBackend(this.inputPath, this.resolution, options);
    }
  }

  async initDirectories() {
    await mkdir(this.grayPath, { recursive: true });
    await mkdir(this.bilevelPath, { recursive: true });
    await mkdir(this.pdfPath, { recursive: true });
  }

  async getPageCount() {
    // pdfinfo input
    const proc = spawn(["pdfinfo", this.inputPath]);
    const output = await new Response(proc.stdout).text();
    const match = output.match(/Pages:\s+(\d+)/);
    if (match) return parseInt(match[1]);
    throw new Error("Could not determine page count");
  }

  async convertPage(pageNum) {
    const grayFile = path.join(this.grayPath, `${this.name}-${pageNum}.tif`);
    const bilevelFile = path.join(this.bilevelPath, `${this.name}-${pageNum}.tif`);
    const pdfFile = path.join(this.pdfPath, `${this.name}-${pageNum}.pdf`);

    // 1. Render
    if (!(await this.backend.renderPage(pageNum, grayFile))) {
      throw new Error(`Failed to render page ${pageNum}`);
    }
    
    if (!(await file(grayFile).exists())) {
         throw new Error(`Rendered file missing: ${grayFile}`);
    }


    // 2. Dither to bilevel
    // Check if we can skip dithering (Color mode only)
    const shouldSkipDither = this.color;

    if (shouldSkipDither) {
         // Optimization: backend rendered directly to final TIFF format.
         // Just rename/move it to bilevelFile location.
         if (await file(grayFile).exists()) {
             await write(bilevelFile, file(grayFile));
             await rm(grayFile);
         } else {
             throw new Error(`Rendered file missing using ${this.backendName}: ${grayFile}`);
         }
    } else {
        // Standard dither flow for pdftoppm / mutool
        // tiffdither -c g4 input output
        const cmdDither = ["tiffdither", "-c", "g4", grayFile, bilevelFile];
        const procDither = spawn(cmdDither, { stdout: "ignore", stderr: "pipe" });
        await procDither.exited;
        if (procDither.exitCode !== 0) {
            const stderr = await new Response(procDither.stderr).text();
            console.error(`Dither stderr page ${pageNum}: ${stderr}`);
            throw new Error(`Dither failed for page ${pageNum}`);
        }
    }


    // 3. Convert to PDF
    // tiff2pdf -o output input
    const cmdPdf = ["tiff2pdf", "-o", pdfFile, bilevelFile];
    const procPdf = spawn(cmdPdf, { stdout: "ignore", stderr: "pipe" });
    await procPdf.exited;
    if (procPdf.exitCode !== 0) {
        const stderr = await new Response(procPdf.stderr).text();
        console.error(`tiff2pdf stderr page ${pageNum}: ${stderr}`);
        throw new Error(`tiff2pdf failed for page ${pageNum}`);
    }

    // Cleanup intermediates
    await rm(grayFile, { force: true });
    await rm(bilevelFile, { force: true });
    
    return pdfFile;
  }

  async convertPagePostBatch(pageNum) {
      // Find the GRAY file rendered by batch.
      // pdftoppm uses -01, -02 suffixes leading padded.
      // We need to guess padding or try variants.
      
      const candidates = [
          path.join(this.grayPath, `${this.name}-${pageNum}.tif`), // Unpadded (unlikely for pdftoppm default)
          path.join(this.grayPath, `${this.name}-${pageNum.toString().padStart(1, '0')}.tif`),
          path.join(this.grayPath, `${this.name}-${pageNum.toString().padStart(2, '0')}.tif`),
          path.join(this.grayPath, `${this.name}-${pageNum.toString().padStart(3, '0')}.tif`),
      ];
      
      let grayFile = null;
      for (const c of candidates) {
          if (await file(c).exists()) {
              grayFile = c;
              break;
          }
      }
      
      if (!grayFile) {
          throw new Error(`Batch rendered file not found for page ${pageNum}`);
      }

      const bilevelFile = path.join(this.bilevelPath, `${this.name}-${pageNum}.tif`);
      const pdfFile = path.join(this.pdfPath, `${this.name}-${pageNum}.pdf`);

      // Dither
      const cmdDither = ["tiffdither", "-c", "g4", grayFile, bilevelFile];
      const procDither = spawn(cmdDither, { stdout: "ignore", stderr: "pipe" });
      await procDither.exited;
      if (procDither.exitCode !== 0) {
        throw new Error(`Dither failed for page ${pageNum}`);
      }

      // Convert to PDF
      const cmdPdf = ["tiff2pdf", "-o", pdfFile, bilevelFile];
      const procPdf = spawn(cmdPdf, { stdout: "ignore", stderr: "pipe" });
      await procPdf.exited;
      if (procPdf.exitCode !== 0) {
        throw new Error(`tiff2pdf failed for page ${pageNum}`);
      }

      // Cleanup
      await rm(grayFile, { force: true });
      await rm(bilevelFile, { force: true });

      return pdfFile;
  }


  async process() {
    console.log(`Starting processing: ${this.inputPath}`);
    await this.initDirectories();
    
    const pageCount = await this.getPageCount();
    console.log(`Pages: ${pageCount}, Workers: ${this.workers}`);

    // Simple semaphore for concurrency
    // Check for batch rendering capability
    let batchMode = false;
    if (this.batch && this.backendName === 'pdftoppm' && this.backend.renderBatch) {
        console.log("Using batch rendering mode");
        try {
             if (await this.backend.renderBatch(this.grayPath, this.name)) {
                 batchMode = true;
             }
        } catch (e) {
             console.error("Batch rendering failed, falling back to per-page", e);
        }
    }
    
    // Define pages array
    const pages = Array.from({ length: pageCount }, (_, i) => i + 1);

    const queue = new WorkerQueue(this.workers);
    
    const promises = pages.map(page => queue.add(async () => {
        try {
            // If batch mode, we need to handle the fact that rendering is already done.
            // But convertPage expects to do everything.
            // We need a convertPagePostBatch equivalent or modify convertPage to be smart.
            // Let's modify logic here to pass a flag or handle it.
            // For simplicity, let's just make convertPage smarter or call a different method?
            // Let's modify convertPage signature to accept 'skipRender' option?
            // Or just check if file exists?
            // Actually, convertPage calls backend.renderPage.
            // If we are in batchMode, we should skip calling backend.renderPage.
            
            // Let's refactor slightly:
            let resultFile;
            if (batchMode) {
                resultFile = await this.convertPagePostBatch(page);
            } else {
                resultFile = await this.convertPage(page);
            }
            return { page, file: resultFile };
        } catch (e) {
            console.error(`Page ${page} failed:`, e.message);
            return { page, error: e };
        }
    }));
    
    const results = await Promise.all(promises);

    // Collect valid PDFs
    const validPdfs = results.filter(r => !r.error && r.file).sort((a, b) => a.page - b.page).map(r => r.file);
    
    if (validPdfs.length === 0) {
      throw new Error("No pages processed successfully");
    }

    // Combine
    const finalOutput = path.join(this.outputPath, `${this.name}_processed.pdf`);
    await this.combinePdfs(validPdfs, finalOutput);
    
    console.log(`Finished: ${finalOutput}`);
    
    // Cleanup
    await rm(this.basePath, { recursive: true, force: true });
  }

  async combinePdfs(pdfFiles, output) {
    // pdfunite input... output
    // or mutool merge -o output input...
    
    // Try pdfunite first (poppler)
    try {
        const cmd = ["pdfunite", ...pdfFiles, output];
        const proc = spawn(cmd, { stdout: "ignore", stderr: "ignore" });
        await proc.exited;
        if (proc.exitCode === 0) return;
    } catch (e) {}
    
    // Fallback to mutool
    try {
        const cmd = ["mutool", "merge", "-o", output, ...pdfFiles];
        const proc = spawn(cmd, { stdout: "ignore", stderr: "ignore" });
        await proc.exited;
        if (proc.exitCode === 0) return;
    } catch (e) {}
    
    // Fallback to gs
    try {
        const cmd = ["gs", "-dBATCH", "-dNOPAUSE", "-q", "-sDEVICE=pdfwrite", `-sOutputFile=${output}`, ...pdfFiles];
        const proc = spawn(cmd, { stdout: "ignore", stderr: "ignore" });
        await proc.exited;
        if (proc.exitCode === 0) return;
    } catch(e) {}
    
    throw new Error("Failed to combine PDFs. Ensure pdfunite, mutool, or gs is installed.");
  }
}
