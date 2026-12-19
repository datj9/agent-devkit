# TypeScript Coding Style

> Extends common/rules/coding-style.md for TypeScript (Node.js and React).
> Stack-specific conventions (Ant Design wrappers, Serverless + Yup, Hasura) live in
> optional packs: `./install.sh typescript --pack <name>`.

## Type Safety

> Full rule with examples + alternatives table: [type-safety.md](./type-safety.md). The bullets here are the surface-level reminders.

- No `any` types — use `unknown` and narrow, generics, union types, or `Record<string, unknown>`. See type-safety.md for which to pick.
- No `// @ts-ignore` or `as any` escape hatches.
- UPPER_CASE enum values: `enum Status { PENDING = 'PENDING' }`
- Prefer `interface` for object shapes; `type` for unions and aliases.

## Imports
- Import UI components from the project's own component layer when it has one,
  rather than reaching past it into the underlying library.

## Validation
- Validate external input (DTOs, API responses, env) with the schema library the
  repo already uses (Zod, Yup, ...) at the boundary; derive types from the schema.

## Reuse
- Reuse the repo's shared helpers before inlining a utility.

## Linting
- ESLint with `--max-warnings 0`
- After GraphQL schema changes, run the project's codegen and commit the result.
