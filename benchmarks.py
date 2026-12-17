"""Reproducible synthetic checks. Run with python benchmarks.py. No provider calls."""

import json
from pathlib import Path
from statistics import median
from time import perf_counter
from screening import analyze_text, extract_text

# Expected sets describe the specified examples. They are independent of applicant identities.
CASES = [
    ('Built a Python service with Flask and SQL.', {'Python', 'Flask', 'SQL'}),
    ('Tested React.js components in TypeScript.', {'React', 'TypeScript'}),
    ('Maintained Postgres reporting and RESTful APIs.', {'PostgreSQL', 'REST APIs'}),
    ('Created NodeJS services and used Java Script.', {'Node.js', 'JavaScript'}),
    ('Delivered a presentation on systems design.', set()),
    ('Built a SQLite database and used Java.', set()),
    ('Created a Pythonic API client.', set()),
    ('Designed SQL reporting for a Flask web app.', {'SQL', 'Flask'}),
    ('Used ReactJS, Node JS and Postgres.', {'React', 'Node.js', 'PostgreSQL'}),
    ('Worked with REST API clients.', {'REST APIs'}),
    ('Studied structured query language.', {'SQL'}),
    ('I have never used Python.', set()),
]
JOB = dict(
    title='Software developer',
    description='Build and document web services.',
    skills=[
        'Python',
        'Flask',
        'SQL',
        'React',
        'TypeScript',
        'PostgreSQL',
        'REST APIs',
        'Node.js',
        'JavaScript',
    ],
)


def run():
    tp = fp = fn = same = 0
    errors = []
    for index, (work, expected) in enumerate(CASES, 1):
        variants = []
        for name in ('Aisha Shah', 'Alex Rivera'):
            doc = f'{name}\nstudent@example.test\nExperience\n{work}\nEducation\nComputer Science'
            result = analyze_text(doc, JOB, name, allow_providers=False)
            variants.append((result['score'], result['coaching']['rating']['score']))
        same += variants[0] == variants[1]
        found = set(result['matched'])
        tp += len(found & expected)
        fp += len(found - expected)
        fn += len(expected - found)
        if found != expected:
            errors.append(
                dict(case=index, unexpected=sorted(found - expected), missing=sorted(expected - found))
            )
    doc = (Path(__file__).parent / 'static/samples/sample-resume.pdf').read_bytes()
    times = []
    for i in range(10):
        start = perf_counter()
        result = analyze_text(extract_text('pdf', doc), JOB, allow_providers=False)
        times.append(round(1000 * (perf_counter() - start), 1))
    print(
        json.dumps(
            dict(
                cases=len(CASES),
                true_positives=tp,
                false_positives=fp,
                false_negatives=fn,
                precision=round(tp / (tp + fp), 3),
                recall=round(tp / (tp + fn), 3),
                identical_name_swap_scores=same,
                sample_warm_median_ms=median(times),
                model=result['source'],
                disagreements=errors,
            ),
            indent=2,
        )
    )
    print(
        'Synthetic regression checks only. This does not validate fairness, proficiency or prediction of job performance.'
    )


if __name__ == '__main__':
    run()
