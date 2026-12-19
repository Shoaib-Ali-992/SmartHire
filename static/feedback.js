// Render a small, text-only subset of Markdown. Only these templates produce markup.
// Model text never supplies HTML, element names, links, images, or style attributes.
const feedbackView = (() => {
  function normalize(value) {
    return String(value ?? '').replace(/\r\n?/g, '\n')
      .replace(/&#(?:0*32|x0*20);|&nbsp;|\u00a0/gi, ' ')
      .replace(/\\([#*_\x60>.-])/g, '$1');
  }

  function inline(value) {
    const escaped = e(normalize(value));
    return escaped.replace(/(\x60|\*\*|__|\*)([^\n*_\x60]+?)\1/g, (_, mark, text) => {
      if (mark === '\x60') return '<code>' + text + '</code>';
      if (mark === '*') return '<em>' + text + '</em>';
      return '<strong>' + text + '</strong>';
    });
  }

  function plain(value) {
    const el = document.createElement('span');
    el.innerHTML = inline(value);
    return el.textContent.trim();
  }

  const listLine = /^(\s*)(?:(\d{1,4})[.)]|[-*+•])\s+(.+)$/;
  const turn = /^(?:\d+[.)]\s*)?(?:\*\*)?(Q|Question|A|Answer|Sample answer|Follow[- ]?up|سوال|جواب|प्रश्न|उत्तर)\s*(?:>|:|：|&gt;)(?:\*\*)?\s*(.+)$/i;
  const splitRule = /^(?:-{3,}|\*{3,}|_{3,})$/;

  function part(line) {
    const match = line.match(turn);
    if (!match) return null;
    const key = match[1].toLowerCase();
    const type = ['q','question','سوال','प्रश्न'].includes(key) ? 'question' :
      key.startsWith('follow') ? 'follow' : 'answer';
    return {type, text: match[2]};
  }

  function questions(value, saved = []) {
    const all = normalize(value).split('\n').map(line => part(line.trim()))
      .filter(item => item?.type === 'question').map(item => item.text);
    return [...new Set([...all, ...saved].map(plain).filter(Boolean))].slice(0,20);
  }

  function fields(data) {
    const result = {...data};
    if (Array.isArray(data.interview_questions)) {
      const shown = new Set(questions(data.resume_summary));
      const remaining = data.interview_questions.filter(q => !shown.has(plain(q)));
      if (remaining.length) result.interview_questions = remaining;
      else delete result.interview_questions;
    }
    return result;
  }

  function render(value) {
    const lines = normalize(value).split('\n');
    const blocks = [];
    let index = 0, questionNumber = 0;
    function list(first, depth) {
      const indent = first[1].length;
      const tag = first[2] ? 'ol' : 'ul';
      const start = first[2] && Number(first[2]) !== 1 ? ' start="' + Number(first[2]) + '"' : '';
      const items = [];
      while (index < lines.length) {
        const item = lines[index].match(listLine);
        if (!item || item[1].length !== indent || !!item[2] !== !!first[2]) break;
        index++;
        let body = inline(item[3]);
        while (index < lines.length) {
          if (!lines[index].trim()) { index++; continue; }
          const next = lines[index].match(listLine);
          if (next && next[1].length > indent && depth < 5) {
            body += list(next, depth + 1);
          } else if (!next && lines[index].search(/\S/) > indent && !splitRule.test(lines[index].trim())) {
            body += '<br>' + inline(lines[index++].trim());
          } else break;
        }
        items.push('<li dir="auto">' + body + '</li>');
      }
      return '<' + tag + ' dir="auto"' + start + '>' + items.join('') + '</' + tag + '>';
    }

    while (index < lines.length) {
      const raw = lines[index], line = raw.trim();
      const first = raw.match(listLine);
      if (first && !part(line)) { blocks.push(list(first, 0)); continue; }
      index++;
      if (!line) continue;
      if (splitRule.test(line)) {
        if (blocks.length && blocks.at(-1) !== '<hr>') blocks.push('<hr>');
        continue;
      }
      const heading = line.match(/^#{1,6}\s+(.+?)(?:\s+#+)?$/);
      const label = line.match(/^\*\*([^*]+)\*\*$/);
      const role = part(line);
      if (heading) {
        blocks.push('<h4 dir="auto">' + inline(heading[1]) + '</h4>');
      } else if (role) {
        const names = urdu ? ['سوال', 'جواب', 'ضمنی سوال'] : ['Question', 'Answer', 'Follow-up'];
        const title = role.type === 'question' ? names[0] + ' ' + (++questionNumber) :
          role.type === 'answer' ? names[1] : names[2];
        blocks.push('<div class="fb-turn fb-' + role.type + '"><strong class="fb-tag">' +
          title + '</strong><p dir="auto">' + inline(role.text) + '</p></div>');
      } else if (label) {
        const tag = /[:：]$/.test(label[1]) ? 'h5' : 'h4';
        blocks.push('<' + tag + ' dir="auto">' + inline(label[1]) + '</' + tag + '>');
      } else {
        blocks.push('<p dir="auto">' + inline(line.replace(/^>\s+/, '')) + '</p>');
      }
    }
    if (blocks.at(-1) === '<hr>') blocks.pop();
    return '<div class="fb-text" dir="auto">' + blocks.join('') + '</div>';
  }

  // Preserve list numbering and spacing when downloading or copying a rendered answer.
  function text(root) {
    function walk(node, depth) {
      if (node.nodeType === 3) return node.nodeValue;
      if (node.nodeType !== 1 || node.matches('button,script,style')) return '';
      if (node.matches('br,hr')) return '\n';
      if (node.matches('ol,ul')) {
        return '\n' + [...node.children].map((child, i) => {
          const bullet = node.tagName === 'OL' ? (node.start + i) + '. ' : '• ';
          return '  '.repeat(depth) + bullet + walk(child, depth + 1).trim();
        }).join('\n') + '\n';
      }
      const body = [...node.childNodes].map(child => walk(child, depth)).join('');
      if (node.matches('.fb-tag,summary strong')) return body + '\n';
      if (node.matches('h3,h4,h5,summary,p,.rc-section,.fb-turn')) return '\n' + body.trim() + '\n';
      return body;
    }
    return walk(root, 0).replace(/\n[ \t]*\n(?:\s*\n)*/g, '\n\n').trim();
  }
  return {render, inline, plain, fields, questions, text};
})();
