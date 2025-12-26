import { BaseBackend } from "./base.js";
import path from "node:path";

export class PdfToPpmBackend extends BaseBackend {
  async renderPage(pageNum, outputFile) {
    // pdftoppm -r 300 -tiffcompression lzw -gray -f N -l N input output_prefix
    // Note: pdftoppm adds extension, so we strip it from outputFile for the prefix
    const outputPrefix = outputFile.replace(/\.tif$/, "");
    
    // Check if we need to remove the auto-added -1 suffix or if we handle it
    // pdftoppm adds -NUM.tif
    // implementation: we use -singlefile to control output name exactly
    
    const cmd = [
      "pdftoppm",
      "-r", this.resolution.toString(),
      "-tiff",
      "-tiffcompression", "lzw",
      "-gray",
      "-f", pageNum.toString(),
      "-l", pageNum.toString(),
      "-singlefile",
      this.inputPath,
      outputPrefix
    ];
    
    return this.runCmd(cmd);
  }

  async renderBatch(outputDir, prefix) {
      // pdftoppm -r 300 -tiffcompression lzw -gray -tiff input prefix
      // Output files will be prefix-01.tif, prefix-02.tif, etc.
      
      const outputPrefix = path.join(outputDir, prefix);
      
      const cmd = [
          "pdftoppm",
          "-r", this.resolution.toString(),
          "-tiff",
          "-tiffcompression", "lzw",
          "-gray",
          this.inputPath,
          outputPrefix
      ];
      
      return this.runCmd(cmd, 300000);
  }
}
