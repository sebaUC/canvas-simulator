from src.pagination import (
    build_bookmark_link_header,
    build_page_link_header,
    decode_bookmark,
    encode_bookmark,
)


class TestBookmarkEncoding:
    def test_roundtrip(self) -> None:
        bm = encode_bookmark("2023-03-15T10:30:00", "abc-123")
        created_at, row_id = decode_bookmark(bm)
        assert created_at == "2023-03-15T10:30:00"
        assert row_id == "abc-123"

    def test_invalid_bookmark_raises(self) -> None:
        try:
            decode_bookmark("not-valid-base64!!!")
            assert False, "Should have raised"
        except ValueError:
            pass


class TestBookmarkLinkHeader:
    def test_has_next_when_full_page(self) -> None:
        rows = [{"created_at": f"2023-03-{i:02d}", "id": str(i)} for i in range(10)]
        headers = build_bookmark_link_header(
            "http://example.com/page_views",
            {"per_page": "10"},
            rows,
            per_page=10,
        )
        assert "Link" in headers
        assert 'rel="next"' in headers["Link"]
        assert 'rel="current"' in headers["Link"]

    def test_no_next_when_partial_page(self) -> None:
        rows = [{"created_at": "2023-03-01", "id": "1"}]
        headers = build_bookmark_link_header(
            "http://example.com/page_views",
            {},
            rows,
            per_page=10,
        )
        assert 'rel="next"' not in headers.get("Link", "")

    def test_rate_limit_headers(self) -> None:
        headers = build_bookmark_link_header("http://x", {}, [], 10)
        assert headers["X-Rate-Limit-Remaining"] == "500.0"
        assert headers["X-Request-Cost"] == "0.05"


class TestPageLinkHeader:
    def test_has_next_and_last(self) -> None:
        headers = build_page_link_header(
            "http://example.com/enrollments",
            {},
            page=1,
            per_page=10,
            total=25,
        )
        assert 'rel="next"' in headers["Link"]
        assert 'rel="last"' in headers["Link"]
        assert 'rel="first"' in headers["Link"]

    def test_no_next_on_last_page(self) -> None:
        headers = build_page_link_header(
            "http://example.com/enrollments",
            {},
            page=3,
            per_page=10,
            total=25,
        )
        assert 'rel="next"' not in headers["Link"]

    def test_single_page(self) -> None:
        headers = build_page_link_header(
            "http://example.com/courses",
            {},
            page=1,
            per_page=50,
            total=5,
        )
        assert 'rel="next"' not in headers["Link"]
