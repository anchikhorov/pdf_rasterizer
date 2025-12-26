import { BaseBackend } from "./base.js";

export class GhostscriptBackend extends BaseBackend {
  async renderPage(pageNum, outputFile) {
    const isColor = this.options.color;
    // Using tiffgray for B&W to support dithering step in core, tiff32nc for Color
    const device = isColor ? "tiff32nc" : "tiffgray";
    
    const cmd = [
      "gs",
      "-dQUIET", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-dNOPROMPT",
      "-dUseCropBox",
      `-sDEVICE=${device}`,
      `-r${this.resolution}`,
      `-dFirstPage=${pageNum}`, `-dLastPage=${pageNum}`,
      `-sOutputFile=${outputFile}`,
    ];

    if (isColor && this.options.iccProfile) {
        cmd.push(`-sOutputICCProfile=${this.options.iccProfile}`);
    }

    cmd.push("-f", this.inputPath);

    return this.runCmd(cmd);
  }
}
