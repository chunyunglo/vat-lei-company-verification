# VAT Number Validator (VIES) & LEI Company Lookup

Verify that a business is real before you sign, pay or onboard. One call checks a batch of up to 50 items:

- **EU VAT numbers** are checked against the official European Commission VIES service (valid/invalid, registered name and address when the member state discloses them).
- **LEI codes** are checksum-validated (ISO 17442) and read from the public GLEIF registry (legal name, address, jurisdiction, entity status, registration status, renewal date, national registration number).
- **Company names** are searched in GLEIF and return up to 5 matching entities with their LEI.

Every output row has an explicit `status` field, so you (or your AI agent) can tell "not found" from "failed".

## Input example

```json
{
  "vatNumbers": ["DE136695976", "NL123456789B01"],
  "leis": ["HWUPKR0MPOU8FGXBT394"],
  "companyNames": ["Apple Inc"],
  "checkOnline": true
}
```

- `vatNumbers`: EU VAT numbers with country prefix (spaces, dots and dashes are ignored; `GR` is mapped to `EL`; `XI` = Northern Ireland).
- `leis`: 20-character LEI codes.
- `companyNames`: 2-200 characters each, max 10 names.
- `checkOnline`: `true` (default) queries VIES/GLEIF live; `false` runs only offline format and checksum checks.
- Max 50 items in total per call.

## Output example

```json
{
  "type": "vat",
  "query": "DE136695976",
  "status": "ok",
  "formatValid": true,
  "valid": true,
  "countryCode": "DE",
  "vatNumber": "136695976",
  "lei": null,
  "name": "Example GmbH",
  "address": "Example Street 1, 10115 Berlin",
  "requestDate": "2025-01-01T12:00:00.000Z",
  "source": "VIES",
  "message": null
}
```

(Values above are illustrative.) All rows contain the same fields: `type`, `query`, `status`, `formatValid`, `valid`, `countryCode`, `vatNumber`, `lei`, `name`, `address`, `jurisdiction`, `entityStatus`, `registrationStatus`, `nextRenewalDate`, `registrationNumber`, `requestDate`, `source`, `message`.

### Status values

| status | meaning |
|---|---|
| `ok` | The check completed. For VAT/LEI see `valid` (true/false); `valid` is null in offline mode. |
| `invalid_input` | The VAT number or LEI is malformed or unsupported; no lookup was made. |
| `not_found` | The registry answered and has no matching record. |
| `service_unavailable` | VIES or the member state service could not answer right now. Retry later. |
| `error` | Network or unexpected response error. |
| `skipped_offline` | Name search was requested with `checkOnline=false`. |

`valid` for VAT means VIES reports the number as valid. For LEI it means the record exists and its registration status is `ISSUED` (not lapsed or retired).

## Pricing

US$0.002 per entity checked (one VAT number, one LEI, or one company-name search = one check). A single-item call costs US$0.002.

## Limits

- Max 50 items per call, max 10 company names.
- VIES covers EU member states and Northern Ireland (XI) only; other countries are rejected with `invalid_input`. VIES reflects what each member state publishes: some do not return name or address.
- VIES validity only confirms the number is registered for VAT, not that the company is trustworthy. This tool does not provide ownership, sanctions or risk scoring, and no BORME data.
- GLEIF only contains entities that have a LEI (mostly financial and larger firms).
- Requests are made one at a time with a short pause. Rate limits and outages of VIES/GLEIF are reported, never bypassed.
- Company name search uses GLEIF full-text search and may return near matches; always compare the returned name and jurisdiction.

## For AI agents (MCP)

Call this Actor through Apify's MCP server with one input like:

```json
{"vatNumbers": ["DE136695976"], "leis": ["HWUPKR0MPOU8FGXBT394"], "checkOnline": true}
```

One call does the whole job and returns one row per item (name searches can return up to 5 rows). Read `status` first: `ok` means the check ran, then read `valid`. `not_found` means the registry has no record; `service_unavailable` / `error` mean retry later. This call costs about US$0.004 (2 checks x US$0.002).

## Credits

Data comes from the public European Commission VIES service and the GLEIF Global LEI Index API (GLEIF data is published under the CC0 1.0 public domain dedication). This Actor wraps these public services with the `requests` library (Apache-2.0) and does not copy third-party code. It is not affiliated with the European Commission or GLEIF.


---
**Hosted version:** [Apify Store](https://apify.com/chun_yung_lo/vat-lei-company-verification) · **Docs:** [https://chunyunglo.github.io/afw-tools/vat-lei-company-verification/](https://chunyunglo.github.io/afw-tools/vat-lei-company-verification/)
