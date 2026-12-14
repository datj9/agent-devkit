---
paths:
  - "**/*.test.tsx"
  - "**/*.spec.tsx"
  - "**/__tests__/**"
  - "**/__mocks__/**"
  - "test/**/*.test.ts"
---

# React Testing Guidelines

> Extends [testing.md](./testing.md) for jupiter (React).

## 1. Component Testing with React Testing Library (RTL)
- Always render components wrapped in necessary providers (e.g., ThemeProvider, AuthProvider) using a custom `render` utility.
- Query by accessible roles (e.g., `getByRole('button', { name: /submit/i })`) instead of `testId` or element selectors. This ensures the component is accessible and behaves correctly for users.
- Use `userEvent` over `fireEvent` to accurately simulate user interactions.

## 2. Mocking Boundaries
- Mock at the API/GraphQL module boundary (see the `jest.mock` pattern in [testing.md](./testing.md)), not `fetch`/`axios` internals. Prefer MSW (Mock Service Worker) only where it's already set up in the project — don't introduce it for a single test file.
- Mock heavy child components or third-party visual components (like charts) to keep unit tests fast and focused on the parent component's logic.

## 3. TDD Workflow
- Write the test first, defining the exact interaction you expect the user to have.
- Example: "When the user clicks the 'Apply' button, a loading spinner should appear, and then the success message should be displayed."

## 4. Visual Regression
- If the project already uses Storybook, add a story for new component variants; layer Chromatic on top for visual regression. Don't adopt either tool solely for one component — jupiter's default is Jest + RTL.
