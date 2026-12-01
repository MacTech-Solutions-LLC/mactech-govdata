"""Turning a pasted SAM.gov link into something the API can look up, and
signing SAM.gov download URLs so attachments actually come back.

Two jobs, kept together because both exist for the same reason: SAM.gov spreads
one notice across three hostnames and two identifier styles, and code that
assumes any single one of them is wrong somewhere.

WHAT A HUMAN PASTES. Nobody copies a noticeId. They copy the address bar, which
on the current UI is `https://sam.gov/opp/<noticeId>/view`, on the workspace it
is `https://sam.gov/workspace/contract/opp/<noticeId>/view`, and on anything
older or emailed it may be `beta.sam.gov`, a bare `?noticeid=` query, or just
the solicitation number off a page they printed. All of those name the same
notice and all of them are accepted here.

WHY SIGNING IS NOT OPTIONAL, AND WHY THE OBVIOUS CHECK IS WRONG. The API's
`resourceLinks` do NOT live on `api.sam.gov` — verified live 2026-08-02, they
come back as:

    https://sam.gov/api/prod/opps/v3/opportunities/resources/files/<id>/download

That host is `sam.gov`, so a substring test for "api.sam.gov" never fires and
the key is never attached. SAM also emits `api_key=null&token=` placeholders on
some links, which defeats a naive `"api_key=" in url` guard the same way. Both
mistakes fail in the worst possible manner: the public subset of attachments
still downloads fine, so the fetcher looks healthy right up until it silently
skips the gated ones on the notices that matter.

The download itself 303s to a presigned S3 URL that is signed for GET only and
expires in nine seconds, which is why callers must GET rather than HEAD and must
not cache the redirect target.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

__all__ = ["SamReference", "parse_sam_reference", "sign_sam_url"]

# SAM notice ids are 32 lowercase hex characters. Kept strict: the loose
# alternative ("any long token in the path") happily accepts the `keywords`
# fragment of a search URL and sends us looking up garbage.
_NOTICE_ID_RE = re.compile(r"\b([0-9a-f]{32})\b", re.IGNORECASE)

# Solicitation numbers have no single format across agencies — 36C10B26Q0557
# (VA), N6852026Q1015 (Navy), W912DY-26-R-0001 (Army). What they share is: no
# whitespace, at least one digit and one letter, and a length that rules out
# both a stray word and a pasted paragraph.
_SOLNUM_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-/]{3,39}$")

_SAM_HOSTS = ("sam.gov",)


@dataclass(frozen=True)
class SamReference:
    """What the user gave us, resolved to one identifier the API accepts.

    Exactly one of `notice_id` / `solicitation_number` is set. `notice_id` is
    preferred wherever both could be derived, because it is unique — a
    solicitation number can carry several notices (the presolicitation, the
    solicitation, each amendment, the award), and picking among those is a
    decision the caller has to make with the records in hand.
    """

    notice_id: str | None = None
    solicitation_number: str | None = None

    @property
    def kind(self) -> str:
        return "notice_id" if self.notice_id else "solicitation_number"

    @property
    def value(self) -> str:
        return self.notice_id or self.solicitation_number or ""


def _looks_like_url(raw: str) -> bool:
    """Is this an address, or an identifier someone typed?

    Bare hostnames count — people paste `sam.gov/opp/<id>/view` off a printed
    page as often as they paste the scheme with it.
    """
    lowered = raw.lower()
    return "://" in lowered or lowered.startswith(("www.", "sam.gov/", "beta.sam.gov/"))


def _is_sam_host(host: str) -> bool:
    host = (host or "").lower().split(":")[0]
    return any(host == h or host.endswith("." + h) for h in _SAM_HOSTS)


def parse_sam_reference(text: str) -> SamReference | None:
    """Resolve pasted text to a SAM.gov lookup. None when nothing looks like one.

    Accepts a full URL, a bare notice id, or a solicitation number. Returning
    None rather than raising keeps the caller free to phrase the error for
    whoever is looking at the form.
    """
    raw = (text or "").strip()
    if not raw:
        return None

    if _looks_like_url(raw):
        # A notice id in the path or the ?noticeid= query is unambiguous, so it
        # wins outright. Only those two positions are searched: a search URL
        # carries arbitrary text in `keywords`, and matching there would resolve
        # someone's pasted search to whatever notice they had happened to quote.
        parsed = urlparse(raw if "://" in raw else f"https://{raw}")
        for key, value in parse_qsl(parsed.query):
            if key.lower() == "noticeid" and _NOTICE_ID_RE.fullmatch(value.strip()):
                return SamReference(notice_id=value.strip().lower())
        found = _NOTICE_ID_RE.search(parsed.path)
        return SamReference(notice_id=found.group(1).lower()) if found else None

    # Not a URL. A bare notice id is the only thing that can be 32 hex
    # characters, so check that before falling back to a solicitation number.
    if _NOTICE_ID_RE.fullmatch(raw):
        return SamReference(notice_id=raw.lower())

    candidate = raw.split()[0] if raw.split() else ""
    if (
        len(raw.split()) == 1
        and _SOLNUM_RE.match(candidate)
        and any(c.isdigit() for c in candidate)
        and any(c.isalpha() for c in candidate)
    ):
        return SamReference(solicitation_number=candidate.upper())
    return None


def sign_sam_url(url: str, api_key: str | None) -> str:
    """Attach `api_key` to a SAM.gov URL, replacing any placeholder already on it.

    Non-SAM hosts are returned untouched — attachments routinely link out to an
    agency's own site, and forwarding MacTech's key to a third party would be a
    credential leak dressed up as a convenience.
    """
    if not api_key or not url:
        return url
    parsed = urlparse(url)
    if not _is_sam_host(parsed.netloc):
        return url
    params = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True) if k != "api_key"]
    params.append(("api_key", api_key))
    return urlunparse(parsed._replace(query=urlencode(params)))
