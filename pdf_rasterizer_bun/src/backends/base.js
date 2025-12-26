import { spawn } from "bun";
// import { unlink } from "node:fs/promises";
// import path from "node:path";

export class BaseBackend {
  constructor(inputPath, resolution = 300, options = {}) {
    this.inputPath = inputPath;
    this.resolution = resolution;
    this.options = options;
  }

  async runCmd(cmd, timeout = 30000) {
    console.log("Running:", cmd.join(" "));
    try {
      const proc = spawn(cmd, {
        stdout: "ignore",
        stderr: "pipe",
      });
      
      let timer;
      const timeoutPromise = new Promise((_, reject) => {
        timer = setTimeout(() => {
          proc.kill();
          reject(new Error("Timeout"));
        }, timeout);
      });

      // Start reading stderr immediately to prevent buffer blocking
      const stderrPromise = new Response(proc.stderr).text();

      try {
        const exitCode = await Promise.race([proc.exited, timeoutPromise]);
        clearTimeout(timer);
        
        if (exitCode !== 0) {
          const stderr = await stderrPromise;
          console.error(`Command failed with exit code ${exitCode}: ${cmd.join(" ")}`);
          console.error(`STDERR: ${stderr}`);
          return false;
        }
        return true;
      } catch (e) {
        clearTimeout(timer);
        console.error(`Command failed/timed out: ${cmd.join(" ")}`, e.message);
        return false;
      }
    } catch (e) {
      console.error(e);
      return false;
    }
  }

//   async renderPage(pageNum, outputFile) {
//     throw new Error("Not implemented");
//   }
}
