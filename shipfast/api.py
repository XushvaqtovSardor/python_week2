from __future__ import annotations

import datetime as dt
import time

import requests

RETRY_STATUSES = {429, 500, 502, 503, 504}


class ApiError(Exception):
    """Raised for API failures. `status` is the HTTP status code, or None for a timeout/connection error."""

    def __init__(self, status, message=""):
        super().__init__(f"API error {status}: {message}")
        self.status = status


class ApiClient:
    def __init__(self, base_url, api_key, timeout=2.0, max_retries=4, backoff=0.5, sleep=time.sleep):
        """Keep every argument. Always wait with self.sleep (never time.sleep directly): tests replace it."""
        self.base_url = base_url
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff = backoff
        self.sleep = sleep
        self._rates_cache: dict[dt.date, dict] = {}
        self._missing_days: set[dt.date] = set()

    def _wait_time(self, response, attempt: int) -> float:
        retry_after = None if response is None else (getattr(response, "headers", None) or {}).get("Retry-After")
        if retry_after is not None:
            try:
                return float(retry_after)
            except (TypeError, ValueError):
                pass
        return self.backoff * 2 ** attempt

    def get_json(self, path, params=None):
        """GET base_url + path with retries. Returns the parsed JSON body."""
        last_status = None
        for attempt in range(self.max_retries + 1):
            response = None
            try:
                response = requests.get(self.base_url + path, params=params,
                                        headers={"X-API-Key": self.api_key}, timeout=self.timeout)
            except (requests.Timeout, requests.ConnectionError):
                last_status = None
            else:
                status = response.status_code
                if status == 200:
                    return response.json()
                if status not in RETRY_STATUSES:
                    raise ApiError(status, f"GET {path}")
                last_status = status

            if attempt < self.max_retries:  # wait only before a retry
                self.sleep(self._wait_time(response, attempt))
        raise ApiError(last_status, f"GET {path} failed after {self.max_retries} retries")

    def get_rates(self, day: dt.date) -> dict:
        """Rates for `day` (or the closest earlier day that has rates, at most 7 days back). Cached."""
        if isinstance(day, dt.datetime):
            day = day.date()
        if day in self._rates_cache:
            return self._rates_cache[day]

        for back in range(8):
            candidate = day - dt.timedelta(days=back)
            if candidate in self._rates_cache:
                rates = self._rates_cache[candidate]
                break
            if candidate in self._missing_days:
                continue
            try:
                rates = self.get_json("/rates", params={"date": candidate.isoformat()})["rates"]
            except ApiError as e:
                if e.status == 404:
                    self._missing_days.add(candidate)
                    continue
                raise
            self._rates_cache[candidate] = rates
            break
        else:
            raise ApiError(404, f"no rates within 7 days before {day}")

        self._rates_cache[day] = rates
        return rates

    def get_rate(self, day: dt.date, currency: str) -> float:
        """Units of `currency` per 1 USD on `day`. USD is always 1.0 (no request)."""
        currency = str(currency).strip().upper()
        if currency == "USD":
            return 1.0
        return float(self.get_rates(day)[currency])

    def get_all_customers(self) -> list:
        """Every customer, following next_page until it is null."""
        customers, page = [], 1
        while page is not None:
            data = self.get_json("/customers", params={"page": page})
            customers.extend(data["items"])
            page = data.get("next_page")
        return customers