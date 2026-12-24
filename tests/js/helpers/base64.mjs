// Only tests write base64. The page reads it, with web/verify/base64.js.

export const encodeBase64 = (bytes) => Buffer.from(bytes).toString('base64');
