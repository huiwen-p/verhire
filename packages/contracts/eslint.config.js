'use strict';

const base = require('@verihire/config/eslint/base');

module.exports = [{ ignores: ['dist/**', 'scripts/**'] }, ...base({ tsconfigRootDir: __dirname })];
