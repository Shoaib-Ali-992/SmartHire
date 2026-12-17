// Preserve the posting's criteria and ordering for a comparable core interview.
function buildInterview(candidate) {
  const posting = candidate.interview || getJob(candidate.jobId);
  const skills = posting?.skills || [];
  const first = skills[0] || 'a key skill for this role';
  const second = skills[1] || first;
  const title = posting?.title || candidate.jobTitle || 'this role';
  const core = [
    {
      label: 'Applied skill', question: `Describe a piece of work where you used ${first}. What was your responsibility?`,
      follow: 'What alternative did you consider, and how did you check your result?',
      evidence: 'An identifiable contribution, a justified choice and a concrete check of the outcome.',
    },
    {
      label: 'Problem solving', question: `In the ${title} role, a task involving ${second} starts giving unexpected results. How would you investigate?`,
      follow: 'What would you check first, and how would you confirm the fix?',
      evidence: 'Clarifying questions, a logical sequence, a way to test assumptions and a plan to communicate risk.',
    },
    {
      label: 'Collaboration', question: 'Tell me about a time a teammate disagreed with your approach. What did you do?',
      follow: 'How did the team reach a decision? What would you do differently now?',
      evidence: 'A specific situation, respectful listening, personal actions and an observable outcome.',
    },
  ];
  const probes = [...(candidate.interview?.probes || [])];
  if (!probes.length) {
    probes.push(`Choose an example involving ${candidate.skills[0] || first}. What did you personally produce?`);
    probes.push(`Which step took the most effort, and how did you know it worked?`);
  }
  if (candidate.missing.length) {
    probes.push(`The resume did not explicitly mention ${candidate.missing[0]}. Have you worked with it or a comparable method? You can use a course or personal project.`);
  }
  return { name: candidate.name, title, core, probes, source: candidate.source || 'Structured guide',
    highlights: candidate.insights?.highlights || [] };
}

let interviewSheet = null;
const anchors = [
  '1 · No relevant example after clarification',
  '2 · Partial example with unclear ownership',
  '3 · Clear contribution and a reasonable approach',
  '4 · Strong reasoning with evidence of results',
  '5 · Detailed trade-offs, verification and learning',
];

async function openInterview(id) {
  const record = getCandidate(id);
  if (!record || role !== 'recruiter' || record.score == null) return;
  const version = formVersion;
  const extra = demo ? {} : await api('/applications/' + id);
  if (version !== formVersion || role !== 'recruiter' || !getCandidate(id)) return;
  const guide = buildInterview({ ...record, ...extra });
  interviewSheet = guide;
  showDialog('Interview guide', guide.name + ' · ' + guide.title, `
    <div class="dialog-main interview-sheet">
      <section class="guide-intro">
        <h3>${icon('clock')} 30-minute interview</h3>
        <p>Start with introductions (3 min). Ask the same core questions in order (18 min), clarify resume evidence (5 min) and leave time for their questions (4 min).</p>
        <p>Use the same scoring criteria for everyone in this role. Accept relevant examples from study, work or volunteering.</p>
      </section>
      <h3>Core questions</h3>
      ${guide.core.map((item,i) => `<section class="guide-card">
        <span>${i+1} · ${item.label}</span>
        <h3>${escapeHtml(item.question)}</h3>
        <p><strong>Follow up</strong> · ${escapeHtml(item.follow)}</p>
        <p><strong>Listen for</strong> · ${escapeHtml(item.evidence)}</p>
        <details><summary>Record evidence and rating</summary>
          <label class="field">Evidence from the answer<textarea rows="2" data-answer maxlength="1500" placeholder="Write job-related observations only"></textarea></label>
          <label class="field">Rating for ${item.label.toLowerCase()}<select data-rating>
            <option value="">Unrated</option>${anchors.map(text => option(text, text, '')).join('')}
          </select></label>
        </details>
      </section>`).join('')}
      <section class="guide-card personalized">
        <span>${icon('stars')} ${escapeHtml(guide.source)}</span>
        <h3>Resume follow-ups</h3>
        <p>Pick one or two to clarify a claim or ask about missing evidence. A missing keyword alone cannot establish proficiency.</p>
        ${guide.highlights.length ? `<blockquote>“${escapeHtml(guide.highlights[0])}”</blockquote>` : ''}
        <ol>${guide.probes.map(text => `<li>${escapeHtml(text)}</li>`).join('')}</ol>
      </section>
      <p>Review the evidence yourself before changing a status. Avoid personal or protected characteristics.</p>
      <p>Save your evaluation to the private history or download a scorecard before closing.</p>
    </div>`,
    button('Back to candidate','candidate','arrow-left','secondary',id) +
    tool('Save evaluation','evaluate','check2','btn secondary',id) +
    button('Download scorecard','export-interview','download','primary'));
  dialog.dataset.guide = id;
  dialog.scrollTop = 0;
}

function exportInterview() {
  const guide = interviewSheet;
  if (!guide || !getCandidate(dialog.dataset.guide)) return;
  const notes = dialog.querySelectorAll('[data-answer]');
  const ratings = dialog.querySelectorAll('[data-rating]');
  const body = [
    'SmartHire | Structured interview', guide.title, guide.name, new Date().toISOString().slice(0,10),
    '', '3 min introduction | 18 min core questions | 5 min resume | 4 min candidate questions',
    'Use the same core questions and evaluation criteria for this role.', '',
    ...guide.core.flatMap((item,i) => [
      (i+1)+'. '+item.label, item.question, 'Follow up: '+item.follow, 'Listen for: '+item.evidence,
      'Evidence: '+(notes[i].value || '___________________'), 'Rating: '+(ratings[i].value || 'Unrated'), '',
    ]),
    'Rating guide', ...anchors, '', 'Clarifying questions for the resume', ...guide.probes,
    '', 'Source: '+guide.source, 'Keep this document confidential. A person makes the hiring decision.',
  ];
  saveReport(new Blob([body.join('\n')],{type:'text/plain;charset=utf-8'}), 'smarthire-interview-scorecard.txt');
}
