(function () {
  "use strict";

  const cache = new Map();

  function escapeHtml(str) {
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function protect(text) {
    text = text.replace(/[\u0002\u0003]/g, "");
    const formulas = [];
    let result = "";
    let i = 0;
    const len = text.length;

    while (i < len) {
      if ((i === 0 || text[i - 1] === "\n") && text.startsWith("```", i)) {
        const afterOpen = i + 3;
        let endIdx = -1;
        for (let j = afterOpen; j < len; j++) {
          if (text[j] === "\n") {
            const nextLineStart = j + 1;
            if (nextLineStart >= len) {
              endIdx = len;
              break;
            }
            if (text.startsWith("```", nextLineStart)) {
              let k = nextLineStart + 3;
              while (k < len && text[k] !== "\n") {
                k++;
              }
              endIdx = k < len ? k : len;
              break;
            }
          }
        }
        if (endIdx === -1) {
          endIdx = len;
        }
        result += text.slice(i, endIdx);
        i = endIdx;
        continue;
      }

      if (text[i] === "`") {
        let found = false;
        for (let j = i + 1; j < len; j++) {
          if (text[j] === "`") {
            result += text.slice(i, j + 1);
            i = j + 1;
            found = true;
            break;
          }
          if (text[j] === "\n") {
            break;
          }
        }
        if (!found) {
          result += text[i];
          i++;
        }
        continue;
      }

      if (text.startsWith("$$", i)) {
        const closeIdx = text.indexOf("$$", i + 2);
        if (closeIdx !== -1) {
          const tex = text.slice(i + 2, closeIdx);
          const source = text.slice(i, closeIdx + 2);
          const idx = formulas.length;
          formulas.push({ tex, display: true, source });
          result += "\u0002" + idx + "\u0003";
          i = closeIdx + 2;
          continue;
        }
      }

      if (text.startsWith("\\[", i)) {
        const closeIdx = text.indexOf("\\]", i + 2);
        if (closeIdx !== -1) {
          const tex = text.slice(i + 2, closeIdx);
          const source = text.slice(i, closeIdx + 2);
          const idx = formulas.length;
          formulas.push({ tex, display: true, source });
          result += "\u0002" + idx + "\u0003";
          i = closeIdx + 2;
          continue;
        }
      }

      if (text.startsWith("\\(", i)) {
        const closeIdx = text.indexOf("\\)", i + 2);
        if (closeIdx !== -1) {
          const tex = text.slice(i + 2, closeIdx);
          const source = text.slice(i, closeIdx + 2);
          const idx = formulas.length;
          formulas.push({ tex, display: false, source });
          result += "\u0002" + idx + "\u0003";
          i = closeIdx + 2;
          continue;
        }
      }

      if (
        text[i] === "$" &&
        (i === 0 || (text[i - 1] !== "\\" && text[i - 1] !== "$")) &&
        i + 1 < len &&
        text[i + 1] !== " " &&
        text[i + 1] !== "$"
      ) {
        let found = false;
        for (let j = i + 2; j < len; j++) {
          if (text[j] === "\n") {
            break;
          }
          if (
            text[j] === "$" &&
            (j === 0 || (text[j - 1] !== "\\"))
          ) {
            if (
              (j === 0 || (text[j - 1] !== " " && text[j - 1] !== "\\")) &&
              (j + 1 >= len || !/[0-9]/.test(text[j + 1]))
            ) {
              const tex = text.slice(i + 1, j);
              const source = text.slice(i, j + 1);
              const idx = formulas.length;
              formulas.push({ tex, display: false, source });
              result += "\u0002" + idx + "\u0003";
              i = j + 1;
              found = true;
            }
            break;
          }
        }
        if (!found) {
          result += text[i];
          i++;
        }
        continue;
      }

      result += text[i];
      i++;
    }

    return { text: result, formulas };
  }

  function render(html, formulas) {
    return html.replace(/\u0002(\d+)\u0003/g, function (match, numStr) {
      const index = parseInt(numStr, 10);
      const formula = formulas[index];
      if (!formula) {
        return match;
      }

      const key = (formula.display ? "true" : "false") + "\u0000" + formula.tex;

      if (cache.has(key)) {
        return cache.get(key);
      }

      const katex = window.katex;
      if (!katex) {
        return escapeHtml(formula.source);
      }

      try {
        const rendered = katex.renderToString(formula.tex, {
          displayMode: formula.display,
          throwOnError: true,
        });
        cache.set(key, rendered);
        return rendered;
      } catch (_e) {
        return escapeHtml(formula.source);
      }
    });
  }

  window.MathText = { protect, render };
})();