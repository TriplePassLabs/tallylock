// A local answer table standing in for a model: no network, no key. config.wrong lists the questions it gets wrong.
const ANSWERS = { '2+2': '4', '3*3': '9', '10-7': '3', '8/2': '4', '5+5': '10', '9-9': '0', '6*7': '42' };

module.exports = class Table {
  constructor(options) {
    this.options = options;
    this.wrong = (options.config && options.config.wrong) || [];
    this.runWrong = process.env.ARITH_RUN === '2' ? ['3*3'] : [];
  }

  id() {
    return 'arith-table';
  }

  async callApi(prompt, context) {
    const question = context.vars.question;
    if (!(question in ANSWERS)) {
      return { error: 'division by zero' };
    }
    const output = [...this.wrong, ...this.runWrong].includes(question) ? '7' : ANSWERS[question];
    const response = { output, tokenUsage: { total: 10, prompt: 7, completion: 3 } };
    if (question !== '9-9') {
      response.cost = 0.1 * 3 / 1000; // a real double: 0.00030000000000000003
    }
    if (question === '6*7') {
      response.metadata = { handoff: 'human' };
    }
    return response;
  }
};
