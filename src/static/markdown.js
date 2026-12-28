window.MD = (function () {
  function renderInline(escaped) {
    // Code spans are extracted to placeholders first so the bold/em/link
    // passes cannot reformat their contents (`a**b**c` must stay literal).
    var codes = [];
    var out = escaped.replace(/`([^`\n]+)`/g, function (m, body) {
      codes.push('<code>' + body + '</code>');
      return '\u0000' + (codes.length - 1) + '\u0000';
    });
    out = out
      .replace(/\*\*([^*\n][^*]*?)\*\*/g, '<strong>$1</strong>')
      .replace(/(^|[\s(])\*([^*\s][^*\n]*?)\*(?=[\s.,;:!?)]|$)/g, '$1<em>$2</em>')
      .replace(/\[([^\]]+)\]\((https?:[^)\s"]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    return out.replace(/\u0000(\d+)\u0000/g, function (m, i) { return codes[i]; });
  }

  function renderListItems(items) {
    var out = '';
    var open = [];
    for (var k = 0; k < items.length; k++) {
      var it = items[k];
      var tag = it.ord ? 'ol' : 'ul';
      var depth = it.lvl + 1;
      while (open.length > depth) { out += '</' + open.pop() + '>'; }
      if (open.length === depth && open[open.length - 1] !== tag && it.lvl === 0) {
        out += '</' + open.pop() + '>';
      }
      while (open.length < depth) { out += '<' + tag + '>'; open.push(tag); }
      out += (it.ord && it.num ? '<li value="' + it.num + '">' : '<li>') + renderInline(it.text) + '</li>';
    }
    while (open.length) { out += '</' + open.pop() + '>'; }
    return out;
  }

  function tableCells(line) {
    return line.trim().replace(/^\|/, '').replace(/(^|[^\\])\|$/, '$1').split(/(?<!\\)\|/)
      .map(function (c) { return c.trim().replace(/\\\|/g, '|'); });
  }

  // The line under a table's headings, like |---|:---:|. Returns each column's
  // alignment, or null when these two lines do not start a table.
  function tableColumns(head, rule) {
    if (!rule || head.indexOf('|') === -1 || !/^[\s|:-]+$/.test(rule) || rule.indexOf('|') === -1) return null;
    var marks = tableCells(rule);
    if (marks.length !== tableCells(head).length || !marks.every(function (c) { return /^:?-+:?$/.test(c); })) return null;
    return marks.map(function (c) {
      return c.slice(-1) !== ':' ? '' : c.charAt(0) === ':' ? ' class="mid"' : ' class="end"';
    });
  }

  function renderRow(tag, line, columns) {
    var cells = tableCells(line);
    return '<tr>' + columns.map(function (at, c) {
      return '<' + tag + at + '>' + renderInline(cells[c] || '') + '</' + tag + '>';
    }).join('') + '</tr>';
  }

  function renderBlocks(escaped) {
    var lines = escaped.split('\n');
    var out = '';
    var para = [];
    var i, m;

    function flushPara() {
      if (para.length) {
        out += '<p>' + para.join('<br>') + '</p>';
        para = [];
      }
    }

    for (i = 0; i < lines.length; i++) {
      var line = lines[i];

      if (/^```/.test(line)) {
        flushPara();
        const info = line.slice(3).trim();
        const code = [];
        i++;
        while (i < lines.length && !/^```/.test(lines[i])) { code.push(lines[i]); i++; }
        let painted = code.join('\n');
        if (window.CodeColours) {
          painted = window.CodeColours.paint(painted, info);
        }
        out += '<div class="code-block"><button type="button" class="copy-btn">copy</button><pre><code>' + painted + '</code></pre></div>';
        continue;
      }

      m = tableColumns(line, lines[i + 1]);
      if (m) {
        flushPara();
        out += '<div class="md-table"><table data-testid="reply-table"><thead>' + renderRow('th', line, m) + '</thead><tbody>';
        for (i += 2; i < lines.length && lines[i].indexOf('|') !== -1; i++) out += renderRow('td', lines[i], m);
        i--;
        out += '</tbody></table></div>';
        continue;
      }

      m = line.match(/^(#{1,6})\s+(.*)$/);
      if (m) {
        flushPara();
        out += '<div class="md-h md-h' + m[1].length + '">' + renderInline(m[2]) + '</div>';
        continue;
      }

      if (/^\s*([-*_])\s*\1\s*\1[\s\-*_]*$/.test(line)) {
        flushPara();
        out += '<hr>';
        continue;
      }

      if (/^&gt;\s?/.test(line)) {
        flushPara();
        var quote = [];
        while (i < lines.length && /^&gt;\s?/.test(lines[i])) {
          quote.push(renderInline(lines[i].replace(/^&gt;\s?/, '')));
          i++;
        }
        i--;
        out += '<blockquote>' + quote.join('<br>') + '</blockquote>';
        continue;
      }

      m = line.match(/^(\s*)([-*+]|\d+[.)])\s+(.*)$/);
      if (m) {
        flushPara();
        var items = [];
        while (i < lines.length) {
          if (lines[i].trim() === '' && i + 1 < lines.length &&
              /^(\s*)([-*+]|\d+[.)])\s+/.test(lines[i + 1])) {
            i++;
            continue;
          }
          var lm = lines[i].match(/^(\s*)([-*+]|\d+[.)])\s+(.*)$/);
          if (!lm) break;
          items.push({
            lvl: lm[1].length >= 2 ? 1 : 0,
            ord: /\d/.test(lm[2].charAt(0)),
            num: parseInt(lm[2], 10) || 0,
            text: lm[3]
          });
          i++;
        }
        i--;
        out += renderListItems(items);
        continue;
      }

      if (line.trim() === '') {
        flushPara();
        continue;
      }
      para.push(renderInline(line));
    }
    flushPara();
    return out;
  }

  function stripThink(text) {
    var OPEN_TAG = '<' + 'think>';
    var CLOSE_TAG = '</' + 'think>';
    var escapedOpen = OPEN_TAG.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    var escapedClose = CLOSE_TAG.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    var pattern = escapedOpen + '.*?' + escapedClose;
    text = text.replace(new RegExp(pattern, 'gs'), '');
    var pattern2 = escapedOpen + '.+$';
    text = text.replace(new RegExp(pattern2, 's'), '');
    return text;
  }

  function renderThink(text) {
    text = text.replace(/<\/think>\s*<think>/g, '');
    var html = '';
    var parts = text.split(/(<think>|<\/think>)/);
    var inThink = false;
    for (var i = 0; i < parts.length; i++) {
      var part = parts[i];
      if (part === '<' + 'think>') { inThink = true; continue; }
      if (part === '</' + 'think>') { inThink = false; continue; }
      let formulas = null;
      let source = part;
      if (!inThink && window.MathText) {
        const protected_ = window.MathText.protect(part);
        source = protected_.text;
        formulas = protected_.formulas;
      }
      // Quotes too: a code span inside a link URL lands in the href attribute,
      // where a bare quote would let a reply add its own event handlers.
      var escaped = source.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
      if (inThink) {
        html += '<span class="think-content" data-testid="think-content">' + escaped.replace(/^\s+|\s+$/g, '') + '</span>';
      } else {
        var visiblePart = escaped.replace(/^\s+|\s+$/g, '');
        if (visiblePart !== '') {
          let rendered = renderBlocks(visiblePart);
          if (formulas && window.MathText) {
            rendered = window.MathText.render(rendered, formulas);
          }
          html += '<div class="md">' + rendered + '</div>';
        }
      }
    }
    return html;
  }

  return {
    inline: renderInline,
    blocks: renderBlocks,
    listItems: renderListItems,
    stripThink: stripThink,
    renderThink: renderThink
  };
})();
