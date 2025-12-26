import { BaseBackend } from "./base.js";
import { unlink } from "node:fs/promises";
import { spawn, file } from "bun";

export class MutoolBackend extends BaseBackend {
  async renderPage(pageNum, outputFile) {
    // mutool draw -o out.pnm -r 300 -c gray -A 8 input page
    // Then convert pnm to tiff
    const pnmFile = outputFile.replace(/\.tif$/, ".pnm");
    
    const cmd = [
      "mutool", "draw",
      "-o", pnmFile,
      "-r", this.resolution.toString(),
      "-c", "gray",
      "-A", "8",
      this.inputPath,
      pageNum.toString()
    ];

    if (!(await this.runCmd(cmd))) {
      return false;
    }

    // Convert PNM to TIFF
    const cmdConvert = ["pnmtotiff", "-lzw", pnmFile];
    
    try {
      // Bun specific: pipe stdout to file is a bit different, 
      // but we can just use Bun.write or standard shell spawn
        const proc = spawn(cmdConvert, {
            stdout: file(outputFile)
        });
        await proc.exited;
        if (proc.exitCode !== 0) throw new Error("pnmtotiff failed");
        
        await unlink(pnmFile);
        return true;
    } catch (e) {
        return false;
    }
  }
}
