import ipaddress
import re
import socket
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import optional_current_user
from app.db import get_session
from app.models import Booking, Event, User
from app.schemas import AgentRequest, AgentResponse


router = APIRouter(prefix="/api/agent", tags=["local-ai-agent"])


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"script", "style", "noscript"}:
            self._skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            text = " ".join(data.split())
            if text:
                self.parts.append(text)


def _extract_url(message: str) -> str | None:
    match = re.search(r"https?://[^\s]+", message, flags=re.IGNORECASE)
    if not match:
        return None
    return match.group(0).rstrip(".,;!?)")


def _validate_public_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Use a complete http:// or https:// URL.")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing credentials are not allowed.")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        addresses = socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError("The URL host could not be resolved.") from exc
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            raise ValueError("Private or local network URLs are not allowed.")
    return url


async def _fetch_public_url(url: str) -> str:
    current = _validate_public_url(url)
    async with httpx.AsyncClient(timeout=8.0, follow_redirects=False) as client:
        for _ in range(3):
            current = _validate_public_url(current)
            response = await client.get(current)
            if response.is_redirect:
                location = response.headers.get("location")
                if not location:
                    raise ValueError("The server returned a redirect without a destination.")
                current = urljoin(current, location)
                continue
            response.raise_for_status()
            content_type = response.headers.get("content-type", "")
            content = response.text[:12000]
            if "html" in content_type:
                parser = _TextExtractor()
                parser.feed(content)
                text = " ".join(parser.parts)
            else:
                text = content
            text = " ".join(text.split())
            if not text:
                return "The page returned no readable text."
            return text[:1500]
    raise ValueError("The URL redirected too many times.")


@router.post("/chat", response_model=AgentResponse)
async def chat(
    payload: AgentRequest,
    session: AsyncSession = Depends(get_session),
    user: User | None = Depends(optional_current_user),
) -> AgentResponse:
    message = payload.message.strip()
    normalized = message.lower()

    if re.search(r"\b(hello|hi|hey)\b", normalized):
        return AgentResponse(
            reply="Hello! What can I help you with? I can show app data, open pages, or fetch public web information.",
            source="local-rules",
        )
    if "what can you do" in normalized or "help" in normalized:
        return AgentResponse(
            reply=(
                "I can answer greetings, show live events and your bookings, open seat selection/admin/forecast pages, "
                "and fetch readable text from a public http(s) URL. Try: 'show events', 'open my bookings', "
                "or 'fetch information from https://example.com'."
            ),
            source="local-rules",
        )
    if "show events" in normalized or "list events" in normalized or "live events" in normalized:
        events = (await session.scalars(select(Event).order_by(Event.created_at.desc()))).all()
        if not events:
            return AgentResponse(reply="There are currently no events.", source="database")
        summary = "; ".join(
            f"{event.title} ({event.available_seats}/{event.total_seats} seats)" for event in events[:8]
        )
        return AgentResponse(reply=f"Current events: {summary}", source="database")
    if (
        ("multiple" in normalized or "more than one" in normalized or "only one" in normalized)
        and "seat" in normalized
    ):
        return AgentResponse(
            reply=(
                "You can now select multiple seats. Click each available seat, then click Reserve "
                "with the selected count. In your screenshot, seat 6 is disabled because it is already "
                "occupied. The 'Invalid or expired token' message means your login session expired; "
                "sign in again before reserving."
            ),
            action="navigate",
            target="seats",
            source="lastseat-knowledge",
        )
    if (
        "seat" in normalized
        and (
            "not selecting" in normalized
            or "cannot select" in normalized
            or "can't select" in normalized
            or "except the first" in normalized
            or "only first" in normalized
            or "first one" in normalized
            or "why" in normalized
        )
    ):
        return AgentResponse(
            reply=(
                "This was a seat-map issue: the old UI disabled every seat number above the remaining-seat count, "
                "which incorrectly assumed seats were always contiguous. The updated seat map uses the database's "
                "actual occupied seat numbers. You can now select any available seat; occupied seats are disabled. "
                "If one seat still does not change, refresh with Ctrl+F5 and confirm that the backend is running."
            ),
            action="navigate",
            target="seats",
            source="lastseat-knowledge",
        )
    if "seat" in normalized and ("select" in normalized or "booking" in normalized or "reserve" in normalized):
        return AgentResponse(
            reply=(
                "Choose an event, click the seat number you want, then click Reserve seat. "
                "A seat is reserved until you cancel it from My bookings. Occupied seats are disabled."
            ),
            action="navigate",
            target="seats",
            source="lastseat-knowledge",
        )
    if "my bookings" in normalized or "show bookings" in normalized:
        if user is None:
            return AgentResponse(reply="Please sign in first so I can show your bookings.", source="authentication")
        bookings = (await session.scalars(
            select(Booking).where(Booking.user_id == user.id).order_by(Booking.created_at.desc())
        )).all()
        if not bookings:
            return AgentResponse(reply="You do not have any bookings yet.", source="database")
        return AgentResponse(
            reply=f"I found {len(bookings)} booking record(s).",
            action="navigate",
            target="bookings",
            source="database",
        )
    if "seat selection" in normalized or "open seats" in normalized or "book a seat" in normalized:
        return AgentResponse(
            reply="Opening seat selection.",
            action="navigate",
            target="seats",
            source="local-rules",
        )
    if "admin" in normalized:
        return AgentResponse(
            reply="Opening the admin page.",
            action="navigate",
            target="admin",
            source="local-rules",
        )
    if "forecast" in normalized or "demand" in normalized:
        return AgentResponse(
            reply="Opening the demand forecast.",
            action="navigate",
            target="forecast",
            source="local-rules",
        )
    if "simulator" in normalized or "concurrency" in normalized:
        return AgentResponse(
            reply="Opening the concurrency simulator.",
            action="navigate",
            target="simulator",
            source="local-rules",
        )
    url = _extract_url(message)
    if url and ("fetch" in normalized or "information" in normalized or "read" in normalized):
        try:
            text = await _fetch_public_url(url)
            return AgentResponse(
                reply=f"Fetched public information from {url}: {text}",
                source="public-web",
            )
        except httpx.HTTPStatusError as exc:
            return AgentResponse(
                reply=f"The public URL returned HTTP {exc.response.status_code}.",
                source="public-web",
            )
        except (httpx.HTTPError, ValueError) as exc:
            return AgentResponse(reply=f"Could not fetch that URL: {exc}", source="public-web")
    if "status" in normalized or "health" in normalized:
        return AgentResponse(
            reply="The local assistant and FastAPI are responding. Database and Redis availability are checked separately.",
            source="local-rules",
        )
    if "fetch" in normalized or "information from" in normalized:
        return AgentResponse(
            reply="Please include a complete public URL, for example: fetch information from https://example.com.",
            source="local-rules",
        )
    return AgentResponse(
        reply=(
            "I’m a local assistant, so I use clear rules rather than a paid AI API. "
            "Try 'show events', 'open my bookings', 'open seat selection', or 'fetch information from https://example.com'."
        ),
        source="local-rules",
    )
