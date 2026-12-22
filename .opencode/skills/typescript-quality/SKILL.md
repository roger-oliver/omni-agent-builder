---
name: typescript-quality
description: Use when writing, reviewing, or planning TypeScript/JavaScript frontend and TS test code — strict compiler baseline, boundary parsing, sound state modeling, typed React/Vue components, and type-level tests.
---

# TypeScript Quality (Matt Pocock-inspired)

## Scope

- Applies to Vue/React/TypeScript frontend code plus TypeScript test/support code.
- **Node/TypeScript backend remains excluded** by `.omni/stack-policy.md` and `stack-selection` unless the owner changes that decision. Do not create a backend TS agent or expand policy.
- TypeScript is not a runtime validator: types are erased. Treat I/O boundaries as untrusted.

## Repo conventions first

- Inspect the repo before prescribing changes: `tsconfig*.json`, `package.json` scripts, lockfile, formatter/linter, test runner, existing validators, and type-test tooling.
- Follow existing repo conventions and do not blindly replace the repo's tsconfig or toolchain.
- Check whether the repo is TS-first or JS-first; propose migration scope explicitly rather than mixing conventions silently.

## Strict compiler baseline

- Target a strict baseline where the repo allows it: `strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, `noImplicitOverride`, `noFallthroughCasesInSwitch`.
- Use `verbatimModuleSyntax` / `isolatedModules` where appropriate for the build tool and bundler.
- Typecheck is a gate: run the repo's typecheck script, or `tsc --noEmit` with the repo config if no script exists. Report the exact command and result.

## Types at boundaries, inference locally

- Avoid `any`. Use `unknown` for untrusted/external values and narrow with type guards or parsing.
- Narrow safely (`typeof`, `in`, discriminated checks, user-defined type predicates); avoid truthiness shortcuts that hide invalid states.
- Treat `as` as a last resort: justify it and cover the assumption with a test.
- Annotate public boundaries (exported APIs, component props, function contracts); let TypeScript infer local variables and return types when obvious.
- **Parse, don't validate** at I/O boundaries: `fetch`/API responses, `JSON.parse`, `localStorage`, environment variables, form input, WebSockets, and route/query params. Convert `unknown` into a known type once at the edge.
- Use a runtime validator only if the repo already has one or it is approved through `dependency-selection`; do not add a validator library silently.

## Make illegal states unrepresentable

- Model variants with discriminated unions; handle every variant with an exhaustive `switch` and a `never` check.
- Prefer string-literal unions / `as const` objects over enums unless the repo already uses enums.
- Use `satisfies` for configuration and lookup objects when you want checking without widening inference.
- Derive types only when concerns share a lifecycle (`Pick`/`Omit`/`typeof`); decouple types when sharing would create accidental coupling.
- Keep validation near parsing so downstream code works with trustworthy types.

## React and Vue

- Type props, state, events, and refs explicitly at component boundaries; avoid `any` in component code and tests.
- **React**: type props and state, event handlers, refs, context, reducers, and generic reusable components; model state variants as discriminated unions where it removes impossible combinations.
- **Vue**: type `defineProps`/`withDefaults`, `defineEmits`, `defineSlots`, `defineModel`, refs/computed state, and generic components; keep template-facing contracts explicit.
- Keep guidance framework-agnostic in shared code; put framework-specific patterns in the relevant frontend engineer's work.

## Type-level tests

- Use type-level tests (`expectTypeOf`/Vitest type tests/`tsd`) when the repo already has tooling or the tool is approved via `dependency-selection`.
- Runtime tests remain primary for behavior; type tests prove shared contracts, generics, and inference boundaries.
- Do not add validator, type-test, or `ts-reset` dependencies without `dependency-selection` approval and an ADR when required.

## `ts-reset` caveat

- `ts-reset` alters global TypeScript typings for the project. It is app-only and requires explicit approval; do not adopt it blindly in libraries or shared packages.
