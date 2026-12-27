import { defineConfig, type Plugin } from "vite"
import react from "@vitejs/plugin-react"
import tailwindcss from "@tailwindcss/vite"
import { fileURLToPath } from "node:url"
import { spawn, execFileSync } from "node:child_process"
import { mkdtempSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"

// Browsers get only a disposable synthetic ledger. The desktop uses Tauri IPC.
function localDemo(): Plugin {
  return {
    name: "isolated-example",
    apply: "serve",
    configureServer(server) {
      const root = fileURLToPath(new URL("../", import.meta.url))
      const temp = mkdtempSync(join(tmpdir(), "empeiria-demo-"))
      const samples = new Map<string, Record<string, string>>()
      const program =
        "from faultbook.inspector import example\nfrom faultbook.store import append\nfor row in example().rows: append(row)"
      function example(header: string | string[] | undefined) {
        const key =
          typeof header === "string" &&
          /^[a-f0-9-]{36}$/.test(header) &&
          process.env.EMPEIRIA_TEST === "1"
            ? header
            : "preview"
        if (!samples.has(key)) {
          const home = mkdtempSync(join(temp, "profile-"))
          const env = {
            HOME: home,
            FAULT_LEDGER_HOME: home,
            PATH: "/usr/bin:/bin",
            LANG: "C.UTF-8",
            EMPEIRIA_PREVIEW: "1",
          }
          execFileSync("/usr/bin/python3", ["-B", "-c", program], { cwd: root, env })
          samples.set(key, env)
        }
        return samples.get(key)!
      }
      server.httpServer?.once("close", () => rmSync(temp, { recursive: true, force: true }))
      server.middlewares.use("/__example", async (req, res) => {
        const reject = () => {
          res.statusCode = 400
          res.end("Invalid example request")
        }
        if (
          req.method !== "POST" ||
          req.headers.origin !== "http://127.0.0.1:1420" ||
          req.headers.host !== "127.0.0.1:1420" ||
          req.headers["content-type"] !== "application/json"
        )
          return reject()
        let payload = ""
        try {
          req.setEncoding("utf8")
          for await (const part of req) {
            payload += part
            if (payload.length > 10_000_000) return reject()
          }
          const data = JSON.parse(payload)
          if (
            data.external ||
            ["prepare_case", "probe", "trial_start", "sandbox_python"].includes(data.op)
          )
            return reject()
          const proc = spawn("/usr/bin/python3", ["-B", "empeiria.py", "request"], {
            cwd: root,
            env: example(req.headers["x-example-workspace"]),
            timeout: 15000,
          })
          proc.stdin.on("error", () => {})
          proc.stdin.end(payload)
          const parts: Buffer[] = []
          proc.stdout.on("data", (chunk) => parts.push(chunk))
          proc.on("close", (code) => {
            if (code !== 0) return reject()
            res.setHeader("Content-Type", "application/json")
            res.setHeader("Cache-Control", "no-store")
            res.end(Buffer.concat(parts))
          })
        } catch {
          return reject()
        }
      })
    },
  }
}

export default defineConfig({
  plugins: [react(), tailwindcss(), localDemo()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  clearScreen: false,
  server: { host: "127.0.0.1", port: 1420, strictPort: true, cors: false, fs: { strict: true } },
  build: { target: "es2022", sourcemap: false, license: { fileName: "THIRD_PARTY_LICENSES.md" } },
})
