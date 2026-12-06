import json
import re
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

import httpx


def connection(profile, provider):
    location = profile.get("credentials", {}).get(provider)
    if not location:
        raise LookupError(provider)
    return json.loads(Path(location).read_text())


def google_token(client, credential):
    response = client.post("https://oauth2.googleapis.com/token", data={
        "client_id": credential["client_id"], "client_secret": credential["client_secret"],
        "refresh_token": credential["refresh_token"], "grant_type": "refresh_token",
    })
    response.raise_for_status()
    return response.json()["access_token"]


def analytics(profile, days):
    # GA4 and Search Console use different freshness windows and visit definitions.
    end = date.today() - timedelta(days=3)
    start = end - timedelta(days=days - 1)
    dates = {"startDate": start.isoformat(), "endDate": end.isoformat()}
    output = {"dates": dates, "ga4": None, "search_console": None}
    with httpx.Client(timeout=20) as client:
        if not (profile.get("ga4_property") or profile.get("search_console_property")):
            raise LookupError("analytics")
        key = google_token(client, connection(profile, "analytics"))
        if profile.get("ga4_property"):
            property_id = str(profile["ga4_property"])
            if not re.fullmatch(r"\d+", property_id):
                raise ValueError("GA4 property must be a numeric property ID")
            response = client.post(f"https://analyticsdata.googleapis.com/v1beta/properties/{property_id}:runReport",
                    headers={"Authorization": f"Bearer {key}"}, json={"dateRanges": [dates], "metrics": [
                        {"name": "sessions"}, {"name": "totalUsers"}, {"name": "totalRevenue"}]})
            response.raise_for_status()
            report = response.json()
            values = next(iter(report.get("rows", [])), {}).get("metricValues", [])
            output["ga4"] = {"sessions": int(values[0]["value"]) if values else 0,
                             "users": int(values[1]["value"]) if values else 0,
                             "revenue": values[2]["value"] if values else "0",
                             "currency": report.get("metadata", {}).get("currencyCode")}
        if profile.get("search_console_property"):
            base = "https://www.googleapis.com/webmasters/v3/sites"
            site = quote(profile["search_console_property"], safe="")
            headers = {"Authorization": f"Bearer {key}"}
            def report(query):
                response = client.post(f"{base}/{site}/searchAnalytics/query", headers=headers, json=query)
                response.raise_for_status()
                return response.json().get("rows", [])
            totals = next(iter(report(dates)), {})
            output["search_console"] = {"clicks": totals.get("clicks", 0),
                "impressions": totals.get("impressions", 0), "ctr": totals.get("ctr", 0),
                "queries": report({**dates, "dimensions": ["query"], "rowLimit": 20})}
    if not output["ga4"] and not output["search_console"]:
        raise LookupError("analytics")
    return output


def research(profile, query, country):
    config = connection(profile, "search")
    with httpx.Client(timeout=20) as client:
        response = client.get("https://api.search.brave.com/res/v1/web/search",
                              params={"q": query, "country": country, "count": 10},
                              headers={"Accept": "application/json", "X-Subscription-Token": config["api_key"]})
        response.raise_for_status()
    results = response.json()
    return {"query": query, "country": country, "sources": [
        {k: entry.get(k, "") for k in ("title", "url", "description")}
        for entry in results.get("web", {}).get("results", [])
        if entry.get("url", "").startswith(("https://", "http://"))
    ], "suggestion": results.get("query", {}).get("altered")}
