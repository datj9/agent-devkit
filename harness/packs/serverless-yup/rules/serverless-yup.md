---
paths:
  - "serverless/**"
  - "**/serverless/**"
  - "src/**/*.ts"
  - "tests/unitTest/**"
---

# Serverless Node + Yup pack

Optional stack pack (`./install.sh typescript --pack serverless-yup`). For a
Serverless Framework Node.js backend that validates DTOs with Yup.

## Layout
- Serverless handlers live in `serverless/`.
- Unit tests live in `tests/unitTest/<mirror-src>/<filename>.test.ts`.

## Validation
- Every DTO is validated with a Yup schema at the API boundary; reject unexpected
  fields with `noUnknown()`.
- Throw / map Yup `ValidationError` for DTO failures.
- Derive types from schemas (`yup.InferType`) instead of casting external data.

## Reuse
- Reuse the repo's shared helper module (e.g. `@utils/helper`) before inlining:
  `Helper.convertEnumValueToArray<T>(ENUM)` for enum or `as const` object values,
  not `Object.values(ENUM)`.
