// Render a small, text-only subset of Markdown. Only these templates produce markup.
// Model text never supplies HTML, element names, links, images, or style attributes.
const feedbackView = (() => {
  function normalize(value) {
    return String(value ?? '').replace(/\r\n?/g, '\n')
      .replace(/&#(?:0*32|x0*20);|&nbsp;|\u00a0/gi, ' ')
      .replace(/\\([#*_\x60>.-])/g, '$1');
  }

  // Normalise transport artefacts in older replies without evaluating HTML or URLs.
  function linesFor(value) {
    let s = normalize(value).trim();
    if (/^```(?:md|markdown|text|plaintext)?[ \t]*\n[\s\S]*\n```$/i.test(s))
      s = s.slice(s.indexOf('\n')+1,-3);
    if ((!s.includes('\n') && s.includes('\\n')) || /\\n(?:\\n|#{1,5} |[-•*] |\d+[.)] )/.test(s))
      s = s.replace(/\\(?:r\\n|n)/g, '\n');
    return s.replace(/<br\s*\/?>/gi,'\n')
      .replace(/<h[1-6]>/gi,'\n### ').replace(/<\/h[1-6]>/gi,'\n')
      .replace(/<\/?(?:b|strong)>/gi,'**')
      .replace(/<li>/gi,'\n- ').replace(/<\/?(?:p|ul|ol)>|<\/li>/gi,'\n')
      .replace(/[\t ]+(?=#{2,6}[ \t]+)/g,'\n')
      .replace(/(\S)[ \t]+(?=[•▪●◦‣][ \t]+)/g,'$1\n')
      .replace(/([:：](?:\*\*)?)[ \t]+(?=(?:1[.)]|[-+*])\s)/g,'$1\n')
      .replace(/^(?:[ \t]*1[.)]\s+).+$/gm,line=>line.replace(/[ \t]+(?=[2-9][.)] [^\d])/g,'\n'))
      .replace(/([.?!؟۔])[ \t]+(?=(?:Q>|A>|Follow-up:|\*\*(?:Before|After|Why):\*\*) )/gi,'$1\n')
      .split('\n').map(line=>line.replace(/\t/g,'  ').trimEnd());
  }

  function splitCells(line) {
    return line.trim().replace(/^\||\|$/g,'').split(/(?<!\\)\|/).map(x=>x.trim().replace(/\\\|/g,'|'));
  }
  function readTable(lines,i) {
    if(!lines[i].includes('|') || !lines[i+1]?.includes('|')) return;
    const header=splitCells(lines[i]), rules=splitCells(lines[i+1]);
    if(header.length<2 || header.length>16 || header.length!==rules.length ||
       !rules.every(cell=>/^:?-{2,}:?$/.test(cell)))return;
    const body=[];
    let end=i+2;
    while(end<lines.length && lines[end].includes('|')){
      const cells=splitCells(lines[end]);
      if(cells.length!==header.length) break;
      body.push('<tr>'+cells.map(x=>'<td dir="auto">'+inline(x)+'</td>').join('')+'</tr>');
      end++;
    }
    const titles=header.map(x=>'<th scope="col" dir="auto">'+inline(x)+'</th>').join('');
    return {end,html:'<div class="fb-table" role="region" aria-label="Comparison" tabindex="0"><table><thead><tr>'+
      titles+'</tr></thead><tbody>'+body.join('')+'</tbody></table></div>'};
  }

  function formattedList(items, ordered=false){
    const tag=ordered?'ol':'ul';
    return '<'+tag+' class="fb-list" dir="auto">'+items.map(item=>{
      const cleaned=normalize(item).trim().replace(/^(?:\d+[.)]|[-*+•▪●◦‣–])\s+/,'');
      return '<li dir="auto">'+render(cleaned)+'</li>';
    }).join('')+'</'+tag+'>';
  }

  const editLine=/^(?:\*\*)?(Before|After|Original|Revised|Why(?: it works)?|پہلے|بعد میں|وجہ)(?:\*\*)?[:：](?:\*\*)?\s+(.+)$/i;
  const sectionName=/^(?:strengths|summary|overview|priorities|weaknesses|improvements|recommendations|action plan|key changes|next steps|interview (?:questions|practice)|skills? gaps?|missing (?:skills|evidence)|ats (?:checks?|readability|feedback)|خلاصہ|خوبیاں|کمزوریاں|تجاویز|اگلے اقدامات)[:：]?$/i;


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

  const listLine = /^(\s*)(?:(\d{1,4})[.)]|[-*+•▪●◦‣–])\s+(.+)$/;
  const turn = /^(?:#{1,6}\s*|[-•*]\s+)?(?:\d+[.)]\s*)?(?:\*\*)?(Q|Question|A|Answer|Sample answer|Follow[- ]?up|سوال|جواب|ضمنی سوال|प्रश्न|उत्तर)\s*(?:\d{1,3}|[۰-۹]{1,3})?(?:\*\*)?\s*(?:>|:|：|&gt;)(?:\*\*)?\s*(.+)$/i;
  const splitRule = /^(?:-{3,}|\*{3,}|_{3,})$/;

  function part(line) {
    const match = line.match(turn);
    if (!match) return null;
    const key = match[1].toLowerCase();
    const type = ['q','question','سوال','प्रश्न'].includes(key) ? 'question' :
      (key.startsWith('follow') || key==='ضمنی سوال') ? 'follow' : 'answer';
    return {type, text: match[2]};
  }

  function questions(value, saved = []) {
    const all = linesFor(value).map(line => part(line.trim()))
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
    const lines = linesFor(value);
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
      const table=readTable(lines,index);
      if(table){ blocks.push(table.html);index=table.end;continue; }
      const first = raw.match(listLine);
      if (first && !part(line)) { blocks.push(list(first, 0)); continue; }
      index++;
      if (!line) continue;
      if (splitRule.test(line)) {
        if (blocks.length && blocks.at(-1) !== '<hr>') blocks.push('<hr>');
        continue;
      }
      const heading = line.match(/^(?:#{1,6}\s+|#{2,6}(?=[^\s#]))(.+?)(?:\s+#+)?$/);
      const label = line.match(/^\*\*([^*]+)\*\*$/);
      const role = part(line);
      const edit = line.match(editLine);
      if(edit) {
        const kind = /^(before|original|پہلے)$/i.test(edit[1]) ? 'before' : /^(why|وجہ)/i.test(edit[1]) ? 'why' : 'after';
        blocks.push('<div class="fb-edit fb-'+kind+'"><strong class="fb-tag">'+e(edit[1])+'</strong><p dir="auto">'+inline(edit[2])+'</p></div>');
      } else if (heading && !role) {
        blocks.push('<h4 dir="auto">' + inline(heading[1]) + '</h4>');
      } else if (role) {
        const names = urdu ? ['سوال', 'جواب', 'ضمنی سوال'] : ['Question', 'Answer', 'Follow-up'];
        const title = role.type === 'question' ? names[0] + ' ' + (++questionNumber) :
          role.type === 'answer' ? names[1] : names[2];
        blocks.push('<div class="fb-turn fb-' + role.type + '"><strong class="fb-tag">' +
          title + '</strong><p dir="auto">' + inline(role.text) + '</p></div>');
      } else if (sectionName.test(line) ||
                 (/^.{1,76}[:：]$/.test(line) && listLine.test(lines[index]||''))) {
        blocks.push('<h4 dir="auto">'+inline(line)+'</h4>');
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
      if (node.matches('tr')) return [...node.children].map(cell=>walk(cell,depth).trim()).join(' | ')+'\n';
      if (node.matches('br,hr')) return '\n';
      if (node.matches('ol,ul')) {
        return '\n' + [...node.children].map((child, i) => {
          const bullet = node.tagName === 'OL' ? (node.start + i) + '. ' : '• ';
          return '  '.repeat(depth) + bullet + walk(child, depth + 1).trim();
        }).join('\n') + '\n';
      }
      const body = [...node.childNodes].map(child => walk(child, depth)).join('');
      if (node.matches('.fb-tag,summary strong')) return body + '\n';
      if (node.matches('h3,h4,h5,summary,p,.rc-section,.fb-turn,.fb-edit,.fb-table')) return '\n' + body.trim() + '\n';
      return body;
    }
    return walk(root, 0).replace(/\n[ \t]*\n(?:\s*\n)*/g, '\n\n').trim();
  }
  return {render, inline, plain, fields, questions, text, formattedList};
})();
