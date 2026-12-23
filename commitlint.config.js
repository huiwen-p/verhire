'use strict';

/** @type {import('@commitlint/types').UserConfig} */
module.exports = {
  extends: ['@commitlint/config-conventional'],
  rules: {
    'scope-enum': [
      2,
      'always',
      [
        'api',
        'web',
        'mobile',
        'issuer',
        'ai',
        'sandbox',
        'contracts',
        'config',
        'security',
        'infra',
        'e2e',
        'docs',
        'ci',
      ],
    ],
    // Vietnamese subjects start lowercase; preserve accented characters.
    'subject-case': [2, 'never', ['sentence-case', 'start-case', 'pascal-case', 'upper-case']],
    'body-max-line-length': [2, 'always', 200],
    'footer-max-line-length': [2, 'always', 200],
  },
};
