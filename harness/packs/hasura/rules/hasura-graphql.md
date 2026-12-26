---
paths:
  - "src/services/**/graphql/**"
  - "src/common/graphql/**"
  - "src/services/*/hasura/metadata/**"
  - "src/generatedTypes/**"
---

# Hasura GraphQL workflow pack

Optional stack pack (`./install.sh typescript --pack hasura`). For a backend where
Hasura is the GraphQL gateway and each microservice runs its own Apollo Server,
registered with Hasura as a **Remote Schema**.

## File layout

| Path | Purpose |
|---|---|
| `src/services/<svc>/graphql/typeDefs/<entity>/{inputType,outputType,query,mutation}.gql` | GraphQL type definitions per service |
| `src/services/<svc>/graphql/resolvers/` | Resolver implementations |
| `src/services/<svc>/functions/graphql/index.ts` | Apollo Server entry point |
| `src/common/graphql/directives/*.gql` | Shared directives |
| `src/generatedTypes/graphql.ts`, `enums.ts` | Auto-generated types (do NOT edit) |
| `src/services/<gateway>/hasura/metadata/remote_schemas.yaml` | Hasura remote schema registrations + per-role permission SDL |

## After editing `.gql` files

1. **Run codegen** - regenerates `src/generatedTypes/`: `yarn codegen`
2. **Check whether `remote_schemas.yaml` needs updating** - when the change adds,
   removes or modifies a query, mutation or type exposed to Hasura clients through
   a role, update that role's inline SDL.
   - New queries/mutations visible to a role: add them to that role's schema block.
   - Changed argument shapes or return types: update the role's schema block.
   - New service: add a new remote schema entry.
3. **Apply Hasura metadata** (if `remote_schemas.yaml` changed): `yarn hasura:migrate`

## When `remote_schemas.yaml` does NOT need updating

- Internal resolver changes with no type signature change.
- Fields only used server-to-server (not through the gateway).
- Directive changes that do not affect the public schema.

## Codegen is mandatory

Never commit `.gql` changes without running `yarn codegen`. Generated types must
stay in sync with the schema, or TypeScript compilation fails downstream.
