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
from frappe.utils import cint, date_diff, flt, getdate, nowdate

from entraco_crm.utils.settings import crm_settings

PV_CLAUSE = "Price Variation Clause"


# ------------------------------------------------------------------ rates
@frappe.whitelist()
def get_index_rate(material, date=None, currency="INR"):
	"""Latest rate of `material` on or before `date`, as {rate, rate_date, source, name} or None."""
	rows = frappe.get_all("Price Index Rate", filters={"material": material, "rate_date": ("<=", getdate(date or nowdate())),
		"currency": currency}, fields=["name", "rate", "rate_date", "source"], order_by="rate_date desc, creation desc", limit=1)
	return rows[0] if rows else None


@frappe.whitelist()
def get_current_rates(date=None):
	return {m: get_index_rate(m, date) for m in frappe.get_all("Price Index Material", filters={"enabled": 1}, pluck="name")}


def material_validity(material):
	days = cint(frappe.get_cached_value("Price Index Material", material, "rate_validity_days"))
	return days or cint(crm_settings().metal_rate_validity_days)


# ------------------------------------------------------------------ quotation pricing
def linked_rows(doc):
	return [r for r in doc.items if cint(r.get("metal_linked"))]


def has_metal_lines(doc):
	return bool(linked_rows(doc))


def quotation_before_validate(doc, method=None):
	if doc.docstatus != 0 or not has_metal_lines(doc):
		if doc.docstatus == 0:
			doc.set("material_content", [])
			doc.set("material_basis", [])
		set_metal_totals(doc)
		return
	if not doc.metal_rate_date:
		doc.metal_rate_date = getdate(doc.transaction_date or nowdate())
		doc.set("material_basis", [])
	build_content(doc)
	build_basis(doc)
	price_lines(doc)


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
	content = [c for c in doc.get("material_content") or [] if c.line_key in keys and c.material]
	have = {c.line_key for c in content}
	for row in rows:
		if row.line_key in have:
			continue
		template = frappe.get_all("Item Index Material", filters={"parent": row.item_code, "parenttype": "Item"},
			fields=["material", "qty_per_unit"], order_by="idx") if row.item_code else []
		if not template:
			frappe.throw(_("Row {0} ({1}) is index-linked but has no material content. Add it in Indexed Material Content, "
				"or set Index Materials on the item.").format(row.idx, row.item_code), title=_("Material Content Missing"))
		for t in template:
			content.append(frappe._dict(line_key=row.line_key, material=t.material, qty_per_unit=t.qty_per_unit))
	doc.set("material_content", [])
	for c in sorted(content, key=lambda c: keys[c.line_key].idx):
		line = keys[c.line_key]
		doc.append("material_content", {"line_key": c.line_key, "line_no": line.idx, "item_code": line.item_code,
			"material": c.material, "qty_per_unit": flt(c.qty_per_unit)})


def build_basis(doc, refresh=False):
	"""Basis rate per material used, as on the pricing date. Existing rates are kept unless refreshed."""
	used = list(dict.fromkeys(c.material for c in doc.material_content))
	existing = {} if refresh else {b.material: b for b in doc.get("material_basis") or [] if flt(b.rate)}
	missing = []
	doc.set("material_basis", [])
	for material in used:
		b = existing.get(material)
		if b:
			doc.append("material_basis", {"material": material, "rate": b.rate, "rate_date": b.rate_date, "source": b.source,
				"index_rate": b.index_rate})
			continue
		r = get_index_rate(material, doc.metal_rate_date)
		if not r:
			missing.append(material)
			continue
		doc.append("material_basis", {"material": material, "rate": r.rate, "rate_date": r.rate_date, "source": r.source,
			"index_rate": r.name})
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
	for row in linked_rows(doc):
		row.metal_cost_per_unit = cost.get(row.line_key, 0)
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
	"""Replace the material content of every index-linked line with its Item's Index Materials."""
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
	"""Lock the basis (from the OA or quotation) and content (from the quotation) on a Sales Order."""
	if source.get("material_basis"):
		so.set("material_basis", [])
		for b in source.material_basis:
			so.append("material_basis", {k: b.get(k) for k in ("material", "rate", "rate_date", "source", "index_rate")})
	set_metal_totals(so)


def order_basis(sales_order):
	"""{material: basis rate} and {so_detail: [(material, qty_per_unit, pv_applicable)]} for a Sales Order."""
	basis = {b.material: flt(b.rate) for b in frappe.get_all("Indexed Material Basis",
		filters={"parent": sales_order, "parenttype": "Sales Order"}, fields=["material", "rate"])}
	content = frappe.db.sql("""select soi.name as so_detail, c.material, c.qty_per_unit, m.pv_applicable
		from `tabSales Order Item` soi
		join `tabIndexed Material Content` c on c.parent = soi.parent and c.parenttype = 'Sales Order' and c.line_key = soi.line_key
		left join `tabPrice Index Material` m on m.name = c.material
		where soi.parent = %s and soi.metal_linked = 1 order by soi.idx, c.idx""", sales_order, as_dict=True)
	lines = {}
	for c in content:
		lines.setdefault(c.so_detail, []).append(c)
	return basis, lines
