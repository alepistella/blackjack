// ESLint configuration of the page sources (TypeScript).
import js from '@eslint/js';
import tseslint from 'typescript-eslint';

export default tseslint.config(
  js.configs.recommended,
  ...tseslint.configs.strict,
  ...tseslint.configs.stylistic,
  {
    rules: {
      eqeqeq: 'error',
      curly: 'error',
      'prefer-const': 'error',
    },
  },
);
