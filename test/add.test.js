// test/add.test.js
const add = require('../src/add');

test('adds two positive numbers', () => {
  expect(add(2, 3)).toBe(5);
});

test('adds negative and positive', () => {
  expect(add(-1, 4)).toBe(3);
});
