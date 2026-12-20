"""HTTP behaviour of the carrier clients against a local fake server."""

import pytest
from aiohttp import ClientSession, web
from aiohttp.test_utils import TestServer

import api.bring as bring_mod
import api.gls as gls_mod
import api.postnord as postnord_mod
from api.base import AuthenticationError, NotConfiguredError, TrackingError
from api.bring import Bring
from api.gls import GLS
from api.models import ParcelStatus
from api.postnord import PostNord


@pytest.fixture
async def server():
    seen: list[web.Request] = []

    async def postnord(request: web.Request):
        seen.append(request)
        if request.query.get("apikey") != "good":
            return web.json_response({"message": "Unauthorized"}, status=403)
        return web.json_response(
            {"TrackingInformationResponse": {"shipments": [{"status": "EN_ROUTE"}]}}
        )

    async def bring(request: web.Request):
        seen.append(request)
        if request.headers.get("X-Mybring-API-Key") != "good":
            return web.json_response({}, status=401)
        if request.query["q"] == "missing":
            return web.json_response({"error": "No shipments found"}, status=404)
        return web.json_response(
            {"consignmentSet": [{"packageSet": [{"eventSet": [{"status": "DELIVERED", "description": "Delivered"}]}]}]}
        )

    async def gls_redirect(request: web.Request):
        seen.append(request)
        raise web.HTTPSeeOther("https://gls-group.eu/DE/en/register-api-access/")

    async def html(request: web.Request):
        return web.Response(text="<html>nope</html>", content_type="text/html")

    app = web.Application()
    app.router.add_get("/postnord", postnord)
    app.router.add_get("/bring", bring)
    app.router.add_get("/gls/{country}/{lang}/rstt001", gls_redirect)
    app.router.add_get("/html", html)
    srv = TestServer(app)
    await srv.start_server()
    srv.seen = seen
    yield srv
    await srv.close()


@pytest.fixture
async def session():
    async with ClientSession() as s:
        yield s


async def test_postnord_ok_and_params(server, session, monkeypatch):
    monkeypatch.setattr(postnord_mod, "API_URL", str(server.make_url("/postnord")))
    result = await PostNord(session, "da", api_key="good").track("00370712345678901234")
    assert result.status is ParcelStatus.IN_TRANSIT
    req = server.seen[-1]
    assert req.query["id"] == "00370712345678901234"
    assert req.query["locale"] == "da"


async def test_postnord_bad_key_raises_auth_error(server, session, monkeypatch):
    monkeypatch.setattr(postnord_mod, "API_URL", str(server.make_url("/postnord")))
    with pytest.raises(AuthenticationError):
        await PostNord(session, api_key="bad").track("1")


async def test_postnord_without_key_is_not_configured(session):
    with pytest.raises(NotConfiguredError):
        await PostNord(session).track("1")


async def test_bring_headers_404_and_auth(server, session, monkeypatch):
    monkeypatch.setattr(bring_mod, "API_URL", str(server.make_url("/bring")))
    ok = await Bring(session, "da", api_uid="me@example.com", api_key="good").track("TESTPACKAGEDELIVERED")
    assert ok.status is ParcelStatus.DELIVERED
    req = server.seen[-1]
    assert req.headers["X-Mybring-API-Uid"] == "me@example.com"
    assert req.headers["X-Bring-Client-URL"]
    assert req.query["lang"] == "da"

    missing = await Bring(session, api_uid="u", api_key="good").track("missing")
    assert missing.status is ParcelStatus.NOT_FOUND

    with pytest.raises(AuthenticationError):
        await Bring(session, api_uid="u", api_key="bad").track("x")


async def test_gls_redirect_is_reported_not_followed(server, session, monkeypatch):
    # make_url would percent-encode the braces, so append the template by hand.
    monkeypatch.setattr(gls_mod, "API_URL", str(server.make_url("/gls")) + "/{country}/{language}/rstt001")
    with pytest.raises(TrackingError, match="registrering"):
        await GLS(session).track("12345678901")
    assert len(server.seen) == 1


async def test_html_response_becomes_tracking_error(server, session, monkeypatch):
    monkeypatch.setattr(gls_mod, "API_URL", str(server.make_url("/html")))
    with pytest.raises(TrackingError, match="uventet svar"):
        await GLS(session).track("12345678901")
