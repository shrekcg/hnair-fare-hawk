import json

import backend.fetcher as fetcher


def _itinerary_response():
    return {
        "success": True,
        "data": {
            "originDestinations": [
                {
                    "airItineraries": [
                        {
                            "id": "itinerary-1",
                            "minLowPrice": 199,
                            "taxPrice": 120,
                            "flightSegments": [
                                {
                                    "marketingAirlineCode": "HU",
                                    "flightNumber": "7204",
                                }
                            ],
                            "airItineraryPrices": [
                                {
                                    "id": "price-1",
                                    "priceKey": "price-key",
                                    "supplier": "HU",
                                    "inventoryStatus": "3",
                                    "travelerPrices": [{"baseFare": "199"}],
                                }
                            ],
                        }
                    ]
                }
            ]
        },
    }


def test_parse_curl_supports_chrome_url_and_cookie_flags():
    command = """PASTE_MARKER
curl --url 'https://example.test/search?token=masked&hnairSign=signature' \\
  -H 'AppVer: 10.17.2' \\
  -b 'session=masked' \\
  --data-raw '{"data": {"specialZone": "ffl"}}'
"""

    parsed = fetcher.parse_curl_command(command)

    assert parsed["url"].startswith("https://example.test/search")
    assert parsed["headers"]["appver"] == "10.17.2"
    assert parsed["headers"]["cookie"] == "session=masked"
    assert json.loads(parsed["data"])["data"]["specialZone"] == "ffl"


def test_extracts_nested_itineraries_price_and_full_flight_number():
    itineraries = fetcher._extract_itineraries(_itinerary_response())

    assert len(itineraries) == 1
    assert fetcher._extract_itinerary_price(itineraries[0]) == 199
    assert fetcher._format_flight_code(itineraries[0]["flightSegments"][0]) == "HU7204"


def test_captured_plus_profile_keeps_sign_and_updates_route(tmp_path, monkeypatch):
    command = """curl --url 'https://example.test/ffl/airLowFareSearch?token=masked&hnairSign=valid-sign' \\
  -H 'appver: 10.17.2' \\
  -H 'content-type: application/json' \\
  -b 'session=masked' \\
  --data-raw '{"common": {"stime": 123}, "data": {"originDestinations": [{"origin": "AAA", "destination": "BBB", "departureDate": "2026-01-01"}], "specialZone": "ffl"}}'
"""
    (tmp_path / "config.json").write_text(
        json.dumps({"plus_curl": command}), encoding="utf-8"
    )
    monkeypatch.setattr(fetcher, "BASE_DIR", tmp_path)

    profile = fetcher._build_request_profile("SHE", "CAN", "2026-09-16", "plus")
    route = profile["payload"]["data"]["originDestinations"][0]

    assert profile["preserve_captured_sign"] is True
    assert profile["query"]["hnairSign"] == "valid-sign"
    assert profile["headers"]["cookie"] == "session=masked"
    assert route == {
        "origin": "SHE",
        "destination": "CAN",
        "departureDate": "2026-09-16",
    }


def test_derived_normal_profile_from_plus_ticket(tmp_path, monkeypatch):
    """只有 PLUS 票据时，普通档自动派生：复用凭证，改写端点并移除 specialZone。"""
    command = """curl --url 'https://example.test/ffl/airLowFareSearch?token=masked&hnairSign=valid-sign' \\
  -H 'appver: 10.17.2' \\
  -b 'session=masked' \\
  --data-raw '{"data": {"originDestinations": [{"origin": "AAA", "destination": "BBB", "departureDate": "2026-01-01"}], "specialZone": "ffl"}}'
"""
    (tmp_path / "config.json").write_text(
        json.dumps({"plus_curl": command}), encoding="utf-8"
    )
    monkeypatch.setattr(fetcher, "BASE_DIR", tmp_path)

    profile = fetcher._build_request_profile("SHE", "CAN", "2026-09-16", "normal")

    assert profile["derived_from"] == "plus"
    assert profile["url"] == fetcher.REQUEST_URL
    assert "specialZone" not in profile["payload"]["data"]
    assert profile["query"]["hnairSign"] == "valid-sign"
    assert profile["headers"]["cookie"] == "session=masked"


def test_derived_plus_profile_from_normal_ticket(tmp_path, monkeypatch):
    """只有普通票据时，PLUS 档自动派生：复用凭证，改写端点并补 specialZone。"""
    command = """curl --url 'https://example.test/airLowFareSearch?token=masked&hnairSign=valid-sign' \\
  -H 'appver: 10.17.2' \\
  -b 'session=masked' \\
  --data-raw '{"data": {"originDestinations": [{"origin": "AAA", "destination": "BBB", "departureDate": "2026-01-01"}]}}'
"""
    (tmp_path / "config.json").write_text(
        json.dumps({"normal_curl": command}), encoding="utf-8"
    )
    monkeypatch.setattr(fetcher, "BASE_DIR", tmp_path)

    profile = fetcher._build_request_profile("SHE", "CAN", "2026-09-16", "plus")

    assert profile["derived_from"] == "normal"
    assert profile["url"] == fetcher.REQUEST_URL_PLUS
    assert profile["payload"]["data"]["specialZone"] == "ffl"
    assert profile["query"]["hnairSign"] == "valid-sign"
    assert profile["headers"]["cookie"] == "session=masked"


def _mk_segment(airline: str, flight_no: str, dep: str, arr: str) -> dict:
    return {
        "marketingAirlineCode": airline,
        "flightNumber": flight_no,
        "departureAirportCode": dep,
        "arrivalAirportCode": arr,
    }


def _mk_stopover_payload():
    """双航段同航班号（同机经停）的响应。"""
    return {
        "success": True,
        "data": {
            "originDestinations": [
                {
                    "airItineraries": [
                        {
                            "minLowPrice": 299,
                            "flightSegments": [
                                _mk_segment("HU", "7167", "SYX", "HGH"),
                                _mk_segment("HU", "7167", "HGH", "HRB"),
                            ],
                            "airItineraryPrices": [
                                {"travelerPrices": [{"baseFare": "299"}]}
                            ],
                        }
                    ]
                }
            ]
        },
    }


def test_stop_info_direct():
    info = fetcher._segment_stop_info([_mk_segment("HU", "7181", "HAK", "PEK")])
    assert info == {"kind": "direct", "legs": 1, "stops": 0, "via": []}
    assert fetcher._segment_stop_info(None) is None
    assert fetcher._segment_stop_info([]) is None


def test_stop_info_stopover_same_flight():
    segs = [
        _mk_segment("HU", "7167", "SYX", "HGH"),
        _mk_segment("HU", "7167", "HGH", "HRB"),
    ]
    info = fetcher._segment_stop_info(segs)
    assert info["kind"] == "stopover"
    assert info["legs"] == 2
    assert info["stops"] == 1
    assert info["via"] == ["HGH"]


def test_stop_info_transfer_different_flights():
    segs = [
        _mk_segment("HU", "7181", "HAK", "PEK"),
        _mk_segment("HU", "7235", "PEK", "HRB"),
    ]
    info = fetcher._segment_stop_info(segs)
    assert info["kind"] == "transfer"
    assert info["legs"] == 2
    assert info["via"] == ["PEK"]


def test_stop_info_stopover_single_segment_stop_citys():
    # 海航接口实际形态：单航段 + stopInfoCitys/stopCitys 表达经停
    seg = {
        **_mk_segment("Y8", "7531", "SZX", "CGQ"),
        "stopCitys": ["杭州"],
        "stopInfoCitys": [
            {
                "airportCode": "HGH",
                "airportName": "杭州",
                "airPortTerm": "T3",
                "stopoverTime": "2h50m",
                "arrivalTime": "2026-09-12 10:00:00",
                "departrueTime": "2026-09-12 12:50:00",
            }
        ],
        "stopQuantity": 1,
    }
    info = fetcher._segment_stop_info([seg])
    assert info["kind"] == "stopover"
    assert info["legs"] == 1
    assert info["stops"] == 1
    assert info["via"] == ["HGH"]
    assert info["stops_detail"] == [
        {
            "code": "HGH",
            "city": "杭州",
            "terminal": "T3",
            "arrive": "10:00",
            "depart": "12:50",
            "stay": "2h50m",
        }
    ]


def test_stop_info_stopover_single_segment_stop_citys_chinese_fallback():
    # 无 stopInfoCitys 时回退 stopCitys 中文名
    seg = {
        **_mk_segment("Y8", "7531", "SZX", "CGQ"),
        "stopCitys": ["杭州"],
    }
    info = fetcher._segment_stop_info([seg])
    assert info["kind"] == "stopover"
    assert info["legs"] == 1
    assert info["stops"] == 1
    assert info["via"] == ["杭州"]
    assert info["stops_detail"] == [
        {"code": "", "city": "杭州", "terminal": "", "arrive": "", "depart": "", "stay": ""}
    ]

    # 纯直飞单段仍为 direct，且无 stops_detail 键
    info2 = fetcher._segment_stop_info([_mk_segment("HU", "7181", "HAK", "PEK")])
    assert info2 == {"kind": "direct", "legs": 1, "stops": 0, "via": []}


def test_stop_info_stopover_multi_segment_detail_inferred():
    # 多航段切分时中间点详情由相邻段推断（含航站楼与起降时间）
    segs = [
        {
            **_mk_segment("HU", "7167", "SYX", "HGH"),
            "arrivalTerminal": "T3",
            "arrivalTime": "10:00",
        },
        {
            **_mk_segment("HU", "7167", "HGH", "HRB"),
            "departureTerminal": "T3",
            "departureTime": "12:50",
        },
    ]
    info = fetcher._segment_stop_info(segs)
    assert info["kind"] == "stopover"
    assert info["legs"] == 2
    assert info["stops"] == 1
    assert info["via"] == ["HGH"]
    assert info["stops_detail"] == [
        {"code": "HGH", "city": "", "terminal": "T3", "arrive": "10:00", "depart": "12:50", "stay": ""}
    ]


def test_fetch_price_status_includes_stop_info(monkeypatch):
    monkeypatch.setattr(fetcher, "_build_request_profile", lambda *a, **k: _mk_profile())
    monkeypatch.setattr(fetcher, "_load_proxy", lambda: "")
    monkeypatch.setattr(
        fetcher.requests,
        "post",
        lambda *a, **k: _mk_response(200, _mk_stopover_payload()),
    )
    status, fares = fetcher.fetch_price_status("SYX", "HRB", "2026-09-16", "normal")
    assert status == "ok"
    assert fares[0]["flight"] == "HU7167"
    assert fares[0]["stop"]["kind"] == "stopover"
    assert fares[0]["stop"]["via"] == ["HGH"]


def test_real_fetch_price_parses_current_response(monkeypatch):
    profile = {
        "url": "https://example.test/ffl/airLowFareSearch",
        "query": {"token": "masked", "hnairSign": "valid-sign"},
        "headers": {"cookie": "session=masked"},
        "payload": {"data": {}},
        "preserve_captured_sign": True,
    }

    class Response:
        status_code = 200

        @staticmethod
        def json():
            return _itinerary_response()

    monkeypatch.setattr(fetcher, "_build_request_profile", lambda *args, **kwargs: profile)
    monkeypatch.setattr(fetcher.requests, "post", lambda *args, **kwargs: Response())

    assert fetcher.real_fetch_price("SHE", "CAN", "2026-09-16", "plus") == [
        {
            "flight": "HU7204",
            "price": 199,
            "tax": 120,
            "stop": {"kind": "direct", "legs": 1, "stops": 0, "via": []},
        }
    ]


def _mk_profile(url="https://example.test/ffl/airLowFareSearch"):
    return {
        "url": url,
        "query": {"token": "masked", "hnairSign": "valid-sign"},
        "headers": {"cookie": "session=masked"},
        "payload": {"data": {}},
        "preserve_captured_sign": True,
    }


def _mk_response(status_code=200, data=None):
    class Response:
        pass

    resp = Response()
    resp.status_code = status_code
    resp._data = data if data is not None else {"success": True, "data": {"originDestinations": []}}

    @staticmethod
    def json():
        return resp._data

    resp.json = json
    return resp


def test_fetch_price_status_ok_and_empty(monkeypatch):
    monkeypatch.setattr(fetcher, "_build_request_profile", lambda *a, **k: _mk_profile())
    monkeypatch.setattr(fetcher, "_load_proxy", lambda: "")

    monkeypatch.setattr(
        fetcher.requests,
        "post",
        lambda *a, **k: _mk_response(200, _itinerary_response()),
    )
    status, fares = fetcher.fetch_price_status("SHE", "CAN", "2026-09-16", "plus")
    assert status == "ok"
    assert fares[0]["flight"] == "HU7204"

    monkeypatch.setattr(
        fetcher.requests,
        "post",
        lambda *a, **k: _mk_response(200, {"success": True, "data": {"originDestinations": []}}),
    )
    status, fares = fetcher.fetch_price_status("SHE", "CAN", "2026-09-16", "plus")
    assert status == "empty"
    assert fares == []


def test_fetch_price_status_network_and_parse(monkeypatch):
    monkeypatch.setattr(fetcher, "_build_request_profile", lambda *a, **k: _mk_profile())
    monkeypatch.setattr(fetcher, "_load_proxy", lambda: "")

    monkeypatch.setattr(fetcher.requests, "post", lambda *a, **k: _mk_response(429, {}))
    assert fetcher.fetch_price_status("SHE", "CAN", "2026-09-16", "plus")[0] == "rate_limited"

    monkeypatch.setattr(fetcher.requests, "post", lambda *a, **k: _mk_response(503, {}))
    assert fetcher.fetch_price_status("SHE", "CAN", "2026-09-16", "plus")[0] == "gateway"

    monkeypatch.setattr(fetcher.requests, "post", lambda *a, **k: _mk_response(418, {}))
    assert fetcher.fetch_price_status("SHE", "CAN", "2026-09-16", "plus")[0] == "http_error"

    monkeypatch.setattr(fetcher.requests, "post", lambda *a, **k: _mk_response(200, [1, 2, 3]))
    assert fetcher.fetch_price_status("SHE", "CAN", "2026-09-16", "plus")[0] == "parse"


def test_make_hnair_sign_matches_official_spec():
    """官方算法（HMAC-SHA1，hna 头 + query + payload 标量 + certificateHash，key=hardCode）。"""
    headers = {"hna-app": "APP", "hna-channel": "HTML5", "cookie": "masked"}
    query = {"token": "TOKEN_X"}
    payload = {
        "common": {"stime": 1700000000000, "did": "DID1"},
        "data": {"passenger": "ADT:1", "specialZone": "ffl"},
    }
    # 固定用例期望值，防止算法结构被无意改动
    assert fetcher._make_hnair_sign(headers, query, payload) == "56960ABB701A9419FE3F9A6BFCB13B1F4EA607B3"


def test_build_profile_sign_refresh_updates_stime_and_sign(tmp_path, monkeypatch):
    command = """curl --url 'https://example.test/ffl/airLowFareSearch?token=masked&hnairSign=valid-sign' \\
  -H 'appver: 10.17.2' \\
  -H 'content-type: application/json' \\
  -b 'session=masked' \\
  --data-raw '{"common": {"stime": 123}, "data": {"originDestinations": [{"origin": "AAA", "destination": "BBB", "departureDate": "2026-01-01"}], "specialZone": "ffl"}}'
"""
    (tmp_path / "config.json").write_text(
        json.dumps({"plus_curl": command, "sign_refresh": True}), encoding="utf-8"
    )
    monkeypatch.setattr(fetcher, "BASE_DIR", tmp_path)

    profile = fetcher._build_request_profile("SHE", "CAN", "2026-09-16", "plus")
    stime = profile["payload"]["common"]["stime"]
    assert isinstance(stime, int)
    assert stime > 1700000000000  # 已刷新为近期毫秒时间戳，不再是 123
    assert profile["query"]["hnairSign"] != "valid-sign"
    assert profile["query"]["hnairSign"] == fetcher._make_hnair_sign(
        profile["headers"], profile["query"], profile["payload"]
    )


def test_build_profile_sign_refresh_false_keeps_original(tmp_path, monkeypatch):
    command = """curl --url 'https://example.test/ffl/airLowFareSearch?token=masked&hnairSign=valid-sign' \\
  -H 'appver: 10.17.2' \\
  -H 'content-type: application/json' \\
  -b 'session=masked' \\
  --data-raw '{"common": {"stime": 123}, "data": {"originDestinations": [{"origin": "AAA", "destination": "BBB", "departureDate": "2026-01-01"}], "specialZone": "ffl"}}'
"""
    (tmp_path / "config.json").write_text(
        json.dumps({"plus_curl": command, "sign_refresh": True}), encoding="utf-8"
    )
    monkeypatch.setattr(fetcher, "BASE_DIR", tmp_path)

    profile = fetcher._build_request_profile("SHE", "CAN", "2026-09-16", "plus", sign_refresh=False)
    assert profile["query"]["hnairSign"] == "valid-sign"
    assert profile["payload"]["common"]["stime"] == 123


def test_fetch_price_status_falls_back_to_original_sign(monkeypatch):
    """开启刷新后：校验失败自动回退原始抓包签名重发，抓取效果不劣化。"""
    def fake_build(*args, **kwargs):
        p = _mk_profile()
        if kwargs.get("sign_refresh") is not False:
            p["query"]["hnairSign"] = "fresh-sign"
        return p

    monkeypatch.setattr(fetcher, "_build_request_profile", fake_build)
    monkeypatch.setattr(fetcher, "_sign_refresh_enabled", lambda: True)
    monkeypatch.setattr(fetcher, "_load_proxy", lambda: "")

    calls = {"n": 0}

    def fake_post(*a, **k):
        calls["n"] += 1
        if k["params"]["hnairSign"] == "fresh-sign":
            return _mk_response(200, {"success": False, "errorCode": "E00001", "errorMessage": "验签错误"})
        return _mk_response(200, _itinerary_response())

    monkeypatch.setattr(fetcher.requests, "post", fake_post)

    request_gates = []
    status, fares = fetcher.fetch_price_status(
        "SHE",
        "CAN",
        "2026-09-16",
        "plus",
        before_request=lambda: request_gates.append(True),
    )
    assert status == "ok"
    assert fares[0]["flight"] == "HU7204"
    assert calls["n"] == 2  # 先刷新版失败，再回退原始版成功
    assert len(request_gates) == 2


def test_fetch_price_status_auth_raises_token_expired(monkeypatch):
    monkeypatch.setattr(fetcher, "_build_request_profile", lambda *a, **k: _mk_profile())
    monkeypatch.setattr(fetcher, "_load_proxy", lambda: "")

    monkeypatch.setattr(
        fetcher.requests,
        "post",
        lambda *a, **k: _mk_response(200, {"success": False, "errorCode": "E00001", "errorMessage": "验签错误"}),
    )
    try:
        fetcher.fetch_price_status("SHE", "CAN", "2026-09-16", "plus")
        raise AssertionError("should have raised")
    except fetcher.TokenExpiredError:
        pass
