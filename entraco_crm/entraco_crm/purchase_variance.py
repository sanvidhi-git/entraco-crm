"""Purchase-side variance against the index (BRD PUR-03).

A bought-in raw material is mapped to a Price Index on its Item (copper strip -> Copper, CRCA sheet -> Steel - CRCA
Sheet, ...). On every purchase order, receipt and invoice line of such an item the index rate on the document date is
stored with the line, with the purchase rate per stock unit and the variance in % and in amount (company currency).
The Purchase Index Variance report sums it by line, material or supplier."""

import frappe
from frappe import _
from frappe.utils import flt

from entraco_crm.entraco_crm.index_pricing import get_index_rate
from entraco_crm.utils.settings import crm_settings

FIELDS = ("price_index", "index_rate", "index_rate_date", "purchase_rate_stock_uom", "index_variance_pct", "index_variance_amount")


def item_index(item_code):
	row = frappe.get_cached_value("Item", item_code, ["purchase_price_index", "index_uom_factor"], as_dict=True) or {}
	return row.get("purchase_price_index"), flt(row.get("index_uom_factor")) or 1.0


def set_index_variance(doc, method=None):
	date = doc.get("posting_date") or doc.get("transaction_date")
	alerts = []
	for row in doc.items:
		index, factor = item_index(row.item_code)
		if not index:
			for f in FIELDS:
				row.set(f, None if f in ("price_index", "index_rate_date") else 0)
			continue
		row.price_index = index
		rate = get_index_rate(index, date)
		stock_qty = flt(row.stock_qty) or flt(row.qty) * (flt(row.conversion_factor) or 1)
		row.purchase_rate_stock_uom = flt(row.base_net_amount) / stock_qty if stock_qty else 0
		if not rate:
			row.index_rate = row.index_variance_pct = row.index_variance_amount = 0
			row.index_rate_date = None
			continue
		row.index_rate = flt(rate.rate) * factor
		row.index_rate_date = rate.rate_date
		row.index_variance_amount = flt(row.base_net_amount) - row.index_rate * stock_qty
		row.index_variance_pct = (row.purchase_rate_stock_uom - row.index_rate) / row.index_rate * 100 if row.index_rate else 0
		if doc.doctype == "Purchase Order" and row.index_variance_pct > flt(crm_settings().purchase_variance_alert_pct or 0) + 0.005:
			alerts.append(_("Row {0}: {1} at {2} per {3} is {4}% above the {5} index ({6} on {7})").format(
				row.idx, row.item_code, frappe.format(row.purchase_rate_stock_uom, "Currency"), row.stock_uom,
				round(row.index_variance_pct, 2), index, frappe.format(row.index_rate, "Currency"),
				frappe.format(row.index_rate_date, "Date")))
	if alerts and not frappe.flags.in_test:
		frappe.msgprint("<br>".join(alerts), title=_("Purchase Rate Above Index"), indicator="orange")
