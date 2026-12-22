// A local stand-in for a grading model. It answers one question with text that is not a verdict.
module.exports = class Grader {
  id() {
    return 'arith-grader';
  }

  async callApi(prompt) {
    if (prompt.includes('GARBLE')) {
      return { output: 'I cannot say.' };
    }
    return { output: JSON.stringify({ pass: true, score: 0.9, reason: 'fine' }) };
  }
};
