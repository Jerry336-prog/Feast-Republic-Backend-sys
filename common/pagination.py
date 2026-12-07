from urllib.parse import urlsplit, urlunsplit

from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    page_size = 100
    page_size_query_param = "page_size"
    max_page_size = 100

    @staticmethod
    def relative_link(url):
        if url is None:
            return None
        parts = urlsplit(url)
        return urlunsplit(("", "", parts.path, parts.query, parts.fragment))

    def get_next_link(self):
        return self.relative_link(super().get_next_link())

    def get_previous_link(self):
        return self.relative_link(super().get_previous_link())
