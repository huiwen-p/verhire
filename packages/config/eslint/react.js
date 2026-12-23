'use strict';

// ESLint profile for React (Web Vite & React Native Expo) applications.

const react = require('eslint-plugin-react');
const reactHooks = require('eslint-plugin-react-hooks');
const jsxA11y = require('eslint-plugin-jsx-a11y');
const globals = require('globals');

const base = require('./base');

const JSX_FILES = ['**/*.tsx', '**/*.jsx'];
const HOOK_FILES = [...base.TS_FILES, '**/*.jsx', '**/*.js'];

/**
 * @param {{ tsconfigRootDir: string, a11y?: boolean }} options
 * @returns {import('eslint').Linter.Config[]}
 */
function reactProfile(options) {
  const tsconfigRootDir = base.resolveTsconfigRootDir(options);
  const enableA11y = options.a11y !== false;

  return [
    ...base.core({ tsconfigRootDir }),
    {
      ...react.configs.flat.recommended,
      name: 'verihire/react',
      files: JSX_FILES,
      languageOptions: {
        ...react.configs.flat.recommended.languageOptions,
        globals: { ...globals.browser },
      },
      settings: { react: { version: 'detect' } },
      rules: {
        ...react.configs.flat.recommended.rules,
        'react/jsx-uses-react': 'off',
        'react/react-in-jsx-scope': 'off',
        'react/prop-types': 'off',
      },
    },
    ...(enableA11y
      ? [
          {
            ...jsxA11y.flatConfigs.recommended,
            name: 'verihire/jsx-a11y',
            files: JSX_FILES,
          },
        ]
      : []),
    {
      name: 'verihire/react-hooks',
      files: HOOK_FILES,
      plugins: { 'react-hooks': reactHooks },
      rules: {
        'react-hooks/rules-of-hooks': 'error',
        'react-hooks/exhaustive-deps': 'warn',
      },
    },
    base.PRETTIER_CONFIG,
  ];
}

module.exports = reactProfile;
