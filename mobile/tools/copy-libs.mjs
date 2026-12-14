// onnxruntime-web (WASM) nach www/lib kopieren (wird nicht eingecheckt)
import fs from "fs";
const src = "node_modules/onnxruntime-web/dist/";
fs.mkdirSync("www/lib", { recursive: true });
for (const f of ["ort.wasm.bundle.min.mjs", "ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm"]) fs.copyFileSync(src + f, "www/lib/" + f);
console.log("www/lib bereit");
