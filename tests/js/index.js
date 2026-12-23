// `node --test tests/js/` runs this file. It used to load every test file into one process, where the tests of one file could
// end up inside a running test of another file. Now each file gets a process of its own, and this one names the command.
console.error('Each test file needs a process of its own. Run this: node --test tests/js/*.test.mjs');
process.exitCode = 1;
