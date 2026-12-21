"""Private writing tools and mock-interview practice using the bundled sentence encoder."""

import io
import re
from html import escape
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.colors import HexColor
from intelligence import ACTION, IMPACT_MEASURE, embed
from screening import EMAIL, find_evidence, resume_sections, phone_numbers

FAMILIES = [
    (
        'Software developer Python engineering backend frontend web DevOps',
        'Build and maintain reliable software, review changes, and test critical user journeys.',
        'Testing, Version control, Debugging',
        'How would you diagnose a regression after a release?',
    ),
    (
        'Data analyst analytics machine learning reporting SQL science',
        'Turn business questions into reproducible analyses. Validate sources and communicate limitations.',
        'SQL, Data visualization, Statistics',
        'How would you investigate a sudden change in a dashboard metric?',
    ),
    (
        'Design UI UX product visual graphic research',
        'Research user needs, prototype accessible experiences, and iterate using usability findings.',
        'Prototyping, User research, Accessibility',
        'How would you know whether a redesign solved the user’s problem?',
    ),
    (
        'Customer support service sales marketing communications campaigns',
        'Understand customer needs, communicate options clearly, and measure the results of each initiative.',
        'Communication, CRM, Reporting',
        'How would you handle a customer request that cannot be fulfilled?',
    ),
    (
        'Finance business accounting payroll audit',
        'Reconcile records, investigate discrepancies, and prepare clear financial reports with an audit trail.',
        'Reconciliation, Excel, Reporting',
        'How would you trace a discrepancy between two financial statements?',
    ),
    (
        'Human resources talent recruitment operations project management coordinator',
        'Plan work with stakeholders, track dependencies and manage timelines, risks and outcomes.',
        'Planning, Documentation, Communication',
        'How would you keep a project on track if a critical dependency slipped?',
    ),
    (
        'Healthcare nurse hospital clinical care',
        'Coordinate safe care with the team, follow documentation standards and escalate concerns promptly.',
        'Documentation, Communication, Safety',
        'How would you communicate a time-sensitive concern to the appropriate team?',
    ),
    (
        'Teacher education training instructor learning',
        'Prepare inclusive learning materials, deliver lessons and adjust instruction using learner feedback.',
        'Lesson planning, Assessment, Communication',
        'How would you adapt a lesson when learners need different levels of support?',
    ),
]
GENERIC = (
    'General',
    'Coordinate with colleagues, document decisions, and deliver agreed outcomes on schedule.',
    'Communication, Problem solving, Documentation',
    'How would you clarify an assignment with incomplete requirements?',
)


def similarity(query, lines):
    if not lines:
        return []
    try:
        import os

        if os.getenv('SH_LOCAL_AI', '1') == '0':
            raise ImportError()
        vectors = embed([query] + lines)
        return (vectors[1:] @ vectors[0]).tolist()
    except Exception:
        terms = set(re.findall(r'\w+', query.lower()))
        return [len(terms.intersection(line.lower().split())) / max(1, len(terms)) for line in lines]


def family(title):
    values = similarity(title, [x[0] for x in FAMILIES])
    return FAMILIES[values.index(max(values))] if max(values) >= 0.22 else GENERIC


def suggest(title):
    _, tasks, skills, question = family(title)
    return dict(
        skills=skills,
        question=question,
        description=f'We are looking for a {title} to join our team.\n\nResponsibilities\n{tasks}\n\nWhat to bring\nShow examples of {skills.lower()} through relevant work, coursework or personal projects. Be ready to discuss your decisions and results.\n\nWe welcome requests for reasonable accommodations.',
    )


def rewrite(line):
    rules = [
        ('Analyzed data measured statistics reports', 'Analyzed'),
        ('Built created designed developed application software', 'Developed'),
        ('Team collaboration helped assisted others', 'Supported'),
        ('Customer communication enquiries', 'Handled'),
        ('Organized planned scheduled events', 'Coordinated'),
        ('Tested verified validation quality', 'Tested'),
    ]
    text = re.sub(r'^\s*([-•*]|\d+[.)])\s*', '', line.strip()).rstrip('. ')
    text = re.sub(
        r'^(?:I (?:was |am )?|was )?(?:responsible for |tasked with |worked on |in charge of )',
        '',
        text,
        flags=re.I,
    )
    text = re.sub(r'^[Ii] ', '', text)
    words = text.split(' ', 1)
    verb = {
        'building': 'Built',
        'creating': 'Created',
        'developing': 'Developed',
        'testing': 'Tested',
        'designing': 'Designed',
        'leading': 'Led',
        'managing': 'Managed',
        'improving': 'Improved',
        'writing': 'Wrote',
        'analyzing': 'Analyzed',
        'maintaining': 'Maintained',
        'coordinating': 'Coordinated',
        'helping': 'Helped',
        'implementing': 'Implemented',
    }
    if words[0].lower() in verb:
        text = verb[words[0].lower()] + ' ' + ''.join(words[1:])
    elif not ACTION.match(text):
        scores = similarity(text, [r[0] for r in rules])
        lead = rules[scores.index(max(scores))][1] if max(scores) > 0.32 else 'Contributed to'
        text = lead + ' ' + text
    return (
        text[:1].upper()
        + text[1:]
        + ('.' if IMPACT_MEASURE.search(text) else ' — [add a verifiable outcome].')
    )


def documents(fields):
    title = fields.get('target') or 'your open position'
    skills = fields.get('skills', '')
    def entries(key):
        return [x.strip(' •-') for x in fields.get(key, '').splitlines() if x.strip(' •-')]
    examples = entries('work') + entries('projects')
    best = examples[0] if examples else ''
    name = fields.get('name', '')
    summary = fields.get('summary', '')
    company = fields.get('company', '')
    cover = (
        f'Dear {"Hiring Team at " + company if company else "Hiring Team"},\n\n'
        f'I am applying for the {title} role. '
        + (f'My relevant skills include {skills}. ' if skills else '')
        + (f'{fields["motivation"]}' if fields.get('motivation') else '')
        + (f'\n\nOne example of my work is the following. {best.rstrip(".")}.' if best else '')
        + '\n\nI would welcome the opportunity to discuss how I approached this work and how I could contribute to your team.'
        f' Thank you for considering my application.\n\nSincerely,\n{name}'
    )
    resume = [(name, 'name'), (fields.get('target', ''), 'role'), (fields.get('contact', ''), 'contact')]
    for heading, value in [('Professional summary', summary), ('Skills', skills)]:
        if value:
            resume.extend([(heading, 'h'), (value, 'text')])
    for key, heading in [('work','Experience'), ('projects','Projects'), ('education','Education'),
                         ('certifications','Certifications'), ('achievements','Achievements')]:
        rows = entries(key)
        if rows:
            resume.append((heading, 'h'))
            resume.extend([(x if key == 'education' else '• ' + x, 'text') for x in rows])
    return dict(resume=resume, cover=cover, rewrites=[rewrite(x) for x in entries('work')[:5]])


def render_pdf(data, kind, theme):
    buffer = io.BytesIO()
    pdf = SimpleDocTemplate(buffer, pagesize=A4, topMargin=40, bottomMargin=40, leftMargin=44, rightMargin=44)
    items = data['resume'] if kind == 'resume' else [(data['cover'], 'text')]
    blocks = []
    accent = {'Classic': '#232837', 'Modern': '#5645bb', 'Forest': '#12644b'}.get(theme, '#232837')
    for text, level in items:
        if not text:
            continue
        heading = level in ('name', 'h', 'role')
        size = 23 if level == 'name' else 13 if heading else 10.5
        style = ParagraphStyle(
            level,
            fontName='Helvetica-Bold' if heading else 'Helvetica',
            fontSize=size,
            leading=size * 1.45,
            spaceBefore=10 if heading else 4,
            textColor=HexColor(accent if heading else '#29344b'),
            keepWithNext=heading,
        )
        blocks.append(Paragraph(escape(text).replace('\n', '<br/>'), style))
    pdf.build(blocks or [Spacer(1, 1)])
    buffer.seek(0)
    return buffer


def compatibility(text, skills, *, preview=True):
    sections = resume_sections(text)
    lines = text.splitlines()
    score, matched, missing, _ = find_evidence(text, skills)
    work = "\n".join(sections["experience"] + sections["projects"])
    _, demonstrated, listed, _ = find_evidence(work, matched)
    checks = [
        ('Readable text', len(text.split()) >= 35, 'Use a searchable, text-based file with enough context.'),
        (
            'Contact details',
            bool(EMAIL.search(text) or phone_numbers(text)),
            'Add an email address or phone number.',
        ),
        (
            'Recognizable sections',
            sum(bool(sections[k]) for k in ('skills', 'experience', 'projects', 'education')) >= 3,
            'Use headings such as Skills, Projects, Experience and Education.',
        ),
        (
            'Reading order',
            sum(bool(re.search(r'\S\s{7,}\S', x)) for x in lines) < 3,
            'Check columns and tables in the extracted text. A single column is easier to parse.',
        ),
        (
            'Work examples',
            bool(sections['projects'] or sections['experience']),
            'Describe a project or a role under a clear heading.',
        ),
        (
            'Results',
            bool(IMPACT_MEASURE.search(text)),
            'Include a concrete measure of scale or impact if you have one.',
        ),
    ]
    if matched:
        checks.append((
            'Skills in work examples', not listed,
            'Show where you used ' + ', '.join(listed[:6]) + ' in a project or role, if accurate.'
        ))
    if skills:
        checks.append(
            (
                'Required terms',
                not missing,
                'Document relevant experience with ' + ', '.join(missing) + ' if accurate.',
            )
        )
    return dict(
        score=round(100 * sum(x[1] for x in checks) / len(checks)),
        checks=checks,
        matched=matched,
        missing=missing,
        match=score,
        in_examples=demonstrated,
        listed_only=listed,
        **({"preview": text[:8500]} if preview else {}),
    )


def evaluate(question, answer, topic):
    score = similarity(question + ' ' + topic, [answer])[0]
    words = answer.split()
    lower = answer.lower()
    specific = bool(re.search(r'\b(i|my|personally|we)\b', lower))
    action = bool(
        re.search(
            r'\b(built|wrote|made|used|led|designed|fixed|checked|implemented|tested|analyzed|asked|decided|improved|chose|created|verified|compared|changed|proposed|developed)\b',
            lower,
        )
    )
    result = bool(
        IMPACT_MEASURE.search(answer)
        or re.search(
            r'\b(result|outcome|learned|reduced|saved|ensured|improved|increased|achieved|resolved)\b', lower
        )
    )
    reason = bool(
        re.search(
            r'\b(because|since|alternative|instead|risk|trade.off|therefore|reason|constraint|compared)\b',
            lower,
        )
    )
    metrics = {
        'Relevance': min(100, max(0, round(score * 145))),
        'Structure': int(specific) * 25 + int(action) * 35 + int(result) * 40,
        'Reasoning': int(reason) * 50 + int(action) * 25 + int(result) * 25,
        'Specificity': int(specific) * 25 + int(action) * 25 + int(result) * 25 + int(len(words) >= 25) * 25,
    }
    if len(words) < 7:
        metrics = {k: min(v, 20) for k, v in metrics.items()}
    missing = [
        x
        for check, x in [
            (score > 0.30, 'Answer the specific question in your opening sentence.'),
            (specific, 'Explain your individual contribution.'),
            (action, 'Describe the action you took.'),
            (reason, 'Explain a trade-off or why you chose your approach.'),
            (result, 'Close with an outcome and how you verified it.'),
        ]
        if not check
    ]
    follow = (
        'How did you verify that outcome, and what evidence would change your mind?'
        if result
        else 'What changed as a result, and how did you check it?'
        if action
        else 'What was the first concrete step you took, and why?'
    )
    return dict(
        metrics=metrics,
        score=round(sum(metrics.values()) / 4),
        advice=missing or ['Try explaining the same decision to a nontechnical teammate.'],
        outline='The challenge was [context]. I chose [action] because [reason]. I verified [outcome] using [evidence].',
        follow=follow,
    )

def render_docx(data, kind, theme):
    """Build an editable, single-column Word file without embedded links or macros."""
    from zipfile import ZipFile, ZIP_DEFLATED
    color = {'Classic': '1F2937', 'Forest': '11664E'}.get(theme, '5032B7')
    parts = data['resume'] if kind == 'resume' else [(data['cover'], 'text')]
    paragraphs = []
    for value, style in parts:
        size = {'name': 38, 'h': 26, 'contact': 20}.get(style, 22)
        attrs = f'<w:b/><w:color w:val="{color}"/>' if style in ('name', 'h', 'role') else ''
        for line in value.splitlines():
            safe = escape(re.sub('[\\x00-\\x08\\x0b-\\x1f]', '', line))
            paragraphs.append(f'<w:p><w:pPr><w:spacing w:after="130"/></w:pPr><w:r>'
                              f'<w:rPr>{attrs}<w:sz w:val="{size}"/></w:rPr>'
                              f'<w:t xml:space="preserve">{safe}</w:t></w:r></w:p>')
    out = io.BytesIO()
    with ZipFile(out, 'w', ZIP_DEFLATED) as doc:
        doc.writestr('[Content_Types].xml',
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        doc.writestr('_rels/.rels',
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        doc.writestr('word/document.xml',
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
            + ''.join(paragraphs) + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr></w:body></w:document>')
    out.seek(0)
    return out
