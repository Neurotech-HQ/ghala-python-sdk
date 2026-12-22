from __future__ import annotations

from typing import Any, AsyncIterator, Awaitable, Callable, Generic, Iterator, List, Optional, TypeVar

from .models import Meta

T = TypeVar("T")


class Page(Generic[T]):
    """One page of a list. Iterate it to walk this page and every page after it."""

    def __init__(
        self,
        items: List[T],
        has_more: bool,
        next_cursor: Optional[str],
        meta: Meta,
        fetch_next: Optional[Callable[[str], Page[T]]],
    ) -> None:
        self.items = items
        self.has_more = has_more
        self.next_cursor = next_cursor
        self.meta = meta
        self._fetch_next = fetch_next

    def has_next_page(self) -> bool:
        return self.has_more and self.next_cursor is not None and self._fetch_next is not None

    def next_page(self) -> Optional[Page[T]]:
        if not self.has_next_page():
            return None
        return self._fetch_next(self.next_cursor)  # type: ignore[misc,arg-type]

    def __iter__(self) -> Iterator[T]:
        page: Optional[Page[T]] = self
        while page is not None:
            yield from page.items
            page = page.next_page()

    def __len__(self) -> int:
        return len(self.items)


class AsyncPage(Generic[T]):
    """One page of a list. ``async for`` walks this page and every page after it."""

    def __init__(
        self,
        items: List[T],
        has_more: bool,
        next_cursor: Optional[str],
        meta: Meta,
        fetch_next: Optional[Callable[[str], Awaitable[AsyncPage[T]]]],
    ) -> None:
        self.items = items
        self.has_more = has_more
        self.next_cursor = next_cursor
        self.meta = meta
        self._fetch_next = fetch_next

    def has_next_page(self) -> bool:
        return self.has_more and self.next_cursor is not None and self._fetch_next is not None

    async def next_page(self) -> Optional[AsyncPage[T]]:
        if not self.has_next_page():
            return None
        return await self._fetch_next(self.next_cursor)  # type: ignore[misc,arg-type]

    async def __aiter__(self) -> AsyncIterator[T]:
        page: Optional[AsyncPage[T]] = self
        while page is not None:
            for item in page.items:
                yield item
            page = await page.next_page()

    def __len__(self) -> int:
        return len(self.items)


def read_page(data: dict, meta: Meta, convert: Callable[[dict, Meta], Any]) -> tuple:
    rows = data["data"] if isinstance(data.get("data"), list) else []
    cursor = data.get("next_cursor")
    return (
        [convert(r if isinstance(r, dict) else {}, meta) for r in rows],
        data.get("has_more") is True,
        str(cursor) if cursor else None,
    )
