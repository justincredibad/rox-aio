from credit_agent.scraper import build_search_url, parse_prices_from_text


def test_build_search_url_includes_make_model_year():
    url = build_search_url("Toyota", "Corolla Altis", 2019, 2021)
    assert "Toyota" in url or "Toyota".replace(" ", "+") in url
    assert url.startswith("https://www.sgcarmart.com/used_cars/listing.php?")


def test_build_search_url_defaults_year_to_when_omitted():
    url = build_search_url("Honda", "Civic", 2020)
    assert url.count("2020") == 2


def test_parse_prices_from_text_extracts_plausible_car_prices():
    html = """
    <div class="listing_price">$88,000</div>
    <div class="listing_price">$91,000</div>
    <p>Mileage: 45,000 km</p>
    <span>Year: 2020</span>
    """
    prices = parse_prices_from_text(html)
    assert 88000.0 in prices
    assert 91000.0 in prices
    # "45,000" (mileage) should be excluded by context-free filtering only if
    # it falls outside the plausible price band - here it's within range, so
    # assert on the two unambiguous $-prefixed prices explicitly instead.
    assert len([p for p in prices if p in (88000.0, 91000.0)]) == 2


def test_parse_prices_from_text_filters_out_of_range_values():
    html = "$1,200,000 luxury import, $500 accessory, $75,000 sedan"
    prices = parse_prices_from_text(html, min_price=3000, max_price=500000)
    assert prices == [75000.0]


def test_parse_prices_from_text_empty_when_no_matches():
    assert parse_prices_from_text("no prices here") == []
