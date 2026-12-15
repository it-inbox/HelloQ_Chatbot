// Builds dist/helloq-chat.js and dist/helloq-chat.css for use in other React apps.
// (The dashboard does not need this: it imports src/ directly.)
import { build } from "esbuild";

await build({
  entryPoints: ["src/index.js"],
  outfile: "dist/helloq-chat.js",
  bundle: true,
  format: "esm",
  target: "es2020",
  jsx: "automatic",
  minify: true,
  // React comes from the app that uses the chat, so there is only ever one copy of it.
  external: ["react", "react/jsx-runtime"],
  logLevel: "info",
});
