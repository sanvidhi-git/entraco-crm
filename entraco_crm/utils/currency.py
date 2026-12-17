"""Exchange rates and the quoted-currency / base-currency switch used by the CRM reports.

Enquiries and offers can be in any currency. The base (company) currency is INR. Rates are read from
ERPNext's Currency Exchange records (latest on or before the date); if there is none, ERPNext's own
exchange-rate lookup is used."""

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

BASE_CURRENCY = "INR"
IN_BASE = "Base Currency (INR)"
IN_QUOTED = "Quoted Currency"
AMOUNT_IN_OPTIONS = [IN_BASE, IN_QUOTED]


def get_rate(from_currency, to_currency=BASE_CURRENCY, date=None):
	"""Rate to convert 1 unit of from_currency into to_currency on `date` (0 when unknown)."""
	if not from_currency or from_currency == to_currency:
		return 1.0
	date = getdate(date or nowdate())
	for a, b, invert in ((from_currency, to_currency, False), (to_currency, from_currency, True)):
		row = frappe.get_all("Currency Exchange", filters={"from_currency": a, "to_currency": b, "date": ("<=", date)},
			fields=["exchange_rate", "date"], order_by="date desc, creation desc", limit=1)
		if row and flt(row[0].exchange_rate):
			return 1 / flt(row[0].exchange_rate) if invert else flt(row[0].exchange_rate)
	try:
		from erpnext.setup.utils import get_exchange_rate

		return flt(get_exchange_rate(from_currency, to_currency, date, "for_selling"))
	except Exception:  # noqa: BLE001 - no rate is shown as 0, never as an error
		frappe.clear_messages()
		return 0.0


def rate_with_date(from_currency, date=None):
	"""(rate, date of the Currency Exchange record used) for display."""
	date = getdate(date or nowdate())
	row = frappe.get_all("Currency Exchange", filters={"from_currency": from_currency, "to_currency": BASE_CURRENCY,
		"date": ("<=", date)}, fields=["exchange_rate", "date"], order_by="date desc, creation desc", limit=1)
	if row:
		return flt(row[0].exchange_rate), row[0].date
	return get_rate(from_currency, BASE_CURRENCY, date), date


def in_quoted(filters):
	return (filters or {}).get("amount_in") == IN_QUOTED


def pick(filters, row, base_value, quoted_value, rate=None):
	"""The amount to show for one row: base INR, or the quoted-currency amount (derived from INR / rate if needed)."""
	if not in_quoted(filters):
		return flt(base_value)
	if quoted_value is not None:
		return flt(quoted_value)
	rate = flt(rate or row.get("conversion_rate")) or 1
	return flt(base_value) / rate


def money_options(filters):
	"""Currency column options: INR, or the row's own `currency` key."""
	return "currency" if in_quoted(filters) else BASE_CURRENCY


def money_label(label, filters):
	return _("{0} (quoted currency)").format(_(label)) if in_quoted(filters) else _("{0} (INR)").format(_(label))


def row_currency(filters, row):
	return (row.get("currency") or BASE_CURRENCY) if in_quoted(filters) else BASE_CURRENCY


def offer_amount(filters, row):
	"""Offer value of an enquiry row: INR, or in its quoted currency."""
	return flt(row.get("offer_value")) if in_quoted(filters) else flt(row.get("offer_value_inr"))


def order_amount(filters, row):
	"""Order value of an enquiry row: INR, or in its quoted currency."""
	if not in_quoted(filters):
		return flt(row.get("order_value"))
	if flt(row.get("order_value_fc")):
		return flt(row.get("order_value_fc"))
	return flt(row.get("order_value")) / (flt(row.get("order_exchange_rate") or row.get("conversion_rate")) or 1)


def inr_to_quoted(filters, row, inr_value):
	if not in_quoted(filters) or inr_value is None:
		return inr_value
	return flt(inr_value) / (flt(row.get("conversion_rate")) or 1)


@frappe.whitelist()
def rate_to_base(currency, date=None):
	return get_rate(currency, BASE_CURRENCY, date)


def total_rows(data, sum_fields, label_field, filters, label=None):
	"""Total line(s) for a report: one in INR, or one per currency when amounts are in the quoted currency
	(amounts in different currencies are never added together)."""
	groups = {}
	for d in data:
		cur = (d.get("currency") or BASE_CURRENCY) if in_quoted(filters) else BASE_CURRENCY
		t = groups.setdefault(cur, frappe._dict({label_field: (label or _("Total")) + (f" {cur}" if in_quoted(filters) else ""),
			"currency": cur, "is_total_row": 1}))
		for f in sum_fields:
			t[f] = flt(t.get(f)) + flt(d.get(f))
	return list(groups.values()) if data else []
