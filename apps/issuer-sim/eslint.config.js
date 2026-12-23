'use strict';

const base = require('@verihire/config/eslint/base');

module.exports = [{ ignores: ['dist/**'] }, ...base({ tsconfigRootDir: __dirname })];
