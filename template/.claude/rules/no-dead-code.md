# no-dead-code

New code introduced in the diff must be reachable from an existing entry point
or from a test. If a function, class, method, or module-level constant is added
but nothing calls or imports it, flag it.

Also flag an unused import, a commented-out block left after a refactor and a
`TODO`/`FIXME` without a linked issue or explanation. Removed code is deleted, not
commented out.

## Judgment notes

- Test helpers are used if any test imports them
- A public API surface (documented as such) counts as used
- Framework hooks (route handlers, event listeners, plugin entry points) count
  as used when the framework registers them, even without explicit import
- If in doubt whether something is a public API – ask the owner before flagging
