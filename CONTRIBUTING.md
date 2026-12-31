# Contributing

## Report a flow that changed

This helps the most. [Open an issue](https://github.com/Blacksujit/kestra-migration-gym/issues/new/choose) with the original flow, the migrated flow and what changed. Remove passwords, tokens and names of customers first: issues are public.

You do not need to run `kmgym` for this. If you did, add its output.

## Run the tests

```
git clone https://github.com/Blacksujit/kestra-migration-gym
cd kestra-migration-gym
pip install -e ".[dev,notebooks]"
python -m pytest -q
```

They take about two minutes and need no Docker. The runs on real Kestra servers happen in GitHub Actions. With Docker, you can run one yourself:

```
kmgym check cases/nested_parents/v1.yaml cases/nested_parents/v2_bad_skill_mapping.yaml
```

This one should end with `verdict: different`.

## Add a case

A case is a folder in `cases/` with one mistake in it:

| file | content |
|---|---|
| `v1.yaml` | the flow as it works on 1.3.52 |
| `v2_good.yaml` | a migration that does the same thing on 2.1.1 |
| `v2_bad_<what>.yaml` | the migration with the mistake |

- Use `id: x` and `namespace: gym`, and make each step visible with a request to `http://localhost:9000/e?m=...`. [`cases/nested_parents`](cases/nested_parents) is a short example.
- Say where the mistake comes from in [`cases/PROVENANCE.md`](cases/PROVENANCE.md), with a link. If you made it up, say that.
- The `probe` workflow runs every case on both versions. It fails if the good migration is not the same, or if the bad one is not noticed.

## Change the code

[The architecture](docs/architecture.md) shows which file holds which part of `kmgym check`.

- For a new feature or a new kind of check, open an issue first. We write down the question and what we expect in [`docs/specs`](docs/specs) before we build it.
- Add a test that fails without your change.
- A verdict must never be a guess. If something cannot be compared, the answer is `no verdict` with the reason.
- A number in the README or docs needs a committed run in `results/` behind it.
- `assets/banner.svg`, `assets/hero-*.svg`, `assets/how-*.svg`, `assets/architecture-*.svg` and `assets/social-preview.svg` are drawn by `scripts/images.py`. Change the script, not the files.

By contributing you agree that your work is licensed under [Apache-2.0](LICENSE).
