// frontend/.eslintrc.cjs
module.exports = {
  root: true,
  env: { browser: true, es2020: true },
  extends: [
    'eslint:recommended',
    'plugin:react/recommended',
    'plugin:react/jsx-runtime',
    'plugin:react-hooks/recommended',
  ],
  ignorePatterns: ['dist', 'node_modules', '.eslintrc.cjs'],
  parserOptions: { ecmaVersion: 'latest', sourceType: 'module' },
  settings: { react: { version: '18.2' } },
  plugins: ['react-refresh', 'unused-imports'],
  rules: {
    'react-refresh/only-export-components': [
      'warn',
      { allowConstantExport: true },
    ],
    'react/prop-types': 'off', // Desactivamos PropTypes porque usamos React 18
    // `directory` es un atributo real de <input> para subir carpetas junto a
    // webkitdirectory; React no lo conoce pero sí se pasa al DOM.
    'react/no-unknown-property': ['error', { ignore: ['directory'] }],
    // === CODIGO MUERTO ===
    // El plugin unused-imports reescribe las reglas base para CORREGIR
    // automaticamente (eliminar) imports sin uso con --fix; las variables
    // sin uso solo avisan (los nombres que empiezan con _ se permiten).
    'no-unused-vars': 'off',
    'unused-imports/no-unused-imports': 'error',
    'unused-imports/no-unused-vars': ['warn', {
      vars: 'all', varsIgnorePattern: '^_',
      args: 'after-used', argsIgnorePattern: '^_',
    }],
  },
  overrides: [
    {
      // src/api no exporta componentes (solo funciones y la instancia Axios),
      // así que la regla de fast-refresh no aplica y solo genera ruido.
      files: ['src/api/**/*.{js,jsx}'],
      rules: { 'react-refresh/only-export-components': 'off' },
    },
  ],
};
