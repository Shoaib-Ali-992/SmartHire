"""Explainable resume ratings and role-specific applicant coaching."""

import re

IMPACT_MEASURE = re.compile(
    r'\b\d[\d,.]*\s*(?:%|×)|\b\d[\d,.]*\s*(?:users|records|requests|tests|hours|minutes|seconds|'
    r'customers|transactions|tickets|projects)\b',
    re.IGNORECASE,
)


def build_coaching(job, profile, matched, missing, evidence, questions, *,
                   contextual_skills=None, work_examples=None, generated=None):
    """Use saved screening evidence so older applications can also open advice."""
    skills = job.get('skills') or [*matched, *missing]
    total = len(skills)
    sections = [field for field in ('skills', 'experience', 'projects', 'education') if profile.get(field)]
    work = work_examples if work_examples is not None else [*profile.get('experience', []), *profile.get('projects', [])]
    supported = len(contextual_skills if contextual_skills is not None else [
        skill for skill in matched if evidence.get(skill) and
        any(re.search(r'(?<!\w)' + re.escape(skill) + r'(?!\w)', item, re.IGNORECASE) for item in work)
    ])
    impact = sum(bool(IMPACT_MEASURE.search(item)) for item in work)
    criteria = [
        {'label': 'Role coverage', 'earned': round(50 * len(matched) / total) if total else 0, 'max': 50,
         'note': f'{len(matched)} of {total} required skills found in the resume.'},
        {'label': 'Work examples', 'earned': round(20 * supported / len(matched)) if matched else 0, 'max': 20,
         'note': f'{supported} matched skills backed by experience or project examples.'},
        {'label': 'Structure', 'earned': 5 * len(sections), 'max': 20,
         'note': f'{len(sections)} of 4 easy-to-find sections: Skills, Experience, Projects, and Education.'},
        {'label': 'Measurable impact', 'earned': 5 * min(impact, 2), 'max': 10,
         'note': f'{impact} experience or project examples with measurable results.'},
    ]

    topic = matched[0] if matched else (skills[0] if skills else 'a core skill')
    gap = missing[0] if missing else None
    edits = []
    if gap:
        edits.append({
            'kind': 'gap',
            'title': f'Address the {gap} requirement',
            'action': f'If you have used {gap}, add one bullet under the relevant project or role. '
                      'Describe your contribution and what you verified. If it is new to you, try a small practice project first.',
            'example': f'Used {gap} to [complete a task] and verified [result or test].',
        })
    else:
        edits.append({
            'kind': 'gap',
            'title': 'Make the strongest match easy to find',
            'action': f'Move your most relevant {topic} example near the top of Experience or Projects.',
            'example': f'Built [feature] using {topic} to solve [problem].',
        })
    edits.append({
        'kind': 'evidence',
        'title': f'Show what you did with {topic}',
        'action': 'Expand a relevant example into a bullet with an action, the work you owned, and the result. '
                  'Use a measure you can explain, such as time saved, test coverage, or records processed.',
        'example': f'Improved [workflow] with {topic}, changing [verified metric] from [before] to [after].',
    })
    absent = [name.title() for name in ('experience', 'projects', 'education', 'skills') if name not in sections]
    edits.append({
        'kind': 'presentation',
        'title': f'Add a clear {absent[0]} section' if absent else 'Tighten your most relevant bullets',
        'action': (f'Use the heading {absent[0]} and add your relevant details if you have them. '
                   'Give the reviewer enough context to understand what you contributed.' if absent else
                   'Lead each bullet with your action. Keep role-relevant details and use consistent dates and headings.'),
        'example': '[Project or role] · [dates] · [action you took] · [result you can explain]',
    })

    default_questions = [
        f'Tell me about a {topic} project. What did you build, and how did you verify it?',
        f'How would you approach a {job["title"]} task involving {gap or topic}?',
        'Describe a time you clarified an ambiguous requirement with a team.',
    ]
    outlines = [
        f'Start with the problem. Explain the part you owned, why you used {topic}, and the evidence that the solution worked.',
        f'Clarify the requirements, describe your approach to {gap or topic}, and explain one trade-off and how you would test it.',
        'Use Situation, Task, Action, and Result. Focus on what you did, how you worked with others, and what changed.',
    ]
    follow_ups = [
        'What would you change if you had to do the project again?',
        'How would you detect failure or decide whether your approach worked?',
        'What did you learn, and how have you used it since?',
    ]
    practice = [
        {'type': category, 'question': questions[index] if len(questions) > index else default_questions[index],
         'outline': outlines[index], 'follow_up': follow_ups[index]}
        for index, category in enumerate(('Technical', 'Role scenario', 'Behavioral'))
    ]

    if generated:
        actions = generated.get('edits', {})
        for edit in edits:
            if edit['kind'] in actions:
                edit['action'] = actions[edit['kind']]
        for question, guidance in zip(practice, generated.get('practice', [])):
            question.update(guidance)

    return {
        'rating': {'score': sum(item['earned'] for item in criteria), 'criteria': criteria},
        'edits': edits,
        'practice': practice,
    }
