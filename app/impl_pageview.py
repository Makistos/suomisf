"""
Page views: which visitor is a bot, what browser a User-Agent is, and
where an address is (ip-api.com, kept in suomisf.ip_location). For the
beacon, POST /api/p.
"""
import re
from typing import Optional

import requests as _requests
from sqlalchemy import text
from sqlalchemy.orm import Session

BOT_UA_RE = re.compile(
    r'bot|spider|crawler|zgrab|Censys|Applebot|Bytespider'
    r'|bingbot|Baiduspider|Amazonbot|OAI-Search|Googlebot|GoogleOther'
    r'|masscan|nikto|sqlmap|python-requests|libwww|curl'
    r'|facebookexternalhit|Twitterbot|Slackbot|LinkedInBot'
    r'|Dataprovider|SemrushBot|AhrefsBot|DotBot|MJ12bot'
    r'|PetalBot|YandexBot|archive\.org_bot|HeadlessChrome'
    r'|Scrapy|Wget|Java|Go-http-client|okhttp|axios',
    re.IGNORECASE,
)

# Browser families the user_agents library identifies as non-human.
BOT_BROWSER_RE = re.compile(
    r'GoogleOther|Google|bot|crawler|spider|HeadlessChrome'
    r'|Python|Java|Go HTTP|curl|Wget|Scrapy|okhttp|axios',
    re.IGNORECASE,
)

_ua_parse = None
try:
    from user_agents import parse as _ua_parse  # type: ignore[import]
except ImportError:
    pass


def _parse_ua(ua_string: str):
    if not _ua_parse or not ua_string:
        return None, None, None
    ua = _ua_parse(ua_string)
    major = ua.browser.version_string.split('.')[0]
    browser = f"{ua.browser.family} {major}"
    device_type = (
        'mobile' if ua.is_mobile else 'tablet' if ua.is_tablet else 'desktop'
    )
    return browser, ua.os.family, device_type


def _lookup_ipapi(
    ip: str,
) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """Call ip-api.com for a single IP.

    Returns (city, country_iso, operator) or (None, None, None).
    """
    try:
        resp = _requests.post(
            'http://ip-api.com/batch',
            json=[ip],
            params={'fields': 'query,countryCode,city,org'},
            timeout=5,
        )
        if resp.ok:
            entry = resp.json()[0]
            city = entry.get('city') or None
            country = entry.get('countryCode') or None
            operator = entry.get('org') or None
            return city, country, operator
    except Exception:
        pass
    return None, None, None


def _get_location(
    ip: str, session: Session
) -> tuple[Optional[str], Optional[str]]:
    """Return (city, country_iso) for an IP, keeping ip_location as a
    persistent cache.

    If the row exists but operator is NULL (inserted before migration 017), we
    still
    call ip-api.com to backfill operator using ON CONFLICT DO UPDATE.
    """
    row = session.execute(
        text(
            "SELECT city, country, operator FROM suomisf.ip_location WHERE ip "
            "= :ip"
        ),
        {'ip': ip},
    ).fetchone()

    if row is not None and row.operator is not None:
        return row.city, row.country

    # Not cached, or cached without operator — call ip-api.com.
    new_city, new_country, operator = _lookup_ipapi(ip)
    city = row.city if row is not None else new_city
    country = row.country if row is not None else new_country

    try:
        session.execute(
            text("""
                INSERT INTO suomisf.ip_location (ip, city, country, operator)
                VALUES (:ip, :city, :country, :operator)
                ON CONFLICT (ip) DO UPDATE SET operator = EXCLUDED.operator
            """),
            {'ip': ip, 'city': city, 'country': country, 'operator': operator},
        )
    except Exception:
        session.rollback()
        try:
            session.execute(
                text("""
                    INSERT INTO suomisf.ip_location (ip, city, country)
                    VALUES (:ip, :city, :country)
                    ON CONFLICT (ip) DO NOTHING
                """),
                {'ip': ip, 'city': city, 'country': country},
            )
        except Exception:
            session.rollback()
    return city, country
