
import { spawn } from "bun";

export class DependencyManager {
    static async checkTool(tool) {
        const proc = Bun.spawn(["which", tool], { stdout: "ignore", stderr: "ignore" });
        await proc.exited;
        return proc.exitCode === 0;
    }

    static async checkDependencies(backendName) {
        const commonTools = ["tiffdither", "tiff2pdf", "pdfinfo"];
        const missing = [];

        for (const tool of commonTools) {
            if (!(await this.checkTool(tool))) {
                missing.push(tool);
            }
        }

        if (backendName === "pdftoppm") {
            if (!(await this.checkTool("pdftoppm"))) missing.push("pdftoppm");
        } else if (backendName === "gs") {
            if (!(await this.checkTool("gs"))) missing.push("gs");
        } else if (backendName === "mutool") {
            if (!(await this.checkTool("mutool"))) missing.push("mutool");
            if (!(await this.checkTool("pnmtotiff"))) missing.push("pnmtotiff");
        }

        if (missing.length > 0) {
            console.error("Missing required tools:");
            missing.forEach(tool => console.error(`  - ${tool}`));
            console.error("Please install them using your package manager (e.g., apt install poppler-utils libtiff-tools mupdf-tools ghostscript)");
            return false;
        }
        return true;
    }
}
