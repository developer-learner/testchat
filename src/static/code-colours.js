const cache = new Map();

function paint(code, info) {
  if (cache.size >= 300) {
    cache.clear();
  }

  const language = info.split(/\s+/)[0].toLowerCase();

  if (!language) {
    return code;
  }

  const cacheKey = JSON.stringify([language, code]);
  if (cache.has(cacheKey)) {
    return cache.get(cacheKey);
  }

  let result = code;

  try {
    const hljs = window.hljs;
    if (hljs && typeof hljs.getLanguage === 'function' && hljs.getLanguage(language)) {
      const text = code
        .replace(/&quot;/g, '"')
        .replace(/&gt;/g, '>')
        .replace(/&lt;/g, '<')
        .replace(/&amp;/g, '&');

      if (typeof hljs.highlight === 'function') {
        result = hljs.highlight(text, { language: language, ignoreIllegals: true }).value;
      }
    }
  } catch (e) {
    result = code;
  }

  cache.set(cacheKey, result);
  return result;
}

window.CodeColours = { paint };