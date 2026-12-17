"""Index-linked pricing (BRD chapter 5, SAL-01 to SAL-12) on any number of metals and critical materials.

A busduct line is priced from its material content: for each indexed material on the line (copper or aluminium
conductor, tin / silver / nickel plating, steel or aluminium-alloy housing, epoxy, insulation film, ...)
qty per unit x the dated index rate (Price Index Rate), plus a conversion value per unit (fabrication, labour,
overheads, margin).

On the quotation:
* `material_content` holds the content of each index-linked line (filled from the Item's Index Materials, or from
  the enquiry's conductor kg), keyed to its line by `line_key`;
* `material_basis` holds one row per material used: the rate, its date and source. These are the basis rates
  that go to the Order Acknowledgement and the Sales Order, and that price variation is worked out against.

Controls on submit of a quotation:
* stale rate (SAL-06): no basis rate may be older than its material's validity (or the default in Settings);
* floor price (SAL-07): a line below material cost + minimum conversion margin needs a Sales Manager's approval.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, flt, getdate, nowdate

from entraco_crm.utils.settings import crm_settings

PV_CLAUSE = "Price Variation Clause"
PV_FIELDS = ("pv_formula", "pv_method", "pv_fixed_pct", "pv_reference_lag_days", "pv_ceiling_pct", "pv_threshold_pct")


# ------------------------------------------------------------------ rates
@frappe.whitelist()
def get_index_rate(material, date=None, currency="INR"):
	"""Latest rate of `material` on or before `date`, as {rate, rate_date, source, name} or None."""
	rows = frappe.get_all("Price Index Rate", filters={"material": material, "rate_date": ("<=", getdate(date or nowdate())),
		"currency": currency}, fields=["name", "rate", "rate_date", "source"], order_by="rate_date desc, creation desc", limit=1)
	return rows[0] if rows else None


@frappe.whitelist()
def get_current_rates(date=None):
	return {m: get_index_rate(m, date) for m in frappe.get_all("Price Index", filters={"enabled": 1}, pluck="name")}


def material_validity(material):
	days = cint(frappe.get_cached_value("Price Index", material, "rate_validity_days"))
	return days or cint(crm_settings().metal_rate_validity_days)


# ------------------------------------------------------------------ quotation pricing
def linked_rows(doc):
	return [r for r in doc.items if cint(r.get("metal_linked"))]


def has_metal_lines(doc):
	return bool(linked_rows(doc))


def quotation_before_validate(doc, method=None):
	if doc.docstatus != 0:
		set_metal_totals(doc)
		return
	if not has_metal_lines(doc):
		doc.set("material_content", [])
		doc.set("material_basis", [])
	if not doc.metal_rate_date and (has_metal_lines(doc) or doc.price_basis == PV_CLAUSE):
		doc.metal_rate_date = getdate(doc.transaction_date or nowdate())
		doc.set("material_basis", [])
	if has_metal_lines(doc):
		set_exchange_rate(doc)
		build_content(doc)
		build_basis(doc)
		price_lines(doc)
	apply_pv_formula(doc)
	set_metal_totals(doc)


def set_exchange_rate(doc):
	"""Index rates are in INR, so a foreign-currency quotation needs its exchange rate before its lines are priced
	(ERPNext would otherwise set it later in validate)."""
	from entraco_crm.utils.currency import get_rate

	company_currency = frappe.get_cached_value("Company", doc.company, "default_currency") if doc.company else "INR"
	if not doc.currency or doc.currency == company_currency:
		return
	if not flt(doc.conversion_rate) or flt(doc.conversion_rate) == 1:
		rate = get_rate(doc.currency, company_currency, doc.transaction_date)
		if rate:
			doc.conversion_rate = rate


# ------------------------------------------------------------------ PV formula (IEEMA / straight index)
def customer_pv_formula(doc):
	customer = doc.get("party_name") if doc.doctype == "Quotation" and doc.get("quotation_to") == "Customer" else doc.get("customer")
	formula = frappe.db.get_value("Customer", customer, "pv_formula") if customer else None
	return formula or crm_settings().get("default_pv_formula")


def apply_pv_formula(doc):
	"""Freeze the PV formula on a draft: method, limits and, for IEEMA, each index's value on the base date."""
	if doc.price_basis != PV_CLAUSE:
		for field in PV_FIELDS:
			doc.set(field, None)
		doc.set("pv_components", [])
		return
	if not doc.pv_formula:
		doc.pv_formula = customer_pv_formula(doc)
	if not doc.pv_formula:
		frappe.throw(_("Select the PV Formula for the price-variation clause (or set one on the customer)"),
			title=_("PV Formula Missing"))
	f = frappe.get_cached_doc("PV Formula", doc.pv_formula)
	doc.pv_method = f.method
	doc.pv_fixed_pct = f.fixed_portion_pct if f.method == "IEEMA" else 0
	doc.pv_reference_lag_days = cint(f.reference_lag_days)
	doc.pv_ceiling_pct = flt(f.ceiling_pct)
	doc.pv_threshold_pct = flt(f.threshold_pct)
	base_date = add_days(doc.metal_rate_date or doc.transaction_date or nowdate(), -cint(f.base_lag_days))
	doc.set("pv_components", [])
	missing = []
	for c in f.components:
		row = {"price_index": c.price_index, "weight_pct": flt(c.weight_pct)}
		if f.method == "IEEMA":
			r = get_index_rate(c.price_index, base_date)
			if not r:
				missing.append(c.price_index)
				continue
			row.update(base_date=r.rate_date, base_value=r.rate, index_rate=r.name)
		doc.append("pv_components", row)
	if missing:
		frappe.throw(_("PV formula {0}: no value on or before the base date {1} for: {2}. Enter it in Price Index Rate.").format(
			doc.pv_formula, frappe.format(base_date, "Date"), ", ".join(missing)), title=_("Index Value Missing"))


def quotation_validate(doc, method=None):
	"""After ERPNext has worked out rates and totals."""
	set_metal_totals(doc)
	if doc.docstatus == 0:
		check_floor(doc)


def build_content(doc):
	"""One content row per material of each index-linked line; a line with none is filled from its Item."""
	rows = linked_rows(doc)
	for row in rows:
		if not row.get("line_key"):
			row.line_key = frappe.generate_hash(length=10)
	keys = {r.line_key: r for r in rows}
	by_idx = {r.idx: r for r in rows}
	for c in doc.get("material_content") or []:
		# a row added by hand names its line by number
		if not c.line_key and cint(c.line_no) in by_idx:
			c.line_key = by_idx[cint(c.line_no)].line_key
	# a BOM chosen (or changed) on a line replaces that line's content
	reload = {r.line_key for r in rows if r.get("content_bom") and r.content_bom != r.get("content_bom_loaded")}
	content = [c for c in doc.get("material_content") or [] if c.line_key in keys and c.material and c.line_key not in reload]
	have = {c.line_key for c in content}
	for row in rows:
		if row.line_key in have:
			continue
		template = line_template(row)
		if not template:
			frappe.throw(_("Row {0} ({1}) is index-linked but has no material content. Choose a BOM for the line, add it in "
				"Indexed Material Content, or set Index Materials on the item.").format(row.idx, row.item_code),
				title=_("Material Content Missing"))
		for t in template:
			content.append(frappe._dict(line_key=row.line_key, material=t.material, qty_per_unit=t.qty_per_unit))
		row.content_bom_loaded = row.get("content_bom")
	not_rates = {c.material for c in content
		if frappe.get_cached_value("Price Index", c.material, "index_type") != "Material Rate"}
	if not_rates:
		frappe.throw(_("{0} is a published index, not a material rate: it can be used in a PV formula but not in line content").format(
			", ".join(sorted(not_rates))))
	doc.set("material_content", [])
	for c in sorted(content, key=lambda c: keys[c.line_key].idx):
		line = keys[c.line_key]
		doc.append("material_content", {"line_key": c.line_key, "line_no": line.idx, "item_code": line.item_code,
			"material": c.material, "qty_per_unit": flt(c.qty_per_unit)})


def line_template(row):
	"""Content per unit of a line with none: the line's BOM, else the item's Index Materials, else the item's default BOM."""
	from entraco_crm.entraco_crm.bom_content import bom_content

	if row.get("content_bom"):
		content, _unmapped = bom_content(row.content_bom)
		return [frappe._dict(material=m, qty_per_unit=q) for m, q in content.items()]
	if not row.item_code:
		return []
	template = frappe.get_all("Item Index Material", filters={"parent": row.item_code, "parenttype": "Item"},
		fields=["material", "qty_per_unit"], order_by="idx")
	if template:
		return template
	default_bom = frappe.db.get_value("Item", row.item_code, "default_bom")
	if default_bom:
		row.content_bom = default_bom
		return line_template(row)
	return []


def build_basis(doc, refresh=False):
	"""Basis rate per material used, as on the pricing date. Existing rates are kept unless refreshed."""
	used = list(dict.fromkeys(c.material for c in doc.material_content))
	existing = {} if refresh else {b.material: b for b in doc.get("material_basis") or [] if flt(b.rate)}
	missing = []
	doc.set("material_basis", [])
	for material in used:
		b = existing.get(material)
		if b:
			doc.append("material_basis", {"material": material, "uom": frappe.get_cached_value("Price Index", material, "uom"),
				"rate": b.rate, "rate_date": b.rate_date, "source": b.source, "index_rate": b.index_rate})
			continue
		r = get_index_rate(material, doc.metal_rate_date)
		if not r:
			missing.append(material)
			continue
		doc.append("material_basis", {"material": material, "uom": frappe.get_cached_value("Price Index", material, "uom"),
			"rate": r.rate, "rate_date": r.rate_date, "source": r.source, "index_rate": r.name})
	if missing:
		frappe.throw(_("No index rate on or before {0} for: {1}. Enter it in Price Index Rate.").format(
			frappe.format(doc.metal_rate_date, "Date"), ", ".join(missing)), title=_("Index Rate Missing"))


def price_lines(doc):
	margin = flt(crm_settings().min_conversion_margin_pct)
	rate_of = {b.material: flt(b.rate) for b in doc.material_basis}
	cost = {}
	for c in doc.material_content:
		c.rate = rate_of.get(c.material, 0)
		c.cost_per_unit = flt(c.qty_per_unit) * c.rate
		cost[c.line_key] = cost.get(c.line_key, 0) + c.cost_per_unit
	# index rates are in the company currency (INR); a foreign-currency quotation carries them at its exchange rate
	fx = flt(doc.get("conversion_rate")) or 1
	for row in linked_rows(doc):
		row.metal_cost_per_unit = flt(cost.get(row.line_key, 0) / fx, row.precision("rate"))
		row.floor_rate = flt(row.metal_cost_per_unit * (1 + margin / 100), row.precision("rate"))
		base = flt(row.metal_cost_per_unit + flt(row.conversion_value_per_unit), row.precision("rate"))
		# the index-derived price is the line's list price; a discount, if any, applies on it
		row.price_list_rate = base
		row.base_price_list_rate = flt(base * flt(doc.conversion_rate or 1))
		row.rate = 0
		row.margin_type = None
		row.margin_rate_or_amount = 0


def set_metal_totals(doc):
	"""Totals on the lines, the content, the basis and the header. Also used on the Sales Order."""
	qty = {r.line_key: flt(r.qty) for r in linked_rows(doc) if r.get("line_key")}
	per_material = {}
	for c in doc.get("material_content") or []:
		c.total_qty = flt(c.qty_per_unit) * qty.get(c.line_key, 0)
		c.value = flt(c.cost_per_unit) * qty.get(c.line_key, 0)
		t = per_material.setdefault(c.material, [0.0, 0.0])
		t[0] += c.total_qty
		t[1] += c.value
	for b in doc.get("material_basis") or []:
		b.total_qty, b.value = per_material.get(b.material, (0, 0))
	metal_value = conversion = 0.0
	for row in linked_rows(doc):
		row.metal_value = flt(row.metal_cost_per_unit) * flt(row.qty)
		metal_value += row.metal_value
		conversion += flt(row.conversion_value_per_unit) * flt(row.qty)
	doc.total_metal_value = metal_value
	doc.total_conversion_value = conversion


def check_floor(doc):
	"""Flag lines whose rate (after any discount) is below the floor."""
	below = [row.idx for row in linked_rows(doc) if flt(row.floor_rate) and flt(row.rate) + 0.005 < flt(row.floor_rate)]
	doc.below_floor = 1 if below else 0
	doc.below_floor_rows = ", ".join(str(i) for i in below)
	# an approval holds only for the value approved; a lower price needs a fresh approval
	if doc.floor_approved_by and (not below or flt(doc.net_total) + 0.5 < flt(doc.floor_approved_value)):
		doc.floor_approved_by = None
		doc.floor_approved_value = 0


def stale_materials(doc, on_date=None):
	out = []
	for b in doc.get("material_basis") or []:
		days = material_validity(b.material)
		if days and b.rate_date and date_diff(on_date or nowdate(), b.rate_date) > days:
			out.append(f"{b.material} ({frappe.format(b.rate_date, 'Date')}, {days} days)")
	return out


def quotation_before_submit(doc, method=None):
	if not has_metal_lines(doc):
		return
	stale = stale_materials(doc)
	if stale:
		frappe.throw(_("Index rates older than their validity: {0}. Use Refresh Index Rates to re-price before sending.").format(
			"; ".join(stale)), title=_("Stale Index Rate"))
	if cint(doc.below_floor) and not doc.floor_approved_by:
		frappe.throw(_("Row(s) {0} are below the floor price (material cost + {1}% minimum conversion). A Sales Manager must approve.").format(
			doc.below_floor_rows, flt(crm_settings().min_conversion_margin_pct)), title=_("Below Floor Price"))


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
def refresh_index_rates(quotation):
	"""Re-price a draft quotation at today's index rates (keeps content, conversion values and discounts)."""
	doc = frappe.get_doc("Quotation", quotation)
	doc.check_permission("write")
	if doc.docstatus != 0:
		frappe.throw(_("Only a draft quotation can be re-priced; amend a submitted one"))
	doc.metal_rate_date = getdate(nowdate())
	doc.set("material_basis", [])
	doc.save()
	return {"metal_rate_date": doc.metal_rate_date, "basis": [(b.material, b.rate) for b in doc.material_basis]}


@frappe.whitelist()
def reload_content_from_items(quotation):
	"""Replace the material content of every index-linked line from its BOM or its Item's Index Materials."""
	doc = frappe.get_doc("Quotation", quotation)
	doc.check_permission("write")
	if doc.docstatus != 0:
		frappe.throw(_("Only a draft quotation can be re-priced; amend a submitted one"))
	doc.set("material_content", [])
	doc.save()


@frappe.whitelist()
def get_stale_materials(quotation):
	doc = frappe.get_doc("Quotation", quotation)
	doc.check_permission("read")
	return stale_materials(doc)


# ------------------------------------------------------------------ orders
def copy_basis_to_order(so, source):
	"""Lock the basis rates and PV formula (from the OA or quotation) on a Sales Order; content comes from the quotation."""
	if source.get("material_basis"):
		so.set("material_basis", [])
		for b in source.material_basis:
			so.append("material_basis", {k: b.get(k) for k in ("material", "uom", "rate", "rate_date", "source", "index_rate")})
	for field in PV_FIELDS:
		so.set(field, source.get(field))
	so.set("pv_components", [])
	for c in source.get("pv_components") or []:
		so.append("pv_components", {k: c.get(k) for k in ("price_index", "weight_pct", "base_date", "base_value", "index_rate")})
	set_metal_totals(so)


def order_pv_context(sales_order):
	"""Everything price variation needs from a Sales Order, loaded once per order."""
	so = frappe.db.get_value("Sales Order", sales_order, ["name", "price_basis", "metal_rate_date", *PV_FIELDS], as_dict=True)
	so.basis = {b.material: flt(b.rate) for b in frappe.get_all("Indexed Material Basis",
		filters={"parent": sales_order, "parenttype": "Sales Order"}, fields=["material", "rate"])}
	so.components = frappe.get_all("PV Component Basis", filters={"parent": sales_order, "parenttype": "Sales Order"},
		fields=["price_index", "weight_pct", "base_date", "base_value"], order_by="idx")
	content = frappe.db.sql("""select soi.name as so_detail, c.material, c.qty_per_unit, m.pv_applicable, m.uom
		from `tabSales Order Item` soi
		join `tabIndexed Material Content` c on c.parent = soi.parent and c.parenttype = 'Sales Order' and c.line_key = soi.line_key
		left join `tabPrice Index` m on m.name = c.material
		where soi.parent = %s and soi.metal_linked = 1 order by soi.idx, c.idx""", sales_order, as_dict=True)
	so.lines = {}
	for c in content:
		so.lines.setdefault(c.so_detail, []).append(c)
	so.rates = {}
	return so


def _rate(ctx, index, date):
	key = (index, str(date))
	if key not in ctx.rates:
		r = get_index_rate(index, date)
		ctx.rates[key] = flt(r.rate) if r else 0
	return ctx.rates[key]


def compute_pv(ctx, so_detail, qty, value, dispatch_date):
	"""PV rows for `qty` (worth `value`) of one order line dispatched on `dispatch_date`, by the order's frozen formula.

	Returns [{index, method, index_qty, weight_pct, basis, current, reference_date, pv}] after threshold and ceiling.
	A firm-price order, or a row with no index value on the reference date, gives no PV."""
	if ctx.price_basis != PV_CLAUSE:
		return []
	ref_date = add_days(dispatch_date, -cint(ctx.pv_reference_lag_days))
	rows = []
	if ctx.pv_method == "IEEMA":
		for c in ctx.components:
			current = _rate(ctx, c.price_index, ref_date)
			pv = flt(value) * flt(c.weight_pct) / 100 * (current / flt(c.base_value) - 1) if current and flt(c.base_value) else 0
			rows.append(frappe._dict(index=c.price_index, method="IEEMA", index_qty=0, weight_pct=flt(c.weight_pct),
				basis=flt(c.base_value), current=current, reference_date=ref_date, pv=pv))
	else:
		covered = {c.price_index for c in ctx.components}
		for c in ctx.lines.get(so_detail, []):
			if (covered and c.material not in covered) or (not covered and not c.pv_applicable):
				continue
			current = _rate(ctx, c.material, ref_date)
			basis = flt(ctx.basis.get(c.material))
			mqty = flt(qty) * flt(c.qty_per_unit)
			rows.append(frappe._dict(index=c.material, method="Straight Index", index_qty=mqty, uom=c.uom, weight_pct=0,
				basis=basis, current=current, reference_date=ref_date, pv=(current - basis) * mqty if current else 0))
	total = sum(r.pv for r in rows)
	if flt(ctx.pv_threshold_pct) and abs(total) < flt(value) * flt(ctx.pv_threshold_pct) / 100:
		for r in rows:
			r.pv, r.note = 0, _("below threshold")
	elif flt(ctx.pv_ceiling_pct) and abs(total) > flt(value) * flt(ctx.pv_ceiling_pct) / 100:
		factor = flt(value) * flt(ctx.pv_ceiling_pct) / 100 / abs(total)
		for r in rows:
			r.pv, r.note = r.pv * factor, _("capped at ceiling")
	return rows
