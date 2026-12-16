"""Metal-linked pricing (BRD chapter 5, SAL-01 to SAL-12).

A busduct line is priced from its metal content: metal kg per unit x the dated metal rate (Metal Rate master)
+ a conversion value per unit (fabrication, insulation, enclosure, margin). The quotation keeps the rate date
and the copper / aluminium rates it used; those become the order's basis rates, and the price-variation
statement later compares the rate on the dispatch date with that basis.

Controls on submit of a quotation:
* stale rate (SAL-06): the metal-rate date may not be older than the validity in Entraco CRM Settings;
* floor price (SAL-07): a line below metal cost + minimum conversion margin needs a Sales Manager's approval.
"""

import frappe
from frappe import _
from frappe.utils import cint, date_diff, flt, getdate, nowdate

from entraco_crm.utils.settings import crm_settings

LINE_METALS = ("Copper", "Aluminium")
RATE_FIELD = {"Copper": "copper_rate", "Aluminium": "aluminium_rate"}
ITEM_KG_FIELD = {"Copper": "copper_kg_per_unit", "Aluminium": "aluminium_kg_per_unit"}


# ------------------------------------------------------------------ rates
@frappe.whitelist()
def get_metal_rate(metal, date=None, currency="INR"):
	"""Latest rate of `metal` on or before `date`, as {rate, rate_date, source, name} or None."""
	rows = frappe.get_all("Metal Rate", filters={"metal": metal, "rate_date": ("<=", getdate(date or nowdate())),
		"currency": currency}, fields=["name", "rate", "rate_date", "source"], order_by="rate_date desc, creation desc", limit=1)
	return rows[0] if rows else None


@frappe.whitelist()
def get_current_rates(date=None):
	return {m: get_metal_rate(m, date) for m in LINE_METALS}


def _set_header_rates(doc, date):
	doc.metal_rate_date = getdate(date)
	for metal, field in RATE_FIELD.items():
		r = get_metal_rate(metal, date)
		doc.set(field, flt(r.rate) if r else 0)


# ------------------------------------------------------------------ quotation pricing
def has_metal_lines(doc):
	return any(cint(r.get("metal_linked")) for r in doc.items)


def quotation_before_validate(doc, method=None):
	if doc.docstatus != 0 or not has_metal_lines(doc):
		set_metal_totals(doc)
		return
	if not doc.metal_rate_date:
		_set_header_rates(doc, doc.transaction_date or nowdate())
	else:
		# keep the rates the quotation was priced on unless they were never fetched
		for metal, field in RATE_FIELD.items():
			if not flt(doc.get(field)):
				r = get_metal_rate(metal, doc.metal_rate_date)
				doc.set(field, flt(r.rate) if r else 0)
	price_lines(doc)


def quotation_validate(doc, method=None):
	"""After ERPNext has worked out rates and totals."""
	set_metal_totals(doc)
	if doc.docstatus == 0:
		check_floor(doc)


def price_lines(doc):
	margin = flt(crm_settings().min_conversion_margin_pct)
	for row in doc.items:
		if not cint(row.get("metal_linked")):
			continue
		if row.metal not in LINE_METALS:
			frappe.throw(_("Row {0}: select Copper or Aluminium for a metal-linked line").format(row.idx))
		if not flt(row.metal_kg_per_unit) and row.item_code:
			row.metal_kg_per_unit = flt(frappe.db.get_value("Item", row.item_code, ITEM_KG_FIELD[row.metal]))
		rate = flt(doc.get(RATE_FIELD[row.metal]))
		if not rate:
			frappe.throw(_("No {0} rate on or before {1}. Enter it in Metal Rate.").format(
				row.metal, frappe.format(doc.metal_rate_date, "Date")), title=_("Metal Rate Missing"))
		row.metal_rate = rate
		row.metal_cost_per_unit = flt(row.metal_kg_per_unit) * rate
		row.floor_rate = flt(row.metal_cost_per_unit * (1 + margin / 100), row.precision("rate"))
		base = flt(row.metal_cost_per_unit + flt(row.conversion_value_per_unit), row.precision("rate"))
		# the metal-derived price is the line's list price; a discount, if any, applies on it
		row.price_list_rate = base
		row.base_price_list_rate = flt(base * flt(doc.conversion_rate or 1))
		row.rate = 0
		row.margin_type = None
		row.margin_rate_or_amount = 0


def set_metal_totals(doc):
	totals = {"Copper": 0.0, "Aluminium": 0.0}
	metal_value = conversion = 0.0
	for row in doc.items:
		if not cint(row.get("metal_linked")):
			continue
		row.total_metal_kg = flt(row.metal_kg_per_unit) * flt(row.qty)
		row.metal_value = flt(row.metal_cost_per_unit) * flt(row.qty)
		totals[row.metal] = totals.get(row.metal, 0) + row.total_metal_kg
		metal_value += row.metal_value
		conversion += flt(row.conversion_value_per_unit) * flt(row.qty)
	doc.total_copper_kg = totals["Copper"]
	doc.total_aluminium_kg = totals["Aluminium"]
	doc.total_metal_value = metal_value
	doc.total_conversion_value = conversion


def check_floor(doc):
	"""Flag lines whose rate (after any discount) is below the floor."""
	below = []
	for row in doc.items:
		if not cint(row.get("metal_linked")) or not flt(row.floor_rate):
			continue
		if flt(row.rate) + 0.005 < flt(row.floor_rate):
			below.append(row.idx)
	doc.below_floor = 1 if below else 0
	doc.below_floor_rows = ", ".join(str(i) for i in below)
	# an approval holds only for the value approved; a lower price needs a fresh approval
	if doc.floor_approved_by and (not below or flt(doc.net_total) + 0.5 < flt(doc.floor_approved_value)):
		doc.floor_approved_by = None
		doc.floor_approved_value = 0


def quotation_before_submit(doc, method=None):
	if not has_metal_lines(doc):
		return
	s = crm_settings()
	validity = cint(s.metal_rate_validity_days)
	if validity and doc.metal_rate_date and date_diff(nowdate(), doc.metal_rate_date) > validity:
		frappe.throw(_("Metal rates of {0} are older than {1} days. Use Refresh Metal Rates to re-price before sending.").format(
			frappe.format(doc.metal_rate_date, "Date"), validity), title=_("Stale Metal Rate"))
	if cint(doc.below_floor) and not doc.floor_approved_by:
		frappe.throw(_("Row(s) {0} are below the floor price (metal cost + {1}% minimum conversion). A Sales Manager must approve.").format(
			doc.below_floor_rows, flt(s.min_conversion_margin_pct)), title=_("Below Floor Price"))


@frappe.whitelist()
def approve_below_floor(quotation, remarks=None):
	frappe.only_for(("Sales Manager", "System Manager"))
	doc = frappe.get_doc("Quotation", quotation)
	if doc.docstatus != 0:
		frappe.throw(_("Only a draft quotation can be approved"))
	doc.check_permission("write")
	doc.floor_approved_by = frappe.session.user
	doc.floor_approved_value = doc.net_total
	if remarks:
		doc.add_comment("Comment", _("Below-floor price approved: {0}").format(remarks))
	doc.save()
	return doc.floor_approved_by


@frappe.whitelist()
def refresh_metal_rates(quotation):
	"""Re-price a draft quotation at today's metal rates (keeps conversion values and discounts)."""
	doc = frappe.get_doc("Quotation", quotation)
	doc.check_permission("write")
	if doc.docstatus != 0:
		frappe.throw(_("Only a draft quotation can be re-priced; amend a submitted one"))
	_set_header_rates(doc, nowdate())
	doc.save()
	return {"metal_rate_date": doc.metal_rate_date, "copper_rate": doc.copper_rate, "aluminium_rate": doc.aluminium_rate}


# ------------------------------------------------------------------ price variation
def metal_value_on(metal, kg, basis_rate, date):
	r = get_metal_rate(metal, date)
	current = flt(r.rate) if r else 0
	return current, (current - flt(basis_rate)) * flt(kg) if current else 0
