# Runtime and persistence

1. The first Streamlit session creates SQLite tables and generates the demo only if tickets is absent. The export command always rebuilds tickets and clears reviews.
2. The importer normalizes headings, maps columns, validates dates, removes repeated IDs and logs invalid fields and duplicate candidates. The loader stages a replacement table, swaps it into place and records a run summary.
3. Each session applies policy settings to the extract. The cached result includes YAML weights and SQLite review decisions. Saving reviews and importing extracts clear cached data. Restart after external database or configuration changes.
4. Global filters precede independent event windows. Charts, scorecards and reports share the metrics functions. SQL uses stored policy results, which can differ from temporary session overrides.
5. Risk models train on demand and remain in memory. Report bytes are generated on demand. SQLite actions persist across imports and are associated by client text.

By default each session copies a synthetic SQLite seed into its own in-memory database. Set ITSM_DB only on trusted single-user installations. For production data add authentication, tenant isolation, durable storage, transactional versioning and an append-only review ledger. Protect uploads and exports. The public demo is for synthetic data only.
