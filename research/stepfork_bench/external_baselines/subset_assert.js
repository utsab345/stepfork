module.exports = (output, context) => {
  const actual = typeof output === 'string' ? JSON.parse(output) : output;
  const expected = JSON.parse(context.vars.expected);
  return Object.entries(expected).every(([key, value]) => actual[key] === value);
};
