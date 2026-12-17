"""Exchange gain or loss on foreign-currency offers and orders, stage by stage, in INR:

* quote to order: order value (quoted currency) x (rate at order - rate at quote);
* order to invoice: invoiced value at the invoice rates - the same value at the order rate;
* realised on payment: the exchange gain / loss ERPNext books on payment entries against those invoices;
* unrealised (as on a date): open offers, unbilled orders and unpaid foreign-currency invoices re-valued at the
  rate on that date, against the rate they were quoted, ordered or invoiced at.

Gains are positive, losses negative. The amounts in the quoted currency are shown alongside."""

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from entraco_crm.utils.currency import BASE_CURRENCY, get_rate

OPEN = ("Open", "Under Technical Clearance", "Technically Cleared", "Quoted", "PO Received", "On Hold")


def execute(filters=None):
	f = frappe._dict(filters or {})
	as_on = getdate(f.as_on_date or nowdate())
	cond = ["ifnull(e.currency, '') not in ('', %(base)s)", "ifnull(e.quotation, '') != ''"]
	values = {"base": BASE_CURRENCY}
	if f.from_date and f.to_date:
		cond.append("e.enquiry_date between %(from_date)s and %(to_date)s")
		values.update(from_date=f.from_date, to_date=f.to_date)
	for key in ("company", "currency", "customer", "sales_office", "busduct_project"):
		if f.get(key):
			cond.append(f"e.{key} = %({key})s")
			values[key] = f.get(key)
	rows = frappe.db.sql(f"""select e.name, e.customer, e.customer_name, e.currency, e.status, e.quotation, e.quotation_revision,
			e.offer_value, e.conversion_rate, e.offer_value_inr, e.sales_order, e.order_value_fc, e.order_exchange_rate,
			e.order_value, e.busduct_project
		from `tabBusduct Enquiry` e where {" and ".join(cond)} order by e.currency, e.enquiry_date, e.name""", values, as_dict=True)
	rates = {}

	def rate_on(currency):
		if currency not in rates:
			rates[currency] = get_rate(currency, BASE_CURRENCY, as_on)
		return rates[currency]

	data = []
	for r in rows:
		quote_rate = flt(r.conversion_rate) or 1
		today = rate_on(r.currency)
		d = frappe._dict(enquiry=r.name, customer_name=r.customer_name, currency=r.currency, status=r.status, quotation=r.quotation,
			offer_fc=r.offer_value, quote_rate=quote_rate, offer_inr=r.offer_value_inr, sales_order=r.sales_order,
			rate_as_on=today)
		if r.sales_order and frappe.db.get_value("Sales Order", r.sales_order, "docstatus") == 1:
			order_rate = flt(r.order_exchange_rate) or quote_rate
			order_fc = flt(r.order_value_fc) or flt(r.order_value) / order_rate
			d.update(order_fc=order_fc, order_rate=order_rate, order_inr=order_fc * order_rate,
				gain_quote_to_order=order_fc * (order_rate - quote_rate))
			inv = invoices(r.sales_order)
			d.update(invoiced_fc=inv.fc, invoiced_inr=inv.inr, gain_order_to_invoice=inv.inr - inv.fc * order_rate,
				realised_on_payment=inv.realised)
			unbilled = max(order_fc - inv.fc, 0)
			d.update(open_fc=unbilled, open_basis="unbilled order",
				unrealised=unbilled * (today - order_rate) + inv.unpaid_fc * today - inv.unpaid_inr if today else 0,
				unpaid_fc=inv.unpaid_fc)
		elif r.status in OPEN:
			d.update(open_fc=flt(r.offer_value), open_basis="open offer",
				unrealised=flt(r.offer_value) * (today - quote_rate) if today else 0)
		else:
			d.open_basis = r.status
		d.open_inr_as_on = flt(d.open_fc) * today
		d.total = sum(flt(d.get(k)) for k in ("gain_quote_to_order", "gain_order_to_invoice", "realised_on_payment", "unrealised"))
		data.append(d)
	return columns(), data, None, None, summary(data)


def invoices(sales_order):
	"""Submitted sales invoices against the order: invoiced value (quoted currency and INR), unpaid part and the
	exchange gain / loss already booked on payment."""
	lines = frappe.db.sql("""select si.name, si.conversion_rate, si.outstanding_amount, si.party_account_currency, si.currency,
			si.grand_total, sum(sii.net_amount) as fc, sum(sii.base_net_amount) as inr
		from `tabSales Invoice Item` sii join `tabSales Invoice` si on si.name = sii.parent
		where sii.sales_order = %s and si.docstatus = 1 and si.is_return = 0
		group by si.name, si.conversion_rate, si.outstanding_amount, si.party_account_currency, si.currency, si.grand_total""",
		sales_order, as_dict=True)
	out = frappe._dict(fc=0.0, inr=0.0, realised=0.0, unpaid_fc=0.0, unpaid_inr=0.0)
	for i in lines:
		out.fc += flt(i.fc)
		out.inr += flt(i.inr)
		if i.party_account_currency == i.currency and flt(i.outstanding_amount) > 0:
			# a receivable kept in the foreign currency is re-valued; one kept in INR carries no exchange risk
			share = flt(i.fc) / flt(i.grand_total) if flt(i.grand_total) else 1
			unpaid = flt(i.outstanding_amount) * min(share, 1)
			out.unpaid_fc += unpaid
			out.unpaid_inr += unpaid * flt(i.conversion_rate)
	if lines:
		out.realised = flt(frappe.db.sql("""select sum(per.exchange_gain_loss) from `tabPayment Entry Reference` per
			join `tabPayment Entry` pe on pe.name = per.parent
			where pe.docstatus = 1 and per.reference_doctype = 'Sales Invoice' and per.reference_name in %s""",
			[tuple(i.name for i in lines)])[0][0])
	return out


def summary(data):
	if not data:
		return None
	total = {k: sum(flt(d.get(k)) for d in data) for k in ("gain_quote_to_order", "gain_order_to_invoice", "realised_on_payment",
		"unrealised", "total")}
	ind = lambda v: "Green" if v >= 0 else "Red"
	return [
		{"label": _("Quote to Order"), "value": total["gain_quote_to_order"], "datatype": "Currency", "currency": "INR",
			"indicator": ind(total["gain_quote_to_order"])},
		{"label": _("Order to Invoice"), "value": total["gain_order_to_invoice"], "datatype": "Currency", "currency": "INR",
			"indicator": ind(total["gain_order_to_invoice"])},
		{"label": _("Realised on Payment"), "value": total["realised_on_payment"], "datatype": "Currency", "currency": "INR",
			"indicator": ind(total["realised_on_payment"])},
		{"label": _("Unrealised (as on date)"), "value": total["unrealised"], "datatype": "Currency", "currency": "INR",
			"indicator": ind(total["unrealised"])},
		{"label": _("Net Exchange Gain / (Loss)"), "value": total["total"], "datatype": "Currency", "currency": "INR",
			"indicator": ind(total["total"])},
	]


def columns():
	fc = {"fieldtype": "Currency", "options": "currency"}
	inr = {"fieldtype": "Currency", "options": "INR"}
	rate = {"fieldtype": "Float", "precision": 4}
	return [
		{"label": _("Enquiry"), "fieldname": "enquiry", "fieldtype": "Link", "options": "Busduct Enquiry", "width": 125},
		{"label": _("Customer"), "fieldname": "customer_name", "fieldtype": "Data", "width": 150},
		{"label": _("Currency"), "fieldname": "currency", "fieldtype": "Link", "options": "Currency", "width": 70},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 100},
		{"label": _("Quotation"), "fieldname": "quotation", "fieldtype": "Link", "options": "Quotation", "width": 130},
		{"label": _("Offer (quoted currency)"), "fieldname": "offer_fc", **fc, "width": 120},
		{"label": _("Rate at Quote"), "fieldname": "quote_rate", **rate, "width": 85},
		{"label": _("Offer at Quote Rate (INR)"), "fieldname": "offer_inr", **inr, "width": 130},
		{"label": _("Sales Order"), "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 130},
		{"label": _("Order (quoted currency)"), "fieldname": "order_fc", **fc, "width": 120},
		{"label": _("Rate at Order"), "fieldname": "order_rate", **rate, "width": 85},
		{"label": _("Order at Order Rate (INR)"), "fieldname": "order_inr", **inr, "width": 130},
		{"label": _("Gain / (Loss): Quote to Order"), "fieldname": "gain_quote_to_order", **inr, "width": 130},
		{"label": _("Invoiced (quoted currency)"), "fieldname": "invoiced_fc", **fc, "width": 120},
		{"label": _("Invoiced at Invoice Rates (INR)"), "fieldname": "invoiced_inr", **inr, "width": 130},
		{"label": _("Gain / (Loss): Order to Invoice"), "fieldname": "gain_order_to_invoice", **inr, "width": 130},
		{"label": _("Gain / (Loss): Realised on Payment"), "fieldname": "realised_on_payment", **inr, "width": 130},
		{"label": _("Open (quoted currency)"), "fieldname": "open_fc", **fc, "width": 120},
		{"label": _("Open Is"), "fieldname": "open_basis", "fieldtype": "Data", "width": 100},
		{"label": _("Unpaid Invoices (quoted currency)"), "fieldname": "unpaid_fc", **fc, "width": 120},
		{"label": _("Rate as on Date"), "fieldname": "rate_as_on", **rate, "width": 85},
		{"label": _("Open at Rate as on Date (INR)"), "fieldname": "open_inr_as_on", **inr, "width": 130},
		{"label": _("Unrealised Gain / (Loss)"), "fieldname": "unrealised", **inr, "width": 130},
		{"label": _("Net Gain / (Loss)"), "fieldname": "total", **inr, "width": 130},
	]
