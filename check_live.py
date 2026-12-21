from src.network import FEEDS, fetch, parse_feed, read_page

for source, url in FEEDS.items():
    rows = parse_feed(fetch(url), source)
    page = read_page(rows[0], fetch(rows[0].url))
    print(
        source, len(rows), "RSS /", len(page.text), "chars / image:", bool(page.image)
    )
