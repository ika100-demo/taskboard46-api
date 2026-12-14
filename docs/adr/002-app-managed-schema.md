# ADR-002: App managed schema

**Status:** Proposed (2026-12-14)

## Context

<!-- why a decision is needed: the forces and constraints -->

## Decision

The service creates its schema at startup with idempotent DDL under an advisory lock; a migration tool comes with the first non-additive change

## Consequences

<!-- what becomes easier or harder, what a later change must keep -->
