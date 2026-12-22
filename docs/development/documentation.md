# Documentation

The documentation site is built with [Zensical](https://zensical.org) from the Markdown files in `docs/`, configured by
`zensical.toml` at the repository root.

## Best Practices

Organize pages using the [Diátaxis](https://diataxis.fr/how-to-use-diataxis/) framework: tutorials, how-to guides,
reference, and explanation.

## Previewing The Docs

Install the docs dependency group and start the live-reloading preview server:

    uv sync --group docs
    uv run zensical serve

Then open <http://localhost:8000>.

## Building The Docs

    uv run zensical build --clean

The static site is written to `site/`, which is not committed.

## Publishing

Every push to `main` that changes `docs/` or `zensical.toml` builds and publishes the site to GitHub Pages at <https://docs.democrobot.org> through the
`Documentation` workflow in `.github/workflows/docs.yml`. Pull requests build the site to catch errors but don't publish it.
