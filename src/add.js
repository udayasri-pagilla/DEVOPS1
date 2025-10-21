// src/add.js
function add(a, b) {
  // BUG: incorrect operation (was subtract)
  return a - b;
}

module.exports = add;
