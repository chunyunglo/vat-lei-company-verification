import re
import time

import requests

MAX_ITEMS = 50
MAX_NAMES = 10
TIMEOUT = 20
VIES_URL = 'https://ec.europa.eu/taxation_customs/vies/rest-api/ms/{cc}/vat/{num}'
GLEIF_URL = 'https://api.gleif.org/api/v1/lei-records'
HEADERS = {
    'Accept': 'application/vnd.api+json, application/json',
    'User-Agent': 'vat-lei-company-verification-apify-actor/0.1',
}

VAT_PATTERNS = {
    'AT': r'U\d{8}',
    'BE': r'[01]\d{9}',
    'BG': r'\d{9,10}',
    'CY': r'\d{8}[A-Z]',
    'CZ': r'\d{8,10}',
    'DE': r'\d{9}',
    'DK': r'\d{8}',
    'EE': r'\d{9}',
    'EL': r'\d{9}',
    'ES': r'[A-Z0-9]\d{7}[A-Z0-9]',
    'FI': r'\d{8}',
    'FR': r'[A-Z0-9]{2}\d{9}',
    'HR': r'\d{11}',
    'HU': r'\d{8}',
    'IE': r'\d{7}[A-W][A-IW]?|\d[A-Z+*]\d{5}[A-W]',
    'IT': r'\d{11}',
    'LT': r'\d{9}|\d{12}',
    'LU': r'\d{8}',
    'LV': r'\d{11}',
    'MT': r'\d{8}',
    'NL': r'\d{9}B\d{2}',
    'PL': r'\d{10}',
    'PT': r'\d{9}',
    'RO': r'\d{2,10}',
    'SE': r'\d{12}',
    'SI': r'\d{8}',
    'SK': r'\d{10}',
    'XI': r'\d{9}|\d{12}|(?:GD|HA)\d{3}',
}
VAT_RE = {k: re.compile(v) for k, v in VAT_PATTERNS.items()}
LEI_RE = re.compile(r'[A-Z0-9]{18}[0-9]{2}')


def _row(kind, query, status, **kw):
    row = {
        'type': kind, 'query': query, 'status': status,
        'formatValid': None, 'valid': None, 'countryCode': None,
        'vatNumber': None, 'lei': None, 'name': None, 'address': None,
        'jurisdiction': None, 'entityStatus': None,
        'registrationStatus': None, 'nextRenewalDate': None,
        'registrationNumber': None, 'requestDate': None,
        'source': None, 'message': None,
    }
    row.update(kw)
    return row


def _list(data, key):
    v = data.get(key)
    if v is None:
        return []
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise ValueError(f'"{key}" must be a list of strings')
    return [x.strip() for x in v if x.strip()]


def _clean(v):
    if v is None:
        return None
    v = str(v).strip()
    return None if v in ('', '---') else v


def _lei_checksum_ok(lei):
    digits = ''.join(str(int(c, 36)) for c in lei)
    return int(digits) % 97 == 1


def _check_vat(raw, online):
    s = re.sub(r'[\s.\-_/]', '', raw).upper()
    if s.startswith('GR'):
        s = 'EL' + s[2:]
    cc, num = s[:2], s[2:]
    if len(s) < 3 or not cc.isalpha():
        return _row('vat', raw, 'invalid_input', formatValid=False,
                    message='VAT number must start with a 2-letter country prefix followed by the number')
    if cc not in VAT_RE:
        return _row('vat', raw, 'invalid_input', formatValid=False, countryCode=cc, vatNumber=num,
                    message=f'Unsupported country prefix "{cc}" (EU member states and XI only)')
    if not VAT_RE[cc].fullmatch(num):
        return _row('vat', raw, 'invalid_input', formatValid=False, countryCode=cc, vatNumber=num,
                    message=f'VAT number does not match the {cc} format')
    if not online:
        return _row('vat', raw, 'ok', formatValid=True, countryCode=cc, vatNumber=num,
                    source='offline-format-check',
                    message='Format only; set checkOnline=true to verify with VIES')
    try:
        r = requests.get(VIES_URL.format(cc=cc, num=num), headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException as e:
        return _row('vat', raw, 'error', formatValid=True, countryCode=cc, vatNumber=num,
                    source='VIES', message=f'VIES request failed: {type(e).__name__}')
    if r.status_code != 200:
        return _row('vat', raw, 'error', formatValid=True, countryCode=cc, vatNumber=num,
                    source='VIES', message=f'VIES returned HTTP {r.status_code}')
    try:
        j = r.json()
    except ValueError:
        return _row('vat', raw, 'error', formatValid=True, countryCode=cc, vatNumber=num,
                    source='VIES', message='VIES returned a non-JSON response')
    ue = j.get('userError')
    is_valid = j.get('isValid')
    common = dict(formatValid=True, countryCode=cc, vatNumber=num, source='VIES',
                  requestDate=_clean(j.get('requestDate')))
    if is_valid is True:
        return _row('vat', raw, 'ok', valid=True, name=_clean(j.get('name')),
                    address=_clean(j.get('address')), **common)
    if is_valid is False and ue in (None, '', 'INVALID'):
        return _row('vat', raw, 'ok', valid=False,
                    message='VIES reports this VAT number as not valid', **common)
    return _row('vat', raw, 'service_unavailable',
                message=f'VIES could not answer right now ({ue}); try again later', **common)


def _record_row(kind, query, rec):
    a = rec.get('attributes', {}) or {}
    ent = a.get('entity', {}) or {}
    reg = a.get('registration', {}) or {}
    addr = ent.get('legalAddress', {}) or {}
    parts = list(addr.get('addressLines') or []) + [addr.get('postalCode'), addr.get('city'),
                                                   addr.get('region'), addr.get('country')]
    address = ', '.join(str(p) for p in parts if p) or None
    reg_status = reg.get('status')
    return _row(kind, query, 'ok', formatValid=True, valid=(reg_status == 'ISSUED'),
                lei=rec.get('id'), name=_clean((ent.get('legalName') or {}).get('name')),
                address=address, jurisdiction=ent.get('jurisdiction'),
                entityStatus=ent.get('status'), registrationStatus=reg_status,
                nextRenewalDate=reg.get('nextRenewalDate'),
                registrationNumber=_clean(ent.get('registeredAs')),
                requestDate=reg.get('lastUpdateDate'), source='GLEIF')


def _check_lei(raw, online):
    lei = re.sub(r'[\s\-]', '', raw).upper()
    if not LEI_RE.fullmatch(lei):
        return _row('lei', raw, 'invalid_input', formatValid=False, lei=lei,
                    message='LEI must be 20 characters: 18 letters/digits followed by 2 check digits')
    if not _lei_checksum_ok(lei):
        return _row('lei', raw, 'invalid_input', formatValid=False, lei=lei,
                    message='LEI checksum (ISO 17442) is invalid')
    if not online:
        return _row('lei', raw, 'ok', formatValid=True, lei=lei, source='offline-format-check',
                    message='Checksum only; set checkOnline=true to read the GLEIF record')
    try:
        r = requests.get(f'{GLEIF_URL}/{lei}', headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException as e:
        return _row('lei', raw, 'error', formatValid=True, lei=lei, source='GLEIF',
                    message=f'GLEIF request failed: {type(e).__name__}')
    if r.status_code == 404:
        return _row('lei', raw, 'not_found', formatValid=True, lei=lei, source='GLEIF',
                    message='No GLEIF record for this LEI')
    if r.status_code != 200:
        return _row('lei', raw, 'error', formatValid=True, lei=lei, source='GLEIF',
                    message=f'GLEIF returned HTTP {r.status_code}')
    try:
        rec = r.json().get('data') or {}
    except ValueError:
        return _row('lei', raw, 'error', formatValid=True, lei=lei, source='GLEIF',
                    message='GLEIF returned a non-JSON response')
    return _record_row('lei', raw, rec)


def _search_name(name, online):
    if not online:
        return [_row('name', name, 'skipped_offline', source='offline-format-check',
                     message='Name search needs checkOnline=true')]
    try:
        r = requests.get(GLEIF_URL, headers=HEADERS, timeout=TIMEOUT,
                         params={'filter[fulltext]': name, 'page[size]': 5})
    except requests.RequestException as e:
        return [_row('name', name, 'error', source='GLEIF',
                     message=f'GLEIF request failed: {type(e).__name__}')]
    if r.status_code != 200:
        return [_row('name', name, 'error', source='GLEIF',
                     message=f'GLEIF returned HTTP {r.status_code}')]
    try:
        recs = r.json().get('data') or []
    except ValueError:
        return [_row('name', name, 'error', source='GLEIF', message='GLEIF returned a non-JSON response')]
    if not recs:
        return [_row('name', name, 'not_found', source='GLEIF',
                     message='No GLEIF record matches this name')]
    return [_record_row('name', name, rec) for rec in recs[:5]]


def run(data: dict) -> list[dict]:
    if not isinstance(data, dict):
        raise ValueError('input must be an object')
    vats = _list(data, 'vatNumbers')
    leis = _list(data, 'leis')
    names = _list(data, 'companyNames')
    online = data.get('checkOnline', True)
    if not isinstance(online, bool):
        raise ValueError('"checkOnline" must be true or false')
    total = len(vats) + len(leis) + len(names)
    if total == 0:
        raise ValueError('Provide at least one of "vatNumbers", "leis" or "companyNames"')
    if total > MAX_ITEMS:
        raise ValueError(f'At most {MAX_ITEMS} items per call (got {total})')
    if len(names) > MAX_NAMES:
        raise ValueError(f'At most {MAX_NAMES} company names per call')
    for n in names:
        if not 2 <= len(n) <= 200:
            raise ValueError('Each company name must be 2-200 characters')
    for v in vats + leis:
        if len(v) > 60:
            raise ValueError('VAT numbers and LEIs must be at most 60 characters')
    rows = []
    first = True
    for v in vats:
        if online and not first:
            time.sleep(0.2)
        first = False
        rows.append(_check_vat(v, online))
    for v in leis:
        if online and not first:
            time.sleep(0.2)
        first = False
        rows.append(_check_lei(v, online))
    for n in names:
        if online and not first:
            time.sleep(0.2)
        first = False
        rows.extend(_search_name(n, online))
    return rows
