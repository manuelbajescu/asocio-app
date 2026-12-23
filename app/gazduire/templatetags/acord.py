"""Shows the agreement's text keeping only plain formatting: other tags and every attribute but `id` are dropped."""
from html.parser import HTMLParser

from django import template
from django.utils.html import format_html, format_html_join

register = template.Library()
PERMISE = {"h2", "h3", "p", "ul", "ol", "li", "strong", "em", "table", "thead", "tbody", "tr", "th", "td"}
FARA_CONTINUT = {"script", "style"}


class _Curata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.bucati = []
        self.ascuns = 0

    def handle_starttag(self, tag, attrs):
        if tag in FARA_CONTINUT:
            self.ascuns += 1
        elif tag in PERMISE:
            ancora = dict(attrs).get("id")
            self.bucati.append(format_html('<{} id="{}">', tag, ancora) if ancora else format_html("<{}>", tag))

    def handle_endtag(self, tag):
        if tag in FARA_CONTINUT:
            self.ascuns = max(self.ascuns - 1, 0)
        elif tag in PERMISE:
            self.bucati.append(format_html("</{}>", tag))

    def handle_data(self, data):
        if not self.ascuns:
            self.bucati.append(format_html("{}", data))


@register.filter
def text_acord(html):
    c = _Curata()
    c.feed(html)
    c.close()
    return format_html_join("", "{}", ((b,) for b in c.bucati))
