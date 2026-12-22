const DAY = 86_400_000;

function relativeDate(days) {
  return new Date(Date.now() - days * DAY).toISOString();
}

function makeDemo(role) {
  const jobs = [
    { id: 'job-1', title: 'Python Developer', team: 'Engineering', type: 'Full-time', mode: 'Hybrid', experience: 2, skills: ['Python', 'Flask', 'SQL', 'REST APIs'], description: 'Build and maintain Flask services for our product team. You’ll design reliable APIs, work with SQL databases, and collaborate with engineers from specification through release.', open: true, created: relativeDate(28), icon: 'code-slash', tone: 'purple' },
    { id: 'job-2', title: 'Product Designer', team: 'Design', type: 'Full-time', mode: 'Remote', experience: 2, skills: ['Figma', 'Prototyping', 'User Research', 'Design Systems'], description: 'Help define the next generation of our product. Work with engineers and product managers to explore problems, prototype solutions, and deliver accessible interfaces.', open: true, created: relativeDate(24), icon: 'bezier2', tone: 'pink' },
    { id: 'job-3', title: 'Data Analyst Intern', team: 'Data', type: 'Internship', mode: 'Hybrid', experience: 0, skills: ['SQL', 'Python', 'Excel', 'Tableau'], description: 'Turn product and operations data into clear, actionable reports. You’ll partner with the data team to build dashboards and investigate changes in key metrics.', open: true, created: relativeDate(18), icon: 'bar-chart', tone: 'blue' },
    { id: 'job-4', title: 'Frontend Developer', team: 'Engineering', type: 'Full-time', mode: 'Remote', experience: 1, skills: ['React', 'JavaScript', 'CSS', 'Accessibility'], description: 'Build responsive components for our web application. Own features through delivery and help maintain a consistent, accessible interface.', open: true, created: relativeDate(15), icon: 'window', tone: 'mint' },
    { id: 'job-5', title: 'QA Engineer', team: 'Engineering', type: 'Full-time', mode: 'On-site', experience: 2, skills: ['Playwright', 'JavaScript', 'API Testing'], description: 'Write automated checks for critical workflows, document regressions, and improve the feedback loop between QA and engineering.', open: false, created: relativeDate(26), icon: 'shield-check', tone: 'orange' },
  ];
  const rows = [
    ['Ayesha Khan', 0, 96, 'Shortlisted', 0, 3, 4],
    ['Daniel Park', 1, 92, 'In review', 1, 3, 3],
    ['Sana Tariq', 2, 88, 'In review', 2, 3, 0],
    ['Bilal Ahmed', 0, 84, 'On hold', 3, 3, 2],
    ['Maya Patel', 3, 90, 'Shortlisted', 3, 3, 3],
    ['Omar Rivera', 2, 75, 'In review', 4, 3, 0],
    ['Taylor Morgan', 4, 83, 'Shortlisted', 4, 3, 3],
    ['Leila Nasser', 1, 87, 'In review', 5, 3, 2],
    ['Noah Kim', 3, 79, 'In review', 6, 3, 1],
    ['Amara Okafor', 2, 81, 'Shortlisted', 6, 3, 0],
    ['Alex Silva', 0, 62, 'Rejected', 7, 2, 1],
    ['Zara Ali', 1, 85, 'On hold', 8, 3, 2],
    ['Jamie Brooks', 4, 71, 'In review', 9, 2, 2],
    ['Sam Chen', 3, 64, 'In review', 10, 2, 1],
    ['Mina Hassan', 0, 87, 'Shortlisted', 11, 3, 3],
    ['Ari Singh', 2, 78, 'On hold', 12, 3, 0],
    ['Nora Ibrahim', 0, 72, 'In review', 13, 2, 2],
    ['Leo Ahmed', 1, 58, 'Rejected', 15, 2, 1],
    ['Sasha Nguyen', 3, 82, 'In review', 17, 3, 2],
    ['Riley Martin', 2, 76, 'In review', 19, 3, 0],
    ['Farah Malik', 0, 77, 'In review', 21, 3, 1],
    ['Robin Flores', 1, 90, 'Shortlisted', 22, 3, 3],
    ['Mika James', 4, 86, 'On hold', 23, 3, 2],
    ['Charlie Lane', 3, 71, 'In review', 26, 2, 1],
  ];
  const candidates = rows.map(([name, jobIndex, score, status, days, matched, experience], index) => {
    const job = jobs[jobIndex];
    return {
      id: 'candidate-' + (index + 1), name, jobId: job.id, score, status,
      applied: relativeDate(days), experience, skills: job.skills.slice(0, matched),
      missing: job.skills.slice(matched), tone: ['purple', 'blue', 'pink', 'orange', 'mint'][index % 5],
      sample: true, source: 'Fictional sample profile',
      profile: {
        name, emails: [name.toLowerCase().replaceAll(' ', '.') + '@example.test'], phones: [],
        skills: job.skills.slice(0, matched),
        education: ['Example University · Undergraduate degree'],
        experience: [experience ? experience + ' years of relevant experience reported' : 'Student internship experience'],
        projects: ['Example portfolio project for ' + job.title],
      },
    };
  });
  const deadlines = [14, 20, 12, 22];
  for (const [index, job] of jobs.entries()) {
    job.accepting = job.open;
    job.deadline = job.open ? relativeDate(-deadlines[index]).slice(0, 10) : null;
    job.updated = job.created;
  }
  return role === 'applicant' ? { jobs: jobs.filter(job => job.open), candidates: [] } : { jobs, candidates };
}
