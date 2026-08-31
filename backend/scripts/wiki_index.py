"""Entry point: `python -m backend.scripts.wiki_index` — regenerates index.md."""

from backend.app.wiki.repository import load_wiki, write_index


def main() -> None:
    wiki = load_wiki()
    path = write_index(wiki)
    print(f"Wrote {path} ({len(wiki.docs)} docs, {sum(len(d.related) for d in wiki.docs.values())} links)")


if __name__ == "__main__":
    main()
