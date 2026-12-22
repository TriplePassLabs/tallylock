// Mark one result as passed by hand, with the request promptfoo's own web viewer sends: node rate.js EXPORT TEST_INDEX
const fs = require('fs');

const [file, index] = process.argv.slice(2);
const data = JSON.parse(fs.readFileSync(file, 'utf8'));
const row = data.results.results.find((item) => item.testIdx === Number(index));
const reason = 'Manual result (overrides all other grading results)';
const manual = { pass: true, score: 1, reason, assertion: { type: 'human' } };
const grading = { ...row.gradingResult, pass: true, score: 1, reason,
  componentResults: [...row.gradingResult.componentResults, manual] };
fetch(`http://127.0.0.1:18778/api/eval/${data.evalId}/results/${row.id}/rating`,
  { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(grading) })
  .then((response) => { console.log('rating', response.status); process.exit(response.ok ? 0 : 1); });
