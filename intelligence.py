"""Private, local semantic retrieval and interview coaching. No model downloads at run time."""
from functools import lru_cache
import logging
import os
from pathlib import Path
import re
from threading import Lock

from coaching import IMPACT_MEASURE

MODEL = Path(__file__).resolve().parent / 'model'
LOCK = Lock()
LOG = logging.getLogger('smarthire.analysis')
# A sentence embedding selects an interview topic and a real quote. Similarity is
# never used as a hiring score or as proof of a skill.
TOPICS = [
    ('Software development, programming, testing a web application, APIs, engineering',
     'How did you verify that your implementation handled an unexpected input?',
     'Describe the inputs, the failure you anticipated, a test and its actual result.',
     'What would you monitor after releasing the change?'),
    ('Research, product design, Figma, prototypes, customer experience and accessibility',
     'What did you change after seeing how someone used your design?',
     'Explain the user need, what you observed, two possible changes and how you checked the result.',
     'How would you include people who use assistive technology?'),
    ('Data reporting, SQL, dashboards, spreadsheet analysis, machine learning, statistics',
     'How did you check that the data supported your conclusion?',
     'Name the source, a possible bias or data error, one validation step and the decision it informed.',
     'How would you explain the uncertainty to a nontechnical colleague?'),
    ('Customer service, support, sales, marketing, clients, communication and negotiation',
     'Describe a time a customer needed something you could not immediately deliver.',
     'Explain how you clarified the need, set expectations, offered options and followed up.',
     'What signal told you the problem was resolved?'),
    ('Operations, project planning, logistics, administration, scheduling and coordination',
     'How did you decide what to prioritize when a deadline or dependency moved?',
     'Give the constraints, who depended on the work, the order you chose and the outcome.',
     'Which part of the plan would you change next time?'),
    ('Finance, accounting, audit, budgeting, reconciliation, costs and financial statements',
     'How would you investigate an unexpected difference between two reports?',
     'Check scope, dates and definitions. Trace one discrepancy and explain how you would record the correction.',
     'What control would prevent this from happening again?'),
]
ACTION = re.compile(r'^(?:built|led|created|improved|increased|reduced|developed|deployed|managed|designed|'
                    r'analy[sz]ed|implemented|coordinated|organized|delivered|tested|supported|resolved|'
                    r'conducted|wrote|maintained|trained|automated|launched|collaborated|planned|prepared|'
                    r'optimized|reconciled|researched|presented|achieved|mentored|processed|produced|assisted)\b', re.I)


@lru_cache(maxsize=1)
def model():
    import onnxruntime as ort
    from tokenizers import Tokenizer
    tokenizer = Tokenizer.from_file(str(MODEL / 'tokenizer.json'))
    tokenizer.enable_padding(pad_id=0, pad_token='[PAD]')
    tokenizer.enable_truncation(max_length=128)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(MODEL / 'model_quint8_avx2.onnx'), options,
                                   providers=['CPUExecutionProvider'])
    return session, tokenizer


def embed(sentences):
    import numpy as np
    session, tokenizer = model()
    with LOCK:
        encoded = tokenizer.encode_batch(sentences)
        ids = np.array([s.ids for s in encoded], dtype=np.int64)
        mask = np.array([s.attention_mask for s in encoded], dtype=np.int64)
        hidden, = session.run(None, {'input_ids': ids, 'attention_mask': mask,
                                     'token_type_ids': np.zeros_like(ids)})
    pooled = (hidden * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
    return pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-9)


def insights(job, sections, text):
    work = sections['experience'] + sections['projects']
    def suitable(line):
        return len(line.split()) >= 5 and 'withheld]' not in line and len(line) <= 280
    lines = list(dict.fromkeys(line for line in work if suitable(line)))[:18]
    if not lines:
        lines = [line.strip() for line in text.splitlines() if suitable(line)][:12]
    if os.getenv('SH_LOCAL_AI', '1') == '0':
        return {}
    query = job['title'] + ' ' + ', '.join(job['skills']) + ' ' + job.get('description', '')[:380]
    if not job['skills']:
        query += ' ' + ' '.join(sections['skills'][:3] + lines[:2])
    try:
        vectors = embed([query] + [entry[0] for entry in TOPICS] + lines)
        topics = vectors[1:1+len(TOPICS)] @ vectors[0]
        evidence = vectors[1+len(TOPICS):] @ vectors[0]
        selection = [lines[i] for i in evidence.argsort()[::-1][:2] if evidence[i] >= .15]
        result = {'model': 'MiniLM', 'highlights': selection}
        if float(topics.max()) >= .28:
            _, question, outline, probe = TOPICS[int(topics.argmax())]
            result['exercise'] = {'type': 'Applied skills', 'question': question,
                                  'outline': outline, 'follow_up': probe}
        return result
    except Exception as error:
        # A damaged installation must not make the original file unavailable.
        LOG.warning('Local semantic analysis unavailable (%s)', type(error).__name__)
        return {}


def general_feedback(sections, details):
    """A standalone review measures the writing. No comparison with other people."""
    examples = [x for x in sections['experience'] + sections['projects']
                if len(x.split()) >= 5 and 'withheld]' not in x]
    actions = sum(bool(ACTION.search(x)) for x in examples)
    impact = sum(bool(IMPACT_MEASURE.search(x)) for x in examples)
    found = [name for name in ('skills', 'education', 'experience', 'projects') if sections[name]]
    criteria = [
        ('Organization', 10 * min(3, len(found)), 30,
         'Sections found: ' + (', '.join(found) or 'none') + '. Up to three count.'),
        ('Work or project examples', 15 * min(2, len(examples)), 30,
         f'{len(examples)} examples with at least five words in Experience or Projects.'),
        ('Action-led writing', 10 * min(2, actions), 20,
         f'{actions} examples start with a recognized action verb.'),
        ('Measurable outcomes', 10 * min(2, impact), 20,
         f'{impact} examples include a recognized measure of scale or impact.'),
    ]
    details['rating'] = {
        'score': sum(c[1] for c in criteria),
        'criteria': [dict(label=l, earned=e, max=m, note=n) for l, e, m, n in criteria],
    }
    improvements = []
    if len(found) < 3:
        improvements.append(('Make sections easy to find', 'Use plain headings for Skills, Education and relevant work or projects.',
                             'Projects · [project name] · [dates]'))
    if len(examples) < 2:
        improvements.append(('Describe your contribution', 'Add a second example from coursework, a project or a job. Explain your own part.',
                             'Built [deliverable] with [method] to solve [problem].'))
    if actions < 2:
        improvements.append(('Lead with an action', 'Replace a duty list with what you personally did. Choose a verb that accurately describes your part.',
                             'Designed [solution] for [audience] and verified it by [method].'))
    if impact < 2:
        improvements.append(('Show a verifiable outcome', 'Include scale, time saved or a quality measure when you can substantiate it. Otherwise describe a concrete result.',
                             'Reduced [task time] from [before] to [after] by [change].'))
    improvements += [
        ('Prioritize the strongest example', 'Move a relevant project above routine tasks. Name the problem, your decision and its result.',
         'Solved [problem] by [choice], which enabled [outcome].'),
        ('Match the role', 'Review the posting and give evidence for each skill you have actually used.',
         'Used [skill] on [task] and checked the result with [test].'),
        ('Check readability', 'Use consistent dates and short bullets. Verify that the exported text reads in the intended order.',
         '[Project] · [month and year] · [contribution]'),
    ]
    details['edits'] = [dict(title=a, action=b, example=c) for a, b, c in improvements[:3]]


def finish_coaching(job, sections, coaching, signal):
    if not job['skills']:
        general_feedback(sections, coaching)
        questions = coaching['practice']
        if 'a core skill' in questions[0]['question']:
            questions[0].update(question='Walk me through a piece of work you are proud of. What did you personally change?',
                                outline='Give the initial problem, one decision, how you checked your work and the outcome.')
        if 'General resume review task' in questions[1]['question']:
            questions[1].update(question='A project has incomplete requirements and a tight deadline. How would you begin?',
                                outline='Clarify the most important outcome, identify constraints, propose a first step and set a check-in.')
    if signal.get('highlights'):
        quote = signal['highlights'][0]
        coaching['practice'][0]['outline'] += ' Consider this example from your resume: “' + quote + '”'
    if signal.get('exercise'):
        coaching['practice'].append(signal['exercise'])
    coaching['practice'].extend([
        dict(type='Introduction', question='What experience best prepares you for this role?',
             outline='In 60 seconds, connect one strength, one project and your reason for applying. Use an example you can explain.',
             follow_up='Which part did you do yourself?'),
        dict(type='Questions to ask', question='What would you like to learn about the team?',
             outline='Ask how the team defines success, how feedback works and what a first assignment might involve.',
             follow_up='What would a successful first 90 days look like?'),
    ])
    return coaching
