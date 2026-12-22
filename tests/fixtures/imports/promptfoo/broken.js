// A scorer that throws: promptfoo records a failed assertion with score 0, not a grader error.
module.exports = () => {
  throw new Error('the concise scorer broke');
};
