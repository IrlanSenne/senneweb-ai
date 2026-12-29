"""Publish a generated preview to WordPress.

Usage:
    uv run python publish_cli.py previews/tony-cafe.html "Tony Café" tony-cafe

Needs WP_BASE_URL, WP_USER and WP_APP_PASSWORD set in .env.
"""
import sys

from app.agent import wp


def main() -> None:
    if len(sys.argv) < 3:
        print('Uso: uv run python publish_cli.py <ficheiro.html> "<Título>" [slug]')
        raise SystemExit(1)
    path, title = sys.argv[1], sys.argv[2]
    slug = sys.argv[3] if len(sys.argv) > 3 else title.lower().replace(" ", "-")
    url = wp.publish_preview_file(title, path, slug)
    print("✅ Publicado em:", url)


if __name__ == "__main__":
    main()
