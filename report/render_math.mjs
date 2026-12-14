// Renders Pandoc's --mathjax spans to static KaTeX HTML, in place. Usage: node render_math.mjs body.html
import fs from "node:fs";
import katex from "katex";

const file = process.argv[2];
let html = fs.readFileSync(file, "utf8");
const unescape = (s) => s.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, "&");
let n = 0;

html = html.replace(/<span class="math display">\\\[([\s\S]+?)\\\]<\/span>/g, (_, tex) => {
  n++;
  return `<div class="eq">${katex.renderToString(unescape(tex), { displayMode: true, throwOnError: true })}</div>`;
});
// inline math; keep a following punctuation mark on the same line
html = html.replace(/<span class="math inline">\\\(([\s\S]+?)\\\)<\/span>([,.;:)]?)/g, (_, tex, p) => {
  n++;
  const r = katex.renderToString(unescape(tex), { displayMode: false, throwOnError: true });
  return p ? `<span class="nw">${r}${p}</span>` : r;
});
fs.writeFileSync(file, html);
console.log(`rendered ${n} formulas`);
