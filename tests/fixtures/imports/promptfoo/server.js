// The answer server behind cached.yaml. It listens on this machine only.
const http = require('http');

const ANSWERS = { '2+2': '4', '3*3': '9' };
http.createServer((request, response) => {
  let body = '';
  request.on('data', (part) => { body += part; });
  request.on('end', () => {
    response.setHeader('content-type', 'application/json');
    response.end(JSON.stringify({ answer: ANSWERS[JSON.parse(body).question] }));
  });
}).listen(18777, '127.0.0.1');
