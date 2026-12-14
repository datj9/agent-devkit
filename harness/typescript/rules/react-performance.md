---
paths:
  - "**/*.tsx"
  - "**/*.jsx"
---

# React Performance Engineering

> Extends [../../common/references/design-principles.md](../../common/references/design-principles.md) for React frontends.

## 1. Avoid Unnecessary Re-renders
- Use `useMemo` for expensive calculations (e.g., filtering large arrays).
- Use `useCallback` for functions passed as props to child components, especially if the child is wrapped in `React.memo`.
- Do not pass inline objects or functions as props in deeply nested trees, as they break reference equality checks.

## 2. Code Splitting & Lazy Loading
- Use `React.lazy` and `Suspense` for heavy, non-critical routes (e.g., complex dashboards, isolated tabs).
- Load heavy third-party libraries (like charts or PDF renderers) dynamically only when required.

## 3. State Colocation
- Keep state as close to where it is used as possible. Avoid lifting state up to a global context if only a single child component needs it.
- Split Context providers by update frequency (stable values vs. frequently-changing ones) before reaching for a new state library. If atomic state management (e.g. Zustand or Jotai) is already adopted in the project, prefer it over a large Context provider for high-frequency updates — don't introduce a new dependency for this alone.

## 4. Render Cycle Optimization
- Prevent components from mounting/unmounting excessively (e.g., using display: none instead of conditional rendering for heavy iframes or canvas elements).
- Use intersection observers for lazy loading images or infinite scrolling lists.
